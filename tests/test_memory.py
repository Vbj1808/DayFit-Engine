import json
from datetime import datetime
from pathlib import Path

import pytest

from app.memory import learn_from_override
from app.models import (
    CalendarEvent,
    DayContext,
    OverrideFeedback,
    PreferenceMemory,
    PreferenceSource,
    PreferenceType,
    TimeBlock,
)
from app.planner import plan_day
from app.scoring import score_day, score_task_for_block


ROOT = Path(__file__).resolve().parents[1]
SAMPLE_PATH = ROOT / "samples" / "day_low_readiness.json"


def load_sample_context() -> DayContext:
    return DayContext.model_validate(json.loads(SAMPLE_PATH.read_text()))


def sample_without_preferences() -> DayContext:
    return load_sample_context().model_copy(update={"preferences": []})


def feedback(**overrides) -> OverrideFeedback:
    payload = {
        "task_id": "task-architecture-brief",
        "accepted": False,
        "reason": "I do deep work after 10am",
        "created_at": "2026-06-22T17:30:00-04:00",
    }
    payload.update(overrides)
    return OverrideFeedback.model_validate(payload)


def task_by_id(day_context: DayContext, task_id: str):
    return next(task for task in day_context.tasks if task.id == task_id)


def factor_impact(score, name: str) -> float:
    return next(factor.impact for factor in score.factors if factor.name == name)


def block(start: str, end: str) -> TimeBlock:
    start_dt = datetime.fromisoformat(start)
    end_dt = datetime.fromisoformat(end)
    return TimeBlock.model_validate(
        {
            "start": start,
            "end": end,
            "duration_minutes": int((end_dt - start_dt).total_seconds() // 60),
        }
    )


def test_rejected_deep_work_reason_creates_task_timing_preference():
    updated = learn_from_override(sample_without_preferences(), feedback())

    learned = updated.preferences[-1]
    assert learned.preference_type is PreferenceType.TASK_TIMING
    assert learned.subject == "deep_work"
    assert learned.value == "deep_work after 10:00"
    assert learned.source is PreferenceSource.OVERRIDE
    assert 0.55 <= learned.confidence <= 0.75
    assert learned.last_updated.isoformat() == "2026-06-22T17:30:00-04:00"


def test_edited_start_creates_task_timing_preference():
    updated = learn_from_override(
        sample_without_preferences(),
        feedback(
            reason=None,
            edited_start="2026-06-22T15:00:00-04:00",
            edited_end="2026-06-22T16:00:00-04:00",
        ),
    )

    learned = updated.preferences[-1]
    assert learned.subject == "deep_work"
    assert learned.value == "deep_work around 15:00"
    assert learned.source is PreferenceSource.OVERRIDE


def test_repeated_similar_overrides_increase_confidence_without_duplication():
    context = sample_without_preferences()

    once = learn_from_override(context, feedback())
    twice = learn_from_override(once, feedback(created_at="2026-06-23T09:00:00-04:00"))

    matching = [
        preference
        for preference in twice.preferences
        if preference.subject == "deep_work" and preference.value == "deep_work after 10:00"
    ]
    assert len(matching) == 1
    assert matching[0].confidence > once.preferences[0].confidence
    assert matching[0].last_updated.isoformat() == "2026-06-23T09:00:00-04:00"


def test_confidence_is_clamped_between_zero_and_one():
    existing = PreferenceMemory(
        id="pref-existing",
        preference_type=PreferenceType.TASK_TIMING,
        subject="deep_work",
        value="deep_work after 10:00",
        source=PreferenceSource.OVERRIDE,
        confidence=0.98,
        last_updated="2026-06-20T09:00:00-04:00",
    )
    context = sample_without_preferences().model_copy(update={"preferences": [existing]})

    updated = learn_from_override(context, feedback())

    assert updated.preferences[0].confidence == 1.0


def test_existing_preferences_are_preserved():
    context = load_sample_context()

    updated = learn_from_override(context, feedback())

    assert len(updated.preferences) == len(context.preferences) + 1
    assert updated.preferences[0] == context.preferences[0]


def test_learned_preference_affects_scoring_for_matching_future_block():
    context = sample_without_preferences()
    updated = learn_from_override(context, feedback())
    task = task_by_id(context, "task-architecture-brief")
    early = block("2026-06-22T08:00:00-04:00", "2026-06-22T10:00:00-04:00")
    matching = block("2026-06-22T12:00:00-04:00", "2026-06-22T14:00:00-04:00")

    early_score = score_task_for_block(updated, task, early)
    matching_score = score_task_for_block(updated, task, matching)

    assert factor_impact(matching_score, "task_specific_preference") > factor_impact(
        early_score, "task_specific_preference"
    )


def test_learned_preference_can_affect_planner_top_score_ordering():
    context = sample_without_preferences().model_copy(
        update={
            "calendar_events": [
                CalendarEvent(
                    id="evt-block-midday",
                    title="Unavailable midday",
                    start="2026-06-22T10:00:00-04:00",
                    end="2026-06-22T15:00:00-04:00",
                    event_type="blocked",
                    movable=False,
                    cognitive_load="low",
                    required=True,
                )
            ],
            "preferences": [],
        }
    )
    learned_context = learn_from_override(
        context,
        feedback(
            reason=None,
            edited_start="2026-06-22T08:00:00-04:00",
            edited_end="2026-06-22T09:00:00-04:00",
        ),
    )

    base_deep_work_scores = [
        score for score in score_day(context) if score.task_id == "task-architecture-brief"
    ]
    learned_plan = plan_day(learned_context)
    learned_deep_work_scores = [
        score for score in learned_plan.top_scores if score.task_id == "task-architecture-brief"
    ]

    base_best = max(base_deep_work_scores, key=lambda score: score.score)
    learned_best = learned_deep_work_scores[0]
    assert base_best.block_start.hour == 15
    assert learned_best.block_start.hour == 8


def test_invalid_feedback_for_unknown_task_id_fails_clearly():
    with pytest.raises(ValueError, match="unknown task_id"):
        learn_from_override(
            sample_without_preferences(),
            feedback(task_id="task-missing"),
        )
