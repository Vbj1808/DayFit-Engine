import json
from pathlib import Path

from app.models import (
    DayContext,
    EnergyFitScore,
    HrvStatus,
    TimeBlock,
    WearableSnapshot,
)
from app.scoring import generate_available_blocks, score_day, score_task_for_block


ROOT = Path(__file__).resolve().parents[1]


def load_sample_context() -> DayContext:
    sample = json.loads((ROOT / "samples" / "day_low_readiness.json").read_text())
    return DayContext.model_validate(sample)


def task_by_id(day_context: DayContext, task_id: str):
    return next(task for task in day_context.tasks if task.id == task_id)


def factor_by_name(score: EnergyFitScore, name: str):
    return next(factor for factor in score.factors if factor.name == name)


def make_block(start: str, end: str) -> TimeBlock:
    return TimeBlock.model_validate(
        {
            "start": start,
            "end": end,
            "duration_minutes": 120,
        }
    )


def test_sample_day_produces_available_blocks():
    context = load_sample_context()

    blocks = generate_available_blocks(context)

    assert blocks
    assert all(block.duration_minutes >= 30 for block in blocks)


def test_score_day_returns_energy_fit_scores_for_task_block_pairs():
    context = load_sample_context()
    blocks = generate_available_blocks(context)

    scores = score_day(context)

    assert scores
    assert len(scores) == len(context.tasks) * len(blocks)
    assert all(isinstance(score, EnergyFitScore) for score in scores)


def test_deep_work_scores_lower_when_readiness_and_sleep_are_poor():
    context = load_sample_context()
    deep_work = task_by_id(context, "task-architecture-brief")
    block = make_block("2026-06-22T12:00:00-04:00", "2026-06-22T14:00:00-04:00")

    low_score = score_task_for_block(context, deep_work, block)
    rested_context = context.model_copy(
        update={
            "wearable": WearableSnapshot(
                date=context.wearable.date,
                readiness_score=92,
                sleep_score=91,
                sleep_duration_hours=8.0,
                hrv_status=HrvStatus.NORMAL,
                resting_hr_status=context.wearable.resting_hr_status,
                strain_level=context.wearable.strain_level,
            )
        }
    )
    rested_score = score_task_for_block(rested_context, deep_work, block)

    assert low_score.score < rested_score.score


def test_deep_work_after_10am_preference_boosts_matching_blocks():
    context = load_sample_context()
    deep_work = task_by_id(context, "task-architecture-brief")
    early_block = make_block("2026-06-22T08:00:00-04:00", "2026-06-22T10:00:00-04:00")
    matching_block = make_block("2026-06-22T12:00:00-04:00", "2026-06-22T14:00:00-04:00")

    early_score = score_task_for_block(context, deep_work, early_block)
    matching_score = score_task_for_block(context, deep_work, matching_block)

    early_preference = factor_by_name(early_score, "task_specific_preference")
    matching_preference = factor_by_name(matching_score, "task_specific_preference")
    assert matching_preference.impact > early_preference.impact


def test_admin_tasks_are_less_penalized_than_deep_work_on_low_readiness_days():
    context = load_sample_context()
    deep_work = task_by_id(context, "task-architecture-brief")
    admin = task_by_id(context, "task-expense-cleanup")
    block = make_block("2026-06-22T12:00:00-04:00", "2026-06-22T14:00:00-04:00")

    deep_work_score = score_task_for_block(context, deep_work, block)
    admin_score = score_task_for_block(context, admin, block)

    assert admin_score.score > deep_work_score.score
    assert factor_by_name(admin_score, "wearable_readiness").impact > factor_by_name(
        deep_work_score, "wearable_readiness"
    ).impact


def test_meeting_fatigue_penalizes_blocks_after_clustered_meetings():
    context = load_sample_context()
    deep_work = task_by_id(context, "task-architecture-brief")
    clustered_block = make_block("2026-06-22T15:00:00-04:00", "2026-06-22T17:00:00-04:00")
    calmer_block = make_block("2026-06-22T16:00:00-04:00", "2026-06-22T18:00:00-04:00")

    clustered_score = score_task_for_block(context, deep_work, clustered_block)
    calmer_score = score_task_for_block(context, deep_work, calmer_block)

    assert factor_by_name(clustered_score, "meeting_fatigue").impact < factor_by_name(
        calmer_score, "meeting_fatigue"
    ).impact


def test_scores_are_clamped_between_0_and_100():
    context = load_sample_context()
    scores = score_day(context)

    assert all(0 <= score.score <= 100 for score in scores)


def test_every_energy_fit_score_includes_named_factors_and_explanations():
    context = load_sample_context()
    score = score_day(context)[0]
    factor_names = {factor.name for factor in score.factors}

    assert {
        "wearable_readiness",
        "sleep_quality",
        "hrv_status",
        "strain_level",
        "circadian_window",
        "task_specific_preference",
        "meeting_fatigue",
        "duration_fit",
    } <= factor_names
    assert all(factor.explanation for factor in score.factors)
