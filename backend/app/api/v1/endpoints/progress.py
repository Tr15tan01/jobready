from datetime import datetime, timedelta, timezone
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.interview import (
    AnswerEvaluation, InterviewAnswer, InterviewQuestion, InterviewSession, SpeechMetrics,
)
from app.models.job import Job, JobMatch
from app.models.progress import CandidateProgress
from app.models.user import User
from app.schemas.progress import ProgressPointOut, ProgressSummaryOut
from app.services.auth.jwt import get_current_user
from app.services.delivery import build_trend
from app.services.progress_analytics import AnswerRecord, SessionRecord, build_activity, type_label
from app.services.usage import plan_of
from app.services.session_report import READINESS_MIN_ANSWERS, READINESS_MIN_SESSIONS, readiness

router = APIRouter()


@router.get("", response_model=ProgressSummaryOut)
async def get_progress(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ProgressSummaryOut:
    # Most recent job match across all the candidate's jobs — stands in
    # for "Resume Match" on the dashboard (section 8).
    latest_match = (await db.execute(
        select(JobMatch).join(Job, JobMatch.job_id == Job.id).where(Job.user_id == user.id)
        .order_by(JobMatch.created_at.desc()).limit(1)
    )).scalar_one_or_none()

    history_rows = (await db.execute(
        select(CandidateProgress, InterviewSession.session_type, InterviewSession.mode)
        .join(InterviewSession, CandidateProgress.interview_session_id == InterviewSession.id)
        .where(CandidateProgress.user_id == user.id)
        .order_by(CandidateProgress.recorded_at.asc())
    )).all()
    rows = [r[0] for r in history_rows]
    latest_progress = rows[-1] if rows else None

    weakest_areas = _current_weaknesses(rows)
    recommended_action = _recommend_next_action(latest_match, latest_progress, weakest_areas)

    # How many questions were scored in each session. Only substantial
    # interviews count towards readiness, never a single answer.
    answered = dict((await db.execute(
        select(InterviewQuestion.session_id, func.count(func.distinct(InterviewQuestion.id)))
        .join(InterviewAnswer, InterviewAnswer.question_id == InterviewQuestion.id)
        .join(AnswerEvaluation, AnswerEvaluation.answer_id == InterviewAnswer.id)
        .join(InterviewSession, InterviewSession.id == InterviewQuestion.session_id)
        .where(InterviewSession.user_id == user.id)
        .group_by(InterviewQuestion.session_id)
    )).all())
    interviews = [
        r for r, session_type, _ in reversed(history_rows)
        if session_type == "interview" and answered.get(r.interview_session_id, 0) >= READINESS_MIN_ANSWERS
    ]
    communication = [r.communication_score for r in reversed(rows) if r.communication_score is not None]
    technical = [r.technical_score for r in interviews if r.technical_score is not None]

    return ProgressSummaryOut(
        resume_match_pct=latest_match.overall_score if latest_match else None,
        interview_readiness_pct=readiness([r.overall_score for r in interviews]),
        communication_pct=readiness(communication),
        technical_readiness_pct=readiness(technical),
        readiness_min_sessions=READINESS_MIN_SESSIONS,
        readiness_min_answers=READINESS_MIN_ANSWERS,
        interviews_counted=len(interviews),
        communication_sessions_counted=len(communication),
        technical_interviews_counted=len(technical),
        recent_interview_score=next((r.overall_score for r, t, _ in reversed(history_rows) if t == "interview"), None),
        weakest_areas=weakest_areas,
        recommended_next_action=recommended_action,
        history=[
            ProgressPointOut(
                recorded_at=r.recorded_at, overall_score=r.overall_score, technical_score=r.technical_score,
                communication_score=r.communication_score, structure_score=r.structure_score,
                session_id=r.interview_session_id, session_type=session_type, label=type_label(session_type, mode),
            )
            for r, session_type, mode in history_rows
        ],
    )


def _current_weaknesses(rows_oldest_first: list[CandidateProgress], limit: int = 5) -> list[str]:
    """The top points from the latest sessions, newest first. The feedback is
    free text, so counting repeats never found any, and ties went to the
    OLDEST session: the list never changed however much you practiced."""
    out: list[str] = []
    for row in reversed(rows_oldest_first[-5:]):
        out += [w for w in (row.recurring_weaknesses or [])[:2] if w not in out]
    return out[:limit]


def _recommend_next_action(
    latest_match: Optional[JobMatch], latest_progress: Optional[CandidateProgress], weakest_areas: list[str],
) -> str:
    if latest_match is None:
        return "Paste a job description to see how your resume matches."
    if latest_progress is None:
        return "Run a practice interview to set your baseline."
    if weakest_areas:
        return f"Work on this next: {weakest_areas[0]}"
    if latest_match.gaps:
        return f"Address this gap in your resume or plan: {latest_match.gaps[0]}."
    return "Keep practicing to build consistency across sessions."


# Streaks and totals look back this far; the chart window is `days`.
HISTORY_DAYS = 365


@router.get("/activity")
async def get_activity(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    days: int = Query(30, ge=7, le=90),
    tz_offset_minutes: int = Query(0, ge=-840, le=840, description="Browser's Date.getTimezoneOffset()"),
) -> dict:
    """Daily activity, streaks, breakdown by type, score distribution,
    delivery trends and insights. Days are counted in the user's local
    time (the browser sends its UTC offset) so a late-evening session
    lands on the right day. Aggregates only — no transcripts."""
    # getTimezoneOffset() is minutes *behind* UTC (e.g. -240 for UTC+4).
    shift = timedelta(minutes=-tz_offset_minutes)
    now_local = datetime.now(timezone.utc) + shift
    since = datetime.now(timezone.utc) - timedelta(days=HISTORY_DAYS)

    answer_rows = (await db.execute(
        select(
            InterviewAnswer.created_at, InterviewAnswer.duration_seconds,
            InterviewSession.id, InterviewSession.session_type, InterviewSession.mode,
            AnswerEvaluation.score, SpeechMetrics.words_per_minute, SpeechMetrics.filler_word_count,
            InterviewAnswer.delivery,
        )
        .join(InterviewQuestion, InterviewAnswer.question_id == InterviewQuestion.id)
        .join(InterviewSession, InterviewQuestion.session_id == InterviewSession.id)
        .outerjoin(AnswerEvaluation, AnswerEvaluation.answer_id == InterviewAnswer.id)
        .outerjoin(SpeechMetrics, SpeechMetrics.answer_id == InterviewAnswer.id)
        .where(InterviewSession.user_id == user.id, InterviewAnswer.created_at >= since)
        .order_by(InterviewAnswer.created_at.asc())
    )).all()

    session_rows = (await db.execute(
        select(InterviewSession.created_at, InterviewSession.session_type, InterviewSession.mode, InterviewSession.status, InterviewSession.id)
        .where(InterviewSession.user_id == user.id, InterviewSession.created_at >= since)
    )).all()

    # A session that was opened and never answered isn't practice.
    answered_ids = {r[2] for r in answer_rows}
    session_rows = [r for r in session_rows if r[4] in answered_ids]

    answers = [
        AnswerRecord(
            at=(r[0] + shift), session_id=str(r[2]), session_type=r[3], mode=r[4], duration_seconds=r[1],
            score=r[5], wpm=r[6], fillers=r[7],
            # Only answers with real eye tracking. Older ones measured which way
            # the head was turned, so mixing them would show a drop that isn't real.
            eye_contact=((r[8] or {}).get("visual") or {}).get("eye_contact_pct"),
        )
        for r in answer_rows
    ]
    sessions = [
        SessionRecord(at=(r[0] + shift), session_type=r[1], mode=r[2], completed=r[3] == "completed")
        for r in session_rows
    ]
    # Delivery over time is a Pro feature; others only learn that it exists.
    delivery = build_trend([
        {"at": r[0] + shift, "session_id": str(r[2]), "label": type_label(r[3], r[4]), "delivery": r[8]}
        for r in answer_rows if r[8]
    ]) if plan_of(user) == "pro" else None
    return {**build_activity(answers, sessions, today=now_local.date(), days=days), "delivery": delivery}
