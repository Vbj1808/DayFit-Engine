from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator


class EventType(str, Enum):
    MEETING = "meeting"
    FOCUS = "focus"
    ADMIN = "admin"
    PERSONAL = "personal"
    RECOVERY = "recovery"
    BLOCKED = "blocked"


class CognitiveLoad(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class TaskType(str, Enum):
    DEEP_WORK = "deep_work"
    MEETING_PREP = "meeting_prep"
    ADMIN = "admin"
    RECOVERY = "recovery"
    PERSONAL = "personal"


class HrvStatus(str, Enum):
    BELOW_BASELINE = "below_baseline"
    NORMAL = "normal"
    ABOVE_BASELINE = "above_baseline"


class RestingHrStatus(str, Enum):
    BELOW_BASELINE = "below_baseline"
    NORMAL = "normal"
    ABOVE_BASELINE = "above_baseline"


class StrainLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class PreferenceType(str, Enum):
    TASK_TIMING = "task_timing"
    MEETING_LOAD = "meeting_load"
    RECOVERY = "recovery"
    OVERRIDE = "override"


class PreferenceSource(str, Enum):
    EXPLICIT_USER = "explicit_user"
    CALENDAR_HISTORY = "calendar_history"
    OVERRIDE = "override"
    DEFAULT = "default"


class RecommendationAction(str, Enum):
    DO_NOW = "DO_NOW"
    MOVE = "MOVE"
    SPLIT = "SPLIT"
    DEFER = "DEFER"
    RECOVER = "RECOVER"


class EnergyFitLabel(str, Enum):
    POOR = "poor"
    FAIR = "fair"
    GOOD = "good"
    EXCELLENT = "excellent"


class CalendarEvent(BaseModel):
    id: str
    title: str
    start: datetime
    end: datetime
    event_type: EventType
    movable: bool
    cognitive_load: CognitiveLoad
    required: bool

    @model_validator(mode="after")
    def validate_time_order(self) -> "CalendarEvent":
        if self.end <= self.start:
            raise ValueError("event end must be after start")
        return self


class Task(BaseModel):
    id: str
    title: str
    task_type: TaskType
    duration_minutes: int = Field(gt=0)
    cognitive_load: CognitiveLoad
    deadline: datetime | None = None
    priority: int = Field(ge=1, le=5)
    movable: bool


class WearableSnapshot(BaseModel):
    date: date
    readiness_score: int = Field(ge=0, le=100)
    sleep_score: int = Field(ge=0, le=100)
    sleep_duration_hours: float = Field(ge=0)
    hrv_status: HrvStatus
    resting_hr_status: RestingHrStatus
    strain_level: StrainLevel


class PreferenceMemory(BaseModel):
    id: str
    preference_type: PreferenceType
    subject: str
    value: str
    source: PreferenceSource
    confidence: float = Field(ge=0.0, le=1.0)
    last_updated: datetime


class OverrideFeedback(BaseModel):
    recommendation_id: str | None = None
    task_id: str
    original_action: RecommendationAction | None = None
    accepted: bool
    edited_start: datetime | None = None
    edited_end: datetime | None = None
    reason: str | None = None
    created_at: datetime

    @model_validator(mode="after")
    def validate_edited_time_order(self) -> "OverrideFeedback":
        if self.edited_start and self.edited_end and self.edited_end <= self.edited_start:
            raise ValueError("edited_end must be after edited_start")
        return self


class DayContext(BaseModel):
    date: date
    timezone: str
    calendar_events: list[CalendarEvent]
    tasks: list[Task]
    wearable: WearableSnapshot
    preferences: list[PreferenceMemory]


class TimeBlock(BaseModel):
    start: datetime
    end: datetime
    duration_minutes: int = Field(gt=0)

    @model_validator(mode="after")
    def validate_time_order(self) -> "TimeBlock":
        if self.end <= self.start:
            raise ValueError("block end must be after start")
        expected_minutes = int((self.end - self.start).total_seconds() // 60)
        if self.duration_minutes != expected_minutes:
            raise ValueError("duration_minutes must match block start and end")
        return self


class ScoreFactor(BaseModel):
    name: str
    value: Any
    impact: float
    explanation: str

    @field_validator("name", "explanation")
    @classmethod
    def require_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty")
        return value


class EnergyFitScore(BaseModel):
    task_id: str
    block_start: datetime
    block_end: datetime
    score: float = Field(ge=0.0, le=100.0)
    label: EnergyFitLabel
    factors: list[ScoreFactor]
    confidence: float = Field(ge=0.0, le=1.0)

    @model_validator(mode="after")
    def validate_time_order(self) -> "EnergyFitScore":
        if self.block_end <= self.block_start:
            raise ValueError("block_end must be after block_start")
        return self


class TraceFactor(BaseModel):
    name: str
    value: Any
    explanation: str

    @field_validator("name", "explanation")
    @classmethod
    def require_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty")
        return value


class DecisionTrace(BaseModel):
    factors: list[TraceFactor]
    research_basis: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)


class Recommendation(BaseModel):
    task_id: str | None = None
    action: RecommendationAction
    target_start: datetime | None = None
    target_end: datetime | None = None
    reason: str
    trace: DecisionTrace

    @model_validator(mode="after")
    def validate_target_time_order(self) -> "Recommendation":
        if self.target_start and self.target_end and self.target_end <= self.target_start:
            raise ValueError("recommendation target_end must be after target_start")
        return self


class DayPlan(BaseModel):
    date: date
    summary: str
    recommendations: list[Recommendation]
    top_scores: list[EnergyFitScore] | None = None
    warnings: list[str]


class ScoreResponse(BaseModel):
    date: date
    scores: list[EnergyFitScore]


class OverrideRequest(BaseModel):
    day_context: DayContext
    feedback: OverrideFeedback


class OverrideResponse(BaseModel):
    updated_context: DayContext
    new_or_updated_preferences: list[PreferenceMemory]
    plan: DayPlan
