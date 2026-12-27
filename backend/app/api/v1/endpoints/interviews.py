import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, UploadFile, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.rate_limit import ai_rate_limit, limiter
from app.db.session import get_db
from app.models.interview import (
    AnswerEvaluation, InterviewAnswer, InterviewQuestion, InterviewSession, SpeechMetrics, VisualMetrics,
)
from app.models.job import Job
from app.models.progress import CandidateProgress
from app.models.resume import Resume
from app.models.user import User
from app.prompts.interview_question import is_control_turn, testable_answers
from app.schemas.interview import (
    CompleteSessionResponse,
    EvaluateAnswerRequest,
    EvaluationOut,
    InterviewSessionCreate,
    InterviewSessionOut,
    QuestionOut,
    SessionListItem,
    SessionReportOut,
    SessionType,
    SubmitAnswerRequest,
)
from app.schemas.speech import DeliveryIn, DeliveryOut, VisualMetricsIn, VisualMetricsOut, VoiceAnswerResponse
from app.services.ai.base import get_ai_service
from app.services.answer_checks import finalize_evaluation, is_empty_evaluation
from app.services.auth.jwt import get_current_user
from app.services.delivery import delivery_of, present_delivery
from app.services.session_report import (
    build_report, find_weaknesses, present_evaluation, score_session, summarize_session,
)
from app.services.speech.base import get_speech_provider
from app.services.speech.metrics import compute_speech_metrics
from app.services.usage import ensure_within_limit, plan_of, record_usage, session_caps

MAX_AUDIO_BYTES = 15 * 1024 * 1024  # 15 MB
ALLOWED_AUDIO_TYPES = {"audio/webm", "audio/wav", "audio/mpeg", "audio/mp4", "audio/ogg"}

router = APIRouter()


async def _get_owned_session(db: AsyncSession, user: User, session_id: uuid.UUID) -> InterviewSession:
    result = await db.execute(
        select(InterviewSession)
        .where(InterviewSession.id == session_id, InterviewSession.user_id == user.id)
        .options(
            selectinload(InterviewSession.questions).selectinload(InterviewQuestion.answers)
            .options(selectinload(InterviewAnswer.evaluation), selectinload(InterviewAnswer.speech_metrics))
        )
        # Several steps of a session can share one db session; always re-read,
        # so a new answer or evaluation is never missed.
        .execution_options(populate_existing=True)
    )
    session = result.scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interview session not found")
    return session


def _evaluation_cap(session: InterviewSession, plan: str) -> int:
    caps = session_caps(plan)
    return caps["max_speech_attempts"] if session.session_type == "speech_practice" else caps["max_evaluations"]


def _require_open(session: InterviewSession) -> None:
    if session.status != "in_progress":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="This session is finished. Start a new one to keep practicing.",
        )


async def _job_context(db: AsyncSession, user: User, job_id: Optional[uuid.UUID]) -> tuple[Optional[str], Optional[dict]]:
    """Resolves what role questions should target. A chosen saved job wins
    (title + extracted requirements); otherwise fall back to the user's own
    headline ("I am a ...") so questions still fit their field."""
    if not job_id:
        from app.api.v1.endpoints.me import get_headline
        return await get_headline(db, user), None
    job = (await db.execute(
        select(Job).where(Job.id == job_id, Job.user_id == user.id).options(selectinload(Job.requirements))
    )).scalar_one_or_none()
    if not job:
        return None, None
    req = job.requirements
    requirements = {
        "required_skills": req.required_skills, "responsibilities": req.responsibilities,
        "technologies": req.technologies,
    } if req else None
    return job.title, requirements


async def _candidate_summary(db: AsyncSession, user: User) -> Optional[str]:
    resume = (await db.execute(
        select(Resume).where(Resume.user_id == user.id, Resume.is_primary.is_(True))
        .options(selectinload(Resume.versions))
    )).scalar_one_or_none()
    if not resume or not resume.versions:
        return None
    return (resume.versions[0].content or {}).get("summary")


@router.post("", response_model=InterviewSessionOut, status_code=status.HTTP_201_CREATED)
@limiter.limit(ai_rate_limit)
async def create_session(
    request: Request,
    payload: InterviewSessionCreate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InterviewSession:
    # Checked here, counted when the first answer is scored (evaluate_answer).
    await ensure_within_limit(db, user.id, plan_of(user), "interview_session")

    # Not answered yet, so not counted yet: carry on with that one. It also
    # means opening interviews over and over can't run up AI costs.
    unfinished = await _unscored_interview(db, user, payload)
    if unfinished:
        unfinished.input_mode, unfinished.camera_enabled = payload.input_mode, payload.camera_enabled
        await db.commit()
        return unfinished

    job_title, job_requirements = await _job_context(db, user, payload.job_id)
    candidate_summary = await _candidate_summary(db, user)
    session_id = uuid.uuid4()

    # Ask for the question first: if the AI call fails, nothing has been
    # created and nothing is counted against the user's allowance.
    ai = get_ai_service()
    question = await ai.generate_question(
        db, user.id, mode=payload.mode, difficulty=payload.difficulty, job_title=job_title,
        job_requirements=job_requirements, candidate_summary=candidate_summary,
        previous_qa=[], custom_topic=payload.custom_topic, locale=user.locale, seed=session_id.int,
    )

    session = InterviewSession(
        id=session_id, user_id=user.id, job_id=payload.job_id if job_title else None, mode=payload.mode,
        difficulty=payload.difficulty, custom_topic=payload.custom_topic,
        input_mode=payload.input_mode, camera_enabled=payload.camera_enabled, status="in_progress",
    )
    db.add(session)
    db.add(InterviewQuestion(
        session_id=session.id, order_index=0, category=question.category,
        prompt=question.prompt or "Tell me about yourself and why you're interested in this role.",
    ))
    await db.commit()
    await db.refresh(session, attribute_names=["questions"])
    return session


async def _unscored_interview(db: AsyncSession, user: User, payload: InterviewSessionCreate) -> Optional[InterviewSession]:
    """An interview with the same setup from the last day that has no scored
    answer yet: opened and left, or cut short by an error."""
    scored = (
        select(InterviewQuestion.session_id)
        .join(InterviewAnswer, InterviewAnswer.question_id == InterviewQuestion.id)
        .join(AnswerEvaluation, AnswerEvaluation.answer_id == InterviewAnswer.id)
    )
    return (await db.execute(
        select(InterviewSession)
        .where(
            InterviewSession.user_id == user.id, InterviewSession.session_type == "interview",
            InterviewSession.status == "in_progress", InterviewSession.mode == payload.mode,
            InterviewSession.difficulty == payload.difficulty,
            InterviewSession.job_id.is_not_distinct_from(payload.job_id),
            InterviewSession.custom_topic.is_not_distinct_from(payload.custom_topic),
            InterviewSession.created_at > datetime.now(timezone.utc) - timedelta(days=1),
            InterviewSession.id.not_in(scored),
        )
        .options(selectinload(InterviewSession.questions).selectinload(InterviewQuestion.answers))
        .order_by(InterviewSession.created_at.desc()).limit(1)
    )).scalar_one_or_none()


@router.get("", response_model=list[SessionListItem])
async def list_sessions(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    session_type: Optional[SessionType] = None,
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0),
) -> list[dict]:
    """Past interviews and speech sessions, newest first. Sessions that were
    opened but never answered have nothing to show, so they're left out."""
    answered = (
        select(InterviewQuestion.session_id).join(InterviewAnswer, InterviewAnswer.question_id == InterviewQuestion.id)
    )
    stmt = (
        select(InterviewSession)
        .where(InterviewSession.user_id == user.id, InterviewSession.id.in_(answered))
        .options(selectinload(InterviewSession.questions).selectinload(InterviewQuestion.answers)
                 .selectinload(InterviewAnswer.evaluation))
        .order_by(InterviewSession.created_at.desc()).limit(limit).offset(offset)
    )
    if session_type:
        stmt = stmt.where(InterviewSession.session_type == session_type)
    return [summarize_session(s) for s in (await db.execute(stmt)).scalars().all()]


@router.get("/{session_id}", response_model=InterviewSessionOut)
async def get_session(
    session_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InterviewSession:
    return await _get_owned_session(db, user, session_id)


@router.get("/{session_id}/report", response_model=SessionReportOut)
async def get_report(
    session_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    """Every answer with its feedback, what held the score back, and what to
    practice next. Built from stored evaluations: no AI call."""
    return build_report(await _get_owned_session(db, user, session_id), plan_of(user))


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(
    session_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Deletes one session with its answers, feedback and metrics, and takes
    it out of the user's progress. Monthly usage is not refunded."""
    await _get_owned_session(db, user, session_id)
    await db.execute(delete(CandidateProgress).where(CandidateProgress.interview_session_id == session_id))
    # A database-level delete: every child table cascades from this row.
    await db.execute(delete(InterviewSession).where(InterviewSession.id == session_id))
    await db.commit()


@router.post("/{session_id}/answers", status_code=status.HTTP_201_CREATED)
async def submit_answer(
    session_id: uuid.UUID,
    payload: SubmitAnswerRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    session = await _get_owned_session(db, user, session_id)
    _require_open(session)
    question = next((q for q in session.questions if q.id == payload.question_id), None)
    if question is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found")

    answer = InterviewAnswer(
        question_id=question.id, transcript=payload.transcript, input_mode=payload.input_mode,
        duration_seconds=payload.duration_seconds,
        retry_of_answer_id=question.answer.id if question.answer else None,
    )
    db.add(answer)
    await db.commit()
    await db.refresh(answer)
    return {"id": str(answer.id)}


@router.post("/{session_id}/evaluate", response_model=EvaluationOut)
@limiter.limit(ai_rate_limit)
async def evaluate_answer(
    request: Request,
    session_id: uuid.UUID,
    payload: EvaluateAnswerRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    session = await _get_owned_session(db, user, session_id)
    plan = plan_of(user)

    found = next(((q, a) for q in session.questions for a in q.answers if a.id == payload.answer_id), None)
    if found is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Answer not found")
    question, answer = found
    first_question = question.order_index == 0
    if answer.evaluation:  # a repeated request: return what we have, don't pay twice
        return present_evaluation(answer.evaluation, plan, first_question=first_question)
    _require_open(session)

    # Per-session cap — the thing that actually bounds a session's cost.
    limit = _evaluation_cap(session, plan)
    scored = [a for q in session.questions for a in q.answers if a.evaluation]
    is_speech = session.session_type == "speech_practice"
    if len(scored) >= limit:
        noun = "attempts" if is_speech else "scored answers"
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"You've used all {limit} {noun} for this session on the {plan.title()} plan. "
                   "Finish to see your results" + (", or upgrade for longer sessions." if plan != "pro" else "."),
        )

    # A session counts from its first scored answer. If anything fails before
    # that, it hasn't cost the user one of their sessions.
    feature = "speech_practice" if is_speech else "interview_session"
    charge = not scored
    if charge:
        await ensure_within_limit(db, user.id, plan, feature)

    # A control question is judged together with the answer it tests.
    tested = next(
        ({"question": q.prompt, "answer": a.transcript} for q in session.questions for a in q.answers
         if a.id == question.generated_from_answer_id), None,
    ) if question.is_control else None

    ai = get_ai_service()
    result = await ai.evaluate_answer(
        db, user.id, mode=session.mode, question=question.prompt, answer=answer.transcript, locale=user.locale,
        tested=tested,
    )
    if is_empty_evaluation(result):
        # Better to say so than to store an unexplained 0/10.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="We couldn't score that answer just now. Nothing was counted. Please try again.",
        )
    answered = [q for q in session.questions if q.answers]
    result = finalize_evaluation(
        result, question=question.prompt, answer=answer.transcript, locale=user.locale,
        tested=tested["answer"] if tested else None,
        other_answers=[(n, a.transcript) for n, q in enumerate(answered, 1) if q.id != question.id for a in q.answers],
        earlier_suggestions=[a.evaluation.suggested_answer for a in scored if a.evaluation.suggested_answer],
    )

    evaluation = AnswerEvaluation(
        answer_id=answer.id, score=result.score, strengths=result.strengths,
        improvements=result.improvements, missing_points=result.missing_points,
        suggested_answer=result.suggested_answer, practice_focus=result.practice_focus,
        language_notes=result.language_notes, criteria_breakdown=result.criteria_breakdown,
        claim_check=result.claim_check.model_dump() if result.claim_check else None,
    )
    db.add(evaluation)
    await db.commit()
    if charge:
        await record_usage(db, user.id, feature)
    return present_evaluation(evaluation, plan, first_question=first_question)


@router.post("/{session_id}/next-question", response_model=QuestionOut, status_code=status.HTTP_201_CREATED)
async def next_question(
    session_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InterviewQuestion:
    """Generates the next question based on prior answers — never all
    questions up front (section 14), keeping AI cost proportional to
    actual usage."""
    session = await _get_owned_session(db, user, session_id)
    _require_open(session)

    plan = plan_of(user)
    max_q = session_caps(plan)["max_questions"]
    if len(session.questions) >= max_q:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"This session has reached its {max_q}-question limit on the {plan.title()} plan. "
                   "Finish to see your results" + (", or upgrade for longer sessions." if plan != "pro" else "."),
        )

    if session.questions and not session.questions[-1].best_answer:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Answer the current question first.")

    answered = [q for q in session.questions if q.answer]
    tested_ids = {q.generated_from_answer_id for q in session.questions if q.is_control}
    previous_qa = [
        {
            "question": q.prompt, "answer": q.answer.transcript,
            # Not to be tested (again) by a control question.
            "closed": q.is_control or any(a.id in tested_ids for a in q.answers),
        }
        for q in answered
    ]

    job_title, job_requirements = await _job_context(db, user, session.job_id)
    candidate_summary = await _candidate_summary(db, user)

    ai = get_ai_service()
    generated = await ai.generate_question(
        db, user.id, mode=session.mode, difficulty=session.difficulty, job_title=job_title,
        job_requirements=job_requirements, candidate_summary=candidate_summary,
        previous_qa=previous_qa, custom_topic=session.custom_topic, locale=user.locale, seed=session.id.int,
    )

    # Only trust the model's pick if it's one of the answers it was offered.
    is_control = is_control_turn(len(answered)) and bool(generated.prompt) \
        and generated.about_answer in testable_answers(previous_qa)
    source = answered[generated.about_answer - 1] if is_control else answered[-1] if answered else None

    question = InterviewQuestion(
        session_id=session.id,
        order_index=max((q.order_index for q in session.questions), default=-1) + 1,
        category="Follow-up" if is_control else generated.category,
        is_control=is_control,
        prompt=generated.prompt or "What would you do differently next time?",
        generated_from_answer_id=source.answer.id if source else None,
    )
    db.add(question)
    await db.commit()
    await db.refresh(question)
    return question


@router.post("/{session_id}/complete", response_model=CompleteSessionResponse)
async def complete_session(
    session_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InterviewSession:
    session = await _get_owned_session(db, user, session_id)
    if session.status == "completed":  # a double click must not count twice
        return session

    scores = score_session(session)
    session.overall_score = scores["overall"]
    session.communication_score = scores["communication"]
    session.structure_score = scores["structure"]
    session.technical_score = scores["technical"]
    session.status = "completed"

    # Feed Progress tracking (section 21): one snapshot per completed
    # session, with the weaknesses the report shows, worst first.
    if scores["overall"] is not None:
        db.add(CandidateProgress(
            user_id=user.id,
            recorded_at=datetime.now(timezone.utc),
            interview_session_id=session.id,
            overall_score=session.overall_score,
            technical_score=session.technical_score,
            communication_score=session.communication_score,
            structure_score=session.structure_score,
            recurring_weaknesses=[w["detail"] for w in find_weaknesses(session, limit=5)],
        ))
    await db.commit()
    return session


@router.post(
    "/{session_id}/answers/voice",
    response_model=VoiceAnswerResponse,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit(ai_rate_limit)
async def submit_voice_answer(
    request: Request,
    session_id: uuid.UUID,
    question_id: uuid.UUID,
    audio: UploadFile,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    duration_seconds: Optional[int] = None,
) -> dict:
    """Accepts a voice answer. The audio is transcribed in memory and
    IMMEDIATELY discarded — only the transcript and derived speech
    metrics are ever persisted (section 15/16). No file is written to
    disk or object storage at any point in this request."""
    session = await _get_owned_session(db, user, session_id)
    _require_open(session)
    question = next((q for q in session.questions if q.id == question_id), None)
    if question is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found")
    # Transcribing costs money too, scored or not. Leave room for retakes.
    if sum(len(q.answers) for q in session.questions) >= 2 * _evaluation_cap(session, plan_of(user)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="This session has reached its recording limit. Finish to see your results.",
        )

    if audio.content_type not in ALLOWED_AUDIO_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Unsupported audio format."
        )
    audio_bytes = await audio.read()
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Audio exceeds 15MB limit.")
    if len(audio_bytes) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty audio.")

    provider = get_speech_provider()
    transcript = await provider.transcribe(audio_bytes, audio.content_type, user.locale)
    in_tok, out_tok = provider.last_usage
    from app.core.config import settings as _settings
    from app.models.progress import AIRequest
    from app.services.costs import estimate_cost
    db.add(AIRequest(
        user_id=user.id, feature="transcription", model=_settings.SPEECH_MODEL,
        input_tokens=in_tok, output_tokens=out_tok,
        estimated_cost_usd=round(estimate_cost(_settings.SPEECH_MODEL, in_tok, out_tok), 6),
        cache_hit=False, status="success",
    ))
    del audio_bytes  # explicit: nothing beyond this line ever touches raw audio again

    if not transcript:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Could not transcribe audio — please try again or switch to text.",
        )

    metrics = compute_speech_metrics(transcript, duration_seconds, user.locale)

    answer = InterviewAnswer(
        question_id=question.id, transcript=transcript, input_mode="voice",
        duration_seconds=duration_seconds,
    )
    db.add(answer)
    await db.flush()

    db.add(SpeechMetrics(
        answer_id=answer.id,
        words_per_minute=metrics["words_per_minute"],
        filler_word_count=metrics["filler_word_count"],
        language=metrics["language"],
    ))
    await db.commit()
    await db.refresh(answer)

    return VoiceAnswerResponse(
        answer_id=answer.id, transcript=transcript,
        words_per_minute=metrics["words_per_minute"],
        filler_word_count=metrics["filler_word_count"],
        repeated_word_count=metrics["repeated_word_count"],
    )


@router.post("/{session_id}/answers/{answer_id}/visual-metrics", response_model=VisualMetricsOut)
async def submit_visual_metrics(
    session_id: uuid.UUID,
    answer_id: uuid.UUID,
    payload: VisualMetricsIn,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> VisualMetrics:
    """Stores ONLY the aggregate numbers computed client-side by
    MediaPipe. No frame, image, or video ever reaches this endpoint or
    this server (section 16/44) — camera_enabled on the session is the
    only trace that video coaching was used."""
    session = await _get_owned_session(db, user, session_id)
    answer = next(
        (a for q in session.questions for a in q.answers if a.id == answer_id), None
    )
    if answer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Answer not found")

    existing = (await db.execute(
        select(VisualMetrics).where(VisualMetrics.answer_id == answer_id)
    )).scalar_one_or_none()

    if existing:
        existing.face_visible_pct = payload.face_visible_pct
        existing.eye_contact_pct = payload.eye_contact_pct
        existing.head_movement_score = payload.head_movement_score
        existing.hand_movement_score = payload.hand_movement_score
        existing.posture_notes = payload.posture_notes
        metrics = existing
    else:
        metrics = VisualMetrics(
            answer_id=answer_id, face_visible_pct=payload.face_visible_pct,
            eye_contact_pct=payload.eye_contact_pct, head_movement_score=payload.head_movement_score,
            hand_movement_score=payload.hand_movement_score, posture_notes=payload.posture_notes,
        )
        db.add(metrics)

    if not session.camera_enabled:
        session.camera_enabled = True

    await db.commit()
    await db.refresh(metrics)
    return metrics


@router.post("/{session_id}/answers/{answer_id}/delivery", response_model=DeliveryOut)
async def submit_delivery(
    session_id: uuid.UUID,
    answer_id: uuid.UUID,
    payload: DeliveryIn,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    """Stores how a spoken answer was delivered, as numbers measured in the
    browser, and returns what the user's plan includes. No audio, image or
    video ever reaches this endpoint. No AI call."""
    session = await _get_owned_session(db, user, session_id)
    question, answer = next(
        ((q, a) for q in session.questions for a in q.answers if a.id == answer_id), (None, None)
    )
    if answer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Answer not found")

    # `measure` needs the raw numbers in place first; the score and hedge count
    # are stored too, so trends don't have to reread every transcript.
    raw = payload.model_dump()
    answer.delivery = raw
    measured = delivery_of(answer, user.locale)
    answer.delivery = {**raw, "score": measured["score"], "hedges": len(measured["hedges"])}
    if payload.voice and answer.speech_metrics:
        answer.speech_metrics.pause_count = payload.voice.long_pauses
    if payload.visual:
        session.camera_enabled = True
    await db.commit()
    return present_delivery(measured, plan_of(user), first_question=question.order_index == 0)
