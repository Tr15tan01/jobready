"""
Usage and plan endpoints — powers the "what am I allowed, what have I
used" view in Settings. Limits come from the central config
(services/usage.py), never hard-coded in the frontend.
"""
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.user import UsageRecord, User
from app.prompts.interview_question import control_questions_in
from app.services.auth.jwt import get_current_user
from app.core.config import settings
from app.services.usage import _LIMITS, plan_of, session_caps, speech_topic_limit

router = APIRouter()

FEATURE_LABELS = {
    "resume_analysis": "Resume analyses",
    "job_match": "Job matches",
    "interview_session": "Interview sessions",
    "speech_practice": "Speech practice sessions",
    "resume_generation": "AI resume generations",
    "learning_plan": "Learning plans",
}

def _plan_descriptions() -> dict:
    """Built from the live config so the listed numbers can never drift
    from what's enforced. Lists only differences that actually exist in
    code; the pricing page and Settings both render exactly this."""
    def quota(plan: str) -> list[str]:
        L, caps, topics = _LIMITS[plan], session_caps(plan), speech_topic_limit(plan)
        top = "All " if plan == "pro" else ""
        return [
            f"{L['interview_session']} interviews a month, up to {caps['max_questions']} questions each",
            f"{L['speech_practice']} speech sessions a month, {caps['max_speech_attempts']} attempts each",
            f"{top}{topics} topics per speech type",
            f"{L['job_match']} job matches · {L['resume_analysis']} resume analyses · {L['resume_generation']} AI-built resumes",
        ]

    def plans_line(plan: str) -> str:
        n = _LIMITS[plan]["learning_plan"]
        return f"{n} personalized learning plan{'s' if n != 1 else ''} a month"

    def controls(plan: str) -> int:
        return control_questions_in(session_caps(plan)["max_questions"])

    return {
        "free": {
            "name": "Free", "price": "$0", "tagline": "Try it properly, no card needed.",
            "features": [
                *quota("free"), plans_line("free"),
                "Score, strengths and improvements on every answer",
                "Full feedback on the first question of each session",
                f"{controls('free')} control question per interview: does your story hold up?",
                "Session report with your biggest weakness",
                "Text, voice and video answers, with video analyzed on your device",
            ],
        },
        "premium": {
            "name": "Premium", "price": f"${settings.PREMIUM_PRICE_USD:g}/mo", "tagline": "For an active job search.",
            "features": [
                *quota("premium"), plans_line("premium"),
                "A stronger version of every answer, built only from what you said",
                "Score breakdown on every answer: see exactly where points were lost",
                f"{controls('premium')} control questions per interview, showing what didn't hold up and how to prepare",
                "Grammar and wording fixes on every answer",
                "Full session report: top 3 weaknesses and your next exercise",
                "Full delivery analysis: eye tracking, expression, movement, pauses, voice energy, filler and hedging words",
            ],
        },
        "pro": {
            "name": "Pro", "price": f"${settings.PRO_PRICE_USD:g}/mo", "tagline": "For intensive preparation.",
            "features": [
                "Everything in Premium", *quota("pro"), plans_line("pro"),
                f"{controls('pro')} control questions per interview",
                "Delivery score out of 100 on every spoken answer",
                "Timeline of each answer: when you looked away or went silent",
                "Delivery trends: see what improves from session to session",
                "Our longest interviews, with the most room for retries",
            ],
        },
    }


def _current_period() -> date:
    return date.today().replace(day=1)


@router.get("")
async def get_usage(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    """Current plan, its limits, and how much of each the user has spent
    this calendar month."""
    plan = plan_of(user)
    limits = _LIMITS.get(plan, _LIMITS["free"])
    period = _current_period()

    rows = (await db.execute(
        select(UsageRecord).where(
            UsageRecord.user_id == user.id, UsageRecord.period == period,
        )
    )).scalars().all()
    used = {r.feature: r.count for r in rows}

    return {
        "plan": plan,
        "period": period.isoformat(),
        "features": [
            {
                "key": feature,
                "label": FEATURE_LABELS.get(feature, feature),
                "used": used.get(feature, 0),
                "limit": limit,
                "remaining": max(0, limit - used.get(feature, 0)),
            }
            for feature, limit in limits.items()
        ],
    }


@router.get("/plans")
async def get_plans() -> dict:
    """Plan comparison, including each plan's monthly limits. Public so
    the pricing view can render without a session."""
    return {
        "plans": [
            {
                **_plan_descriptions()[plan_key],
                "key": plan_key,
                "session_caps": session_caps(plan_key),
                "speech_topics": speech_topic_limit(plan_key),
                "limits": [
                    {"key": f, "label": FEATURE_LABELS.get(f, f), "limit": lim}
                    for f, lim in _LIMITS[plan_key].items()
                ],
            }
            for plan_key in ("free", "premium", "pro")
        ]
    }
