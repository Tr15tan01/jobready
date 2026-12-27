"""
Central plan-limit enforcement. Limits are read from `settings` (env-driven,
section 24) — never hard-coded in a route or component. Swap this to read
from a `plan_limits` DB table later without touching call sites.
"""
from datetime import date
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.user import UsageRecord, User

_LIMITS = {
    plan: {
        "resume_analysis": getattr(settings, f"{key}_RESUME_ANALYSES_MONTHLY"),
        "job_match": getattr(settings, f"{key}_JOB_MATCHES_MONTHLY"),
        "interview_session": getattr(settings, f"{key}_INTERVIEW_SESSIONS_MONTHLY"),
        "speech_practice": getattr(settings, f"{key}_SPEECH_PRACTICE_MONTHLY"),
        "resume_generation": getattr(settings, f"{key}_RESUME_GENERATIONS_MONTHLY"),
        "learning_plan": getattr(settings, f"{key}_LEARNING_PLANS_MONTHLY"),
    }
    for plan, key in (("free", "FREE"), ("premium", "PREMIUM"), ("pro", "PRO"))
}

# Per-session caps (see config). These are what actually bound cost: a
# monthly session limit alone doesn't, since one session could be endless.
SESSION_CAPS = {
    plan: {
        "max_questions": getattr(settings, f"{key}_MAX_QUESTIONS_PER_SESSION"),
        "max_evaluations": getattr(settings, f"{key}_MAX_EVALUATIONS_PER_SESSION"),
        "max_speech_attempts": getattr(settings, f"{key}_MAX_SPEECH_ATTEMPTS"),
    }
    for plan, key in (("free", "FREE"), ("premium", "PREMIUM"), ("pro", "PRO"))
}


SPEECH_TOPICS = {
    plan: getattr(settings, f"{key}_SPEECH_TOPICS")
    for plan, key in (("free", "FREE"), ("premium", "PREMIUM"), ("pro", "PRO"))
}


def speech_topic_limit(plan: str) -> int:
    return SPEECH_TOPICS.get(plan, SPEECH_TOPICS["free"])


def session_caps(plan: str) -> dict:
    return SESSION_CAPS.get(plan, SESSION_CAPS["free"])


def _current_period() -> date:
    today = date.today()
    return today.replace(day=1)


# How each allowance reads in a sentence: "You've used all 3 interviews...".
_NOUNS = {
    "resume_analysis": "resume analyses", "job_match": "job matches", "interview_session": "interviews",
    "speech_practice": "speech sessions", "resume_generation": "AI-built resumes", "learning_plan": "learning plans",
}


def plan_of(user: User) -> str:
    return user.subscription.plan if user.subscription else "free"


def is_paid(plan: str) -> bool:
    return plan in ("premium", "pro")


async def _get_record(db: AsyncSession, user_id: UUID, feature: str) -> UsageRecord | None:
    return (await db.execute(
        select(UsageRecord).where(
            UsageRecord.user_id == user_id,
            UsageRecord.feature == feature,
            UsageRecord.period == _current_period(),
        )
    )).scalars().first()


async def ensure_within_limit(db: AsyncSession, user_id: UUID, plan: str, feature: str) -> None:
    """Refuses the request if this month's allowance is used up. Doesn't
    charge anything: call record_usage() once the user has actually got what
    they asked for, so a failed AI call never costs them a session."""
    limit = _LIMITS.get(plan, _LIMITS["free"]).get(feature)
    if limit is None:
        return  # feature not limited
    record = await _get_record(db, user_id, feature)
    if (record.count if record else 0) >= limit:
        next_step = {
            "free": f"Upgrade to Premium for {_LIMITS['premium'][feature]} a month",
            "premium": f"Upgrade to Pro for {_LIMITS['pro'][feature]} a month",
        }.get(plan)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"You've reached this month's limit of {limit} {_NOUNS.get(feature, feature)} on the "
                   f"{plan.title()} plan. " + (f"{next_step}, or come back on the 1st." if next_step else "It resets on the 1st."),
        )


async def record_usage(db: AsyncSession, user_id: UUID, feature: str) -> None:
    record = await _get_record(db, user_id, feature)
    if record:
        # Incremented in SQL so two requests at once both count.
        record.count = UsageRecord.count + 1
    else:
        db.add(UsageRecord(user_id=user_id, feature=feature, period=_current_period(), count=1))
    await db.commit()
