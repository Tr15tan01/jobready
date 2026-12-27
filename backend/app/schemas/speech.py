from typing import Annotated, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class VoiceAnswerResponse(BaseModel):
    """Returned right after transcription. The audio itself was never
    stored — only these derived fields persist (section 15/16)."""
    answer_id: UUID
    transcript: str
    words_per_minute: Optional[float]
    filler_word_count: Optional[int]
    repeated_word_count: Optional[int]


class VisualMetricsIn(BaseModel):
    """Computed entirely client-side (MediaPipe, in the browser) and
    submitted as aggregate numbers only — never a frame or video clip
    (section 16/44). Observable-behavior language only."""
    face_visible_pct: float = Field(ge=0, le=100)
    eye_contact_pct: float = Field(ge=0, le=100)
    head_movement_score: float = Field(ge=0, le=100)
    hand_movement_score: Optional[float] = Field(default=None, ge=0, le=100)
    posture_notes: list[str] = Field(default_factory=list)


class VisualMetricsOut(VisualMetricsIn):
    model_config = {"from_attributes": True}


# ---- Delivery (services/delivery.py) --------------------------------------
# Numbers measured in the browser. Bounded, because they come from the client.

Percent = Annotated[float, Field(ge=0, le=100)]
Seconds = Annotated[float, Field(ge=0, le=3600)]


class VisualMoment(BaseModel):
    at: Seconds
    seconds: Seconds
    kind: Literal["down", "up", "side", "out_of_frame"]


class VoiceMoment(BaseModel):
    at: Seconds
    seconds: Seconds
    kind: Literal["pause"]


class DeliveryVisualIn(BaseModel):
    face_visible_pct: Percent
    eye_contact_pct: Percent
    head_movement_score: Percent
    smile_pct: Optional[Percent] = None
    smiled_at_start: bool = False
    frown_pct: Optional[Percent] = None
    expression_range: Optional[Percent] = None
    moments: list[VisualMoment] = Field(default_factory=list, max_length=60)


class DeliveryVoiceIn(BaseModel):
    seconds: Seconds
    start_delay: Seconds
    long_pauses: int = Field(ge=0, le=500)
    longest_pause: Seconds
    # Loudness of the speech itself (dBFS); None if no speech was heard.
    level_db: Optional[float] = Field(default=None, ge=-120, le=0)
    # How much quieter the last fifth was, in dB.
    fade_db: Optional[float] = Field(default=None, ge=-60, le=60)
    # Spread of the pitch in semitones, so high and low voices compare fairly.
    pitch_range: Optional[float] = Field(default=None, ge=0, le=60)
    moments: list[VoiceMoment] = Field(default_factory=list, max_length=60)


class DeliveryIn(BaseModel):
    visual: Optional[DeliveryVisualIn] = None
    voice: Optional[DeliveryVoiceIn] = None


class DeliveryRow(BaseModel):
    key: str
    label: str
    value: str
    note: str
    score: Optional[int] = None
    tone: Literal["good", "fix", "info"]


class HedgeOut(BaseModel):
    phrase: str
    quote: str


class MomentOut(BaseModel):
    at: float
    seconds: float
    text: str


class DeliveryOut(BaseModel):
    """One answer's delivery, as the user's plan sees it."""
    rows: list[DeliveryRow]
    hedges: list[HedgeOut] = Field(default_factory=list)
    score: Optional[int] = None
    moments: list[MomentOut] = Field(default_factory=list)
    locked: list[str] = Field(default_factory=list)
    locked_pro: list[str] = Field(default_factory=list)
