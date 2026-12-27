"""
"Download my data": everything stored about one user, as plain JSON.

Walks the tables by foreign key instead of listing fields by hand, so a new
column on any of these tables is exported automatically.
"""
from datetime import date, datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.interview import (
    AnswerEvaluation, InterviewAnswer, InterviewQuestion, InterviewSession, SpeechMetrics, VisualMetrics,
)
from app.models.job import Job, JobMatch, JobRequirement
from app.models.progress import AIRequest, CandidateProgress, LearningItem, LearningPlan
from app.models.resume import CandidateProfile, CandidateSkill, Education, Resume, ResumeVersion, WorkExperience
from app.models.user import Notification, Subscription, UsageRecord, User

# Never exported: credentials and internal bookkeeping.
EXCLUDED = {"hashed_password", "token_version", "is_admin", "embedding", "description_hash"}


def _plain(value):
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def row_to_dict(row) -> dict:
    return {c.key: _plain(getattr(row, c.key)) for c in row.__table__.columns if c.key not in EXCLUDED}


async def export_user_data(db: AsyncSession, user: User) -> dict:
    async def rows(model, condition) -> list:
        return list((await db.execute(select(model).where(condition).order_by(model.created_at))).scalars().all())

    async def owned(model) -> list:
        return await rows(model, model.user_id == user.id)

    async def children(model, column, parents) -> list:
        return await rows(model, column.in_([p.id for p in parents])) if parents else []

    profiles = await owned(CandidateProfile)
    resumes = await owned(Resume)
    jobs = await owned(Job)
    sessions = await owned(InterviewSession)
    questions = await children(InterviewQuestion, InterviewQuestion.session_id, sessions)
    answers = await children(InterviewAnswer, InterviewAnswer.question_id, questions)
    plans = await owned(LearningPlan)

    sections = {
        "subscription": await owned(Subscription),
        "candidate_profile": profiles,
        "work_experience": await children(WorkExperience, WorkExperience.candidate_id, profiles),
        "education": await children(Education, Education.candidate_id, profiles),
        "candidate_skills": await children(CandidateSkill, CandidateSkill.candidate_id, profiles),
        "resumes": resumes,
        "resume_versions": await children(ResumeVersion, ResumeVersion.resume_id, resumes),
        "jobs": jobs,
        "job_requirements": await children(JobRequirement, JobRequirement.job_id, jobs),
        "job_matches": await children(JobMatch, JobMatch.job_id, jobs),
        "practice_sessions": sessions,
        "questions": questions,
        "answers": answers,
        "answer_feedback": await children(AnswerEvaluation, AnswerEvaluation.answer_id, answers),
        "speech_metrics": await children(SpeechMetrics, SpeechMetrics.answer_id, answers),
        "camera_metrics": await children(VisualMetrics, VisualMetrics.answer_id, answers),
        "progress": await owned(CandidateProgress),
        "learning_plans": plans,
        "learning_plan_items": await children(LearningItem, LearningItem.plan_id, plans),
        "monthly_usage": await owned(UsageRecord),
        "notifications": await owned(Notification),
        "ai_request_log": await owned(AIRequest),
    }
    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "account": row_to_dict(user),
        **{name: [row_to_dict(r) for r in found] for name, found in sections.items()},
    }
