import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.rate_limit import limiter
from app.db.session import get_db
from app.models.interview import InterviewSession
from app.models.progress import CandidateProgress
from app.models.resume import CandidateProfile
from app.models.user import User
from app.schemas.auth import ChangePasswordRequest, UpdateProfileRequest
from app.services.auth.jwt import get_current_user
from app.services.auth.security import hash_password, verify_password
from app.services.billing.base import get_billing_provider
from app.services.data_export import export_user_data

router = APIRouter()
logger = logging.getLogger("jobready.account")


async def get_headline(db: AsyncSession, user: User) -> str | None:
    profile = (await db.execute(
        select(CandidateProfile).where(CandidateProfile.user_id == user.id)
    )).scalar_one_or_none()
    return profile.headline if profile else None


@router.get("")
async def read_me(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    return {
        "headline": await get_headline(db, user),
        "id": str(user.id),
        "email": user.email,
        "full_name": user.full_name,
        "locale": user.locale,
        "email_verified": user.email_verified_at is not None,
        "plan": user.subscription.plan if user.subscription else "free",
    }


@router.patch("")
async def update_profile(
    payload: UpdateProfileRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    if payload.full_name is not None:
        user.full_name = payload.full_name
    if payload.locale is not None:
        if payload.locale not in settings.supported_locales_list:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported locale")
        user.locale = payload.locale
    if payload.headline is not None:
        # Stored on the existing candidate profile (created on first use),
        # so no schema migration is needed.
        profile = (await db.execute(
            select(CandidateProfile).where(CandidateProfile.user_id == user.id)
        )).scalar_one_or_none()
        if profile is None:
            profile = CandidateProfile(user_id=user.id)
            db.add(profile)
        profile.headline = payload.headline.strip() or None
    await db.commit()
    await db.refresh(user)
    return {
        "id": str(user.id), "email": user.email, "full_name": user.full_name, "locale": user.locale,
        "headline": await get_headline(db, user),
    }


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    payload: ChangePasswordRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    if user.hashed_password is None or not verify_password(payload.current_password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Current password is incorrect")
    user.hashed_password = hash_password(payload.new_password)
    user.token_version += 1  # log out every other session on password change
    await db.commit()


@router.get("/export")
@limiter.limit("10/hour")
async def export_data(
    request: Request,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> JSONResponse:
    """Everything stored about the user, as a JSON download. Includes the
    full stored feedback on every plan: it's their data."""
    return JSONResponse(
        await export_user_data(db, user),
        headers={"Content-Disposition": 'attachment; filename="jobready-data.json"', "Cache-Control": "no-store"},
    )


@router.delete("/practice-history", status_code=status.HTTP_204_NO_CONTENT)
async def delete_practice_history(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Deletes every interview and speech session, with their answers,
    feedback and progress. Resumes, jobs and the account stay."""
    await db.execute(delete(CandidateProgress).where(CandidateProgress.user_id == user.id))
    await db.execute(delete(InterviewSession).where(InterviewSession.user_id == user.id))
    await db.commit()


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Section 30 (privacy): the candidate can delete their account and
    all associated data at any time. Every model FK to users.id cascades
    on delete, so this one delete removes resumes, jobs, interviews,
    metrics, cached AI results, everything. The only trace left is the
    anonymous AI cost log, whose user_id is set to null.

    A live paid subscription is cancelled first. If that fails the account is
    kept: deleting it would leave the user paying with no way to stop."""
    sub = user.subscription
    if sub and sub.provider_subscription_id and sub.status != "canceled":
        try:
            await get_billing_provider().cancel_subscription(sub.provider_subscription_id, immediately=True)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Could not cancel the subscription during account deletion")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="We couldn't cancel your subscription, so your account was not deleted. Please try again in a few minutes.",
            ) from exc
    await db.delete(user)
    await db.commit()
