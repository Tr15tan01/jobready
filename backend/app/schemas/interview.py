from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.schemas.speech import DeliveryOut

# "domain" replaces the previously separate "technical"/"system_design"
# modes — depth questions now adapt to whatever field the job is in,
# rather than assuming software engineering (see prompts/interview_question.py).
#
# The six values after "custom" are Speech Practice modes (general
# communication coaching, not tied to a job) — deliberately capped at six
# so the mode picker stays simple rather than sprawling.
InterviewMode = Literal[
    "behavioral", "domain", "hr", "general", "custom",
    "persuasive", "impromptu", "storytelling", "presentation", "debate", "pitch",
]
SessionType = Literal["interview", "speech_practice"]
Difficulty = Literal["easy", "medium", "hard"]
InputMode = Literal["text", "voice", "video"]


class GeneratedQuestion(BaseModel):
    prompt: str = ""
    category: str = "general"
    # Control questions: the number of the earlier answer being tested.
    about_answer: Optional[int] = None

    @field_validator("about_answer", mode="before")
    @classmethod
    def _number_or_none(cls, v):
        # A malformed number must not cost the user their question.
        return int(v) if isinstance(v, (int, float)) or (isinstance(v, str) and v.strip().isdigit()) else None


Verdict = Literal["holds_up", "needs_detail", "mismatch"]


class ClaimCheck(BaseModel):
    """Would an interviewer believe the earlier claim after this answer?
    About the answers, never about the person: nobody is called a liar."""
    verdict: Verdict
    claim: str
    explanation: str = ""
    prepare: str = ""
    # Only for "mismatch": the two statements that disagree, word for word.
    first_quote: str = ""
    second_quote: str = ""


class AnswerEvaluationResult(BaseModel):
    score: float = 0.0
    strengths: list[str] = Field(default_factory=list)
    improvements: list[str] = Field(default_factory=list)
    missing_points: list[str] = Field(default_factory=list)
    suggested_answer: Optional[str] = None
    practice_focus: Optional[str] = None
    language_notes: list[str] = Field(default_factory=list)
    criteria_breakdown: dict[str, float] = Field(default_factory=dict)
    # Default to the harmless reading if the model leaves them out.
    answer_has_content: bool = True
    answer_language_ok: bool = True
    claim_check: Optional[ClaimCheck] = None

    @field_validator("claim_check", mode="before")
    @classmethod
    def _valid_or_none(cls, v):
        # It's an extra: a malformed one must not cost the user their score.
        if not isinstance(v, dict):
            return v if isinstance(v, ClaimCheck) else None
        v = {k: x for k, x in v.items() if x is not None}
        try:
            return ClaimCheck.model_validate(v)
        except ValueError:
            return None


# ---- API request/response models -----------------------------------------

class InterviewSessionCreate(BaseModel):
    job_id: Optional[UUID] = None
    mode: InterviewMode = "general"
    difficulty: Difficulty = "medium"
    input_mode: InputMode = "text"
    camera_enabled: bool = False
    custom_topic: Optional[str] = Field(default=None, max_length=300)


class QuestionOut(BaseModel):
    id: UUID
    order_index: int
    category: Optional[str]
    prompt: str
    is_control: bool = False

    model_config = {"from_attributes": True}


class EvaluationOut(BaseModel):
    score: float
    strengths: list[str]
    improvements: list[str]
    missing_points: list[str]
    suggested_answer: Optional[str]
    practice_focus: Optional[str]
    language_notes: list[str] = Field(default_factory=list)
    criteria_breakdown: Optional[dict]
    claim_check: Optional[ClaimCheck] = None
    # Feedback that exists for this answer but isn't in the user's plan.
    locked: list[str] = Field(default_factory=list)


class AttemptOut(BaseModel):
    """One answer to a question. "One more try" adds another attempt."""
    id: UUID
    transcript: str
    input_mode: str
    created_at: datetime
    words_per_minute: Optional[float] = None
    filler_word_count: Optional[int] = None
    delivery: Optional[DeliveryOut] = None
    evaluation: Optional[EvaluationOut] = None


class ReportQuestionOut(BaseModel):
    number: int
    prompt: str
    category: Optional[str]
    best_score: Optional[float]
    # Control questions: the number of the question whose answer they test.
    checks_number: Optional[int] = None
    attempts: list[AttemptOut]


class WeaknessOut(BaseModel):
    title: str
    detail: str
    score: Optional[float] = None


class ClaimOut(ClaimCheck):
    """A tested claim, as listed in the report."""
    number: int  # the control question
    checks_number: Optional[int] = None


class SessionListItem(BaseModel):
    id: UUID
    session_type: SessionType
    mode: str
    label: str
    status: str
    created_at: datetime
    overall_score: Optional[float]
    answered: int


class SessionReportOut(SessionListItem):
    """Everything about one finished (or abandoned) session: every answer,
    what held the score back, and what to practice next."""
    questions: list[ReportQuestionOut]
    strengths: list[str]
    weaknesses: list[WeaknessOut]
    locked_weaknesses: int = 0
    next_exercise: Optional[str] = None
    criteria: list[WeaknessOut] = Field(default_factory=list)
    claims: list[ClaimOut] = Field(default_factory=list)
    locked: list[str] = Field(default_factory=list)


class InterviewSessionOut(BaseModel):
    id: UUID
    mode: str
    session_type: SessionType = "interview"
    difficulty: str
    input_mode: str
    status: str
    overall_score: Optional[float]
    communication_score: Optional[float]
    technical_score: Optional[float]
    structure_score: Optional[float]
    questions: list[QuestionOut] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class SubmitAnswerRequest(BaseModel):
    question_id: UUID
    # Bounded: the transcript goes straight into an AI prompt. ~12,000
    # characters is over ten minutes of speech.
    transcript: str = Field(min_length=1, max_length=12_000)
    input_mode: InputMode = "text"
    duration_seconds: Optional[int] = None
    retry_of_answer_id: Optional[UUID] = None


class EvaluateAnswerRequest(BaseModel):
    answer_id: UUID


class CompleteSessionResponse(BaseModel):
    id: UUID
    status: str
    overall_score: Optional[float]
    communication_score: Optional[float]
    technical_score: Optional[float]
    structure_score: Optional[float]
    duration_seconds: Optional[int]
