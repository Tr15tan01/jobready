import logging
from datetime import datetime, timezone
from typing import Annotated, Optional

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import get_db
from app.models.user import AuditLog, Subscription, User
from app.schemas.billing import CheckoutRequest, CheckoutResponse, SubscriptionOut
from app.services.auth.jwt import get_current_user
from app.services.billing.base import get_billing_provider

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/checkout", response_model=CheckoutResponse)
async def create_checkout(
    payload: CheckoutRequest,
    user: Annotated[User, Depends(get_current_user)],
) -> CheckoutResponse:
    provider = get_billing_provider()
    sub = user.subscription
    if sub and sub.provider_subscription_id and sub.plan in ("premium", "pro") and sub.status != "canceled":
        # Already paying: switch the existing subscription. A second checkout
        # would leave them with two subscriptions, billed for both.
        if sub.plan == payload.plan:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"You're already on {sub.plan.title()}.")
        if sub.status == "canceling":
            # Paddle rejects changes to a subscription that is set to end.
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Your current plan is set to end. You can choose a new plan once it has.",
            )
        await _call_provider(provider.change_plan(sub.provider_subscription_id, payload.plan))
        # The webhook sets the new plan once Paddle confirms the payment.
        return CheckoutResponse(checkout_url=f"{settings.frontend_url}/dashboard/settings?plan_change=1#plans")
    url = await _call_provider(provider.create_checkout(user_id=user.id, email=user.email, plan=payload.plan))
    return CheckoutResponse(checkout_url=url)


async def _call_provider(call):
    try:
        return await call
    except httpx.HTTPError as exc:
        logger.exception("Paddle request failed")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Our payment provider didn't respond. Please try again in a few minutes.",
        ) from exc


@router.post("/cancel", response_model=SubscriptionOut)
async def cancel(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SubscriptionOut:
    """Stops renewal. The plan stays active until the period already paid
    for ends, when Paddle's subscription.canceled webhook moves it to Free."""
    sub = (await db.execute(select(Subscription).where(Subscription.user_id == user.id))).scalar_one_or_none()
    if sub is None or not sub.provider_subscription_id or sub.status in ("canceled", "canceling"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="There's no renewing subscription to cancel.")
    await _call_provider(get_billing_provider().cancel_subscription(sub.provider_subscription_id))
    sub.status = "canceling"
    db.add(AuditLog(actor_user_id=user.id, action="subscription_cancel_requested", target_type="subscription"))
    await db.commit()
    return _subscription_out(sub)


def _subscription_out(sub: Subscription) -> SubscriptionOut:
    return SubscriptionOut(
        plan=sub.plan, status=sub.status, billing_provider=sub.billing_provider,
        current_period_end=sub.current_period_end.isoformat() if sub.current_period_end else None,
        can_cancel=bool(sub.provider_subscription_id) and sub.plan != "free" and sub.status not in ("canceled", "canceling"),
    )


@router.get("/subscription", response_model=SubscriptionOut)
async def get_subscription(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SubscriptionOut:
    sub = (await db.execute(select(Subscription).where(Subscription.user_id == user.id))).scalar_one_or_none()
    if sub is None:
        return SubscriptionOut(plan="free", status="active", billing_provider=None)
    return _subscription_out(sub)


@router.post("/webhook", status_code=status.HTTP_200_OK)
async def paddle_webhook(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    paddle_signature: Optional[str] = Header(default=None, alias="Paddle-Signature"),
) -> dict:
    """Receives Paddle Billing events. Signature is verified against the
    RAW request body (section 29 — untrusted input) before anything in
    the payload is trusted or acted on."""
    raw_body = await request.body()
    provider = get_billing_provider()

    if not provider.verify_webhook_signature(raw_body, paddle_signature):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid webhook signature")

    payload = await request.json()
    event_type = payload.get("event_type", "")
    data = payload.get("data", {})

    if event_type in ("subscription.created", "subscription.activated", "subscription.updated"):
        await _upsert_subscription(db, provider, data)
    elif event_type == "subscription.canceled":
        await _cancel_subscription(db, data)
    else:
        logger.info("Unhandled Paddle event type: %s", event_type)

    return {"received": True}


async def _upsert_subscription(db: AsyncSession, provider, data: dict) -> None:
    custom_data = data.get("custom_data") or {}
    user_id = custom_data.get("user_id")
    if not user_id:
        logger.warning("Paddle webhook missing custom_data.user_id — cannot associate subscription")
        return

    items = data.get("items", [])
    price_id = items[0]["price"]["id"] if items and items[0].get("price") else None
    plan = provider.plan_for_price_id(price_id) if price_id else custom_data.get("plan", "free")

    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        logger.warning("Paddle webhook references unknown user_id=%s", user_id)
        return

    sub = (await db.execute(select(Subscription).where(Subscription.user_id == user.id))).scalar_one_or_none()
    period_end_raw = (data.get("current_billing_period") or {}).get("ends_at")
    period_end = datetime.fromisoformat(period_end_raw.replace("Z", "+00:00")) if period_end_raw else None

    # "canceling" = cancelled, but paid up until the period ends.
    scheduled = (data.get("scheduled_change") or {}).get("action")
    new_status = "canceling" if scheduled == "cancel" else "past_due" if data.get("status") == "past_due" else "active"

    if sub is None:
        sub = Subscription(
            user_id=user.id, plan=plan or "free", status=new_status, billing_provider="paddle",
            provider_customer_id=data.get("customer_id"), provider_subscription_id=data.get("id"),
            current_period_end=period_end,
        )
        db.add(sub)
    else:
        sub.plan = plan or sub.plan
        sub.status = new_status
        sub.billing_provider = "paddle"
        sub.provider_customer_id = data.get("customer_id") or sub.provider_customer_id
        sub.provider_subscription_id = data.get("id") or sub.provider_subscription_id
        sub.current_period_end = period_end or sub.current_period_end

    db.add(AuditLog(actor_user_id=user.id, action="subscription_updated", target_type="subscription", metadata_json={"plan": plan}))
    await db.commit()


async def _cancel_subscription(db: AsyncSession, data: dict) -> None:
    provider_subscription_id = data.get("id")
    if not provider_subscription_id:
        return
    sub = (await db.execute(
        select(Subscription).where(Subscription.provider_subscription_id == provider_subscription_id)
    )).scalar_one_or_none()
    if sub is None:
        return
    sub.status = "canceled"
    sub.plan = "free"
    db.add(AuditLog(actor_user_id=sub.user_id, action="subscription_canceled", target_type="subscription"))
    await db.commit()
