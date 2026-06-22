import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.models import (
    CalendarEvent,
    DayContext,
    DecisionTrace,
    Recommendation,
    RecommendationAction,
    Task,
    TraceFactor,
    WearableSnapshot,
    PreferenceMemory,
)


ROOT = Path(__file__).resolve().parents[1]


def test_sample_day_loads_successfully():
    sample = json.loads((ROOT / "samples" / "day_low_readiness.json").read_text())

    context = DayContext.model_validate(sample)

    assert context.date.isoformat() == "2026-06-22"
    assert context.wearable.readiness_score == 42
    assert len(context.calendar_events) >= 4
    assert any(task.cognitive_load == "high" for task in context.tasks)


def test_invalid_event_time_fails_validation():
    with pytest.raises(ValidationError, match="event end must be after start"):
        CalendarEvent.model_validate(
            {
                "id": "evt-invalid",
                "title": "Invalid block",
                "start": "2026-06-22T10:00:00-04:00",
                "end": "2026-06-22T09:30:00-04:00",
                "event_type": "meeting",
                "movable": True,
                "cognitive_load": "medium",
                "required": True,
            }
        )


def test_invalid_wearable_score_fails_validation():
    with pytest.raises(ValidationError):
        WearableSnapshot.model_validate(
            {
                "date": "2026-06-22",
                "readiness_score": 101,
                "sleep_score": 70,
                "sleep_duration_hours": 6.5,
                "hrv_status": "normal",
                "resting_hr_status": "normal",
                "strain_level": "medium",
            }
        )


def test_invalid_task_priority_fails_validation():
    with pytest.raises(ValidationError):
        Task.model_validate(
            {
                "id": "task-invalid",
                "title": "Invalid priority task",
                "task_type": "deep_work",
                "duration_minutes": 30,
                "cognitive_load": "high",
                "deadline": None,
                "priority": 6,
                "movable": True,
            }
        )


def test_invalid_preference_confidence_fails_validation():
    with pytest.raises(ValidationError):
        PreferenceMemory.model_validate(
            {
                "id": "pref-invalid",
                "preference_type": "task_timing",
                "subject": "deep_work",
                "value": "Prefer deep work after 10am.",
                "source": "explicit_user",
                "confidence": 1.2,
                "last_updated": "2026-06-20T15:00:00-04:00",
            }
        )


def test_recommendation_and_decision_trace_can_be_constructed():
    trace = DecisionTrace(
        factors=[
            TraceFactor(
                name="readiness_score",
                value=42,
                explanation="Low readiness reduces confidence in immediate deep work.",
            )
        ],
        research_basis="Wearable readiness is treated as decision support, not prediction.",
        confidence=0.74,
    )

    recommendation = Recommendation(
        task_id="task-architecture-brief",
        action=RecommendationAction.DEFER,
        target_start="2026-06-22T13:00:00-04:00",
        target_end="2026-06-22T15:00:00-04:00",
        reason="Delay high-cognitive-load work until after morning sleep inertia and meetings.",
        trace=trace,
    )

    assert recommendation.action is RecommendationAction.DEFER
    assert recommendation.trace.factors[0].name == "readiness_score"
