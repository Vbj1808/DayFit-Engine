from __future__ import annotations

from collections import defaultdict
from datetime import timedelta

from app.models import (
    CognitiveLoad,
    DayContext,
    DayPlan,
    DecisionTrace,
    EnergyFitScore,
    EventType,
    HrvStatus,
    Recommendation,
    RecommendationAction,
    Task,
    TaskType,
    TraceFactor,
)
from app.scoring import generate_available_blocks, score_day


RESEARCH_BASIS = (
    "Deterministic decision-support score using mocked wearable-style readiness, "
    "sleep, HRV, meeting load, task type, and structured preferences; not a medical claim."
)


def plan_day(day_context: DayContext) -> DayPlan:
    blocks = generate_available_blocks(day_context)
    scores = score_day(day_context)
    scores_by_task = _scores_by_task(scores)
    recommendations = []
    warnings = []

    if not blocks:
        warnings.append("No available workday blocks of at least 30 minutes were found.")
    if _recovery_signal_is_high(day_context):
        warnings.append("Wearable-style signals suggest lower capacity today.")

    recovery = _recovery_recommendation(day_context, scores)
    if recovery:
        recommendations.append(recovery)

    for task in sorted(day_context.tasks, key=lambda item: (-item.priority, item.id)):
        task_scores = scores_by_task.get(task.id, [])
        if not task_scores:
            recommendations.append(_unscheduled_defer(task))
            continue

        best_score = max(task_scores, key=lambda item: (item.score, -item.block_start.timestamp()))
        earliest_score = min(task_scores, key=lambda item: item.block_start)
        max_block_minutes = max(
            int((score.block_end - score.block_start).total_seconds() // 60)
            for score in task_scores
        )

        best_block_minutes = int((best_score.block_end - best_score.block_start).total_seconds() // 60)

        if _should_defer(day_context, task, best_score):
            recommendations.append(_task_recommendation(task, best_score, RecommendationAction.DEFER))
        elif task.priority >= 4 and (
            task.duration_minutes > max_block_minutes or task.duration_minutes > best_block_minutes
        ):
            recommendations.append(_task_recommendation(task, best_score, RecommendationAction.SPLIT))
        elif task.priority >= 4 and best_score.score >= 60 and earliest_score.score >= best_score.score - 10:
            recommendations.append(_task_recommendation(task, earliest_score, RecommendationAction.DO_NOW))
        elif best_score.score >= earliest_score.score + 12:
            recommendations.append(
                _task_recommendation(
                    task,
                    best_score,
                    RecommendationAction.MOVE,
                    comparison_score=earliest_score,
                )
            )
        else:
            action = RecommendationAction.DO_NOW if task.priority >= 4 else RecommendationAction.MOVE
            recommendations.append(_task_recommendation(task, best_score, action))

    top_scores = sorted(scores, key=lambda item: (-item.score, item.task_id, item.block_start))[:10]
    summary = (
        f"{len(recommendations)} recommendations generated from "
        f"{len(blocks)} available blocks and {len(scores)} task/block scores."
    )
    return DayPlan(
        date=day_context.date,
        summary=summary,
        recommendations=recommendations,
        top_scores=top_scores,
        warnings=warnings,
    )


def _scores_by_task(scores: list[EnergyFitScore]) -> dict[str, list[EnergyFitScore]]:
    grouped = defaultdict(list)
    for score in scores:
        grouped[score.task_id].append(score)
    return dict(grouped)


def _should_defer(day_context: DayContext, task: Task, best_score: EnergyFitScore) -> bool:
    if task.priority >= 4 or (task.deadline and task.deadline.date() <= day_context.date):
        return False
    if task.task_type not in {TaskType.ADMIN, TaskType.PERSONAL}:
        return False
    low_capacity = (
        day_context.wearable.readiness_score < 50
        or day_context.wearable.sleep_score < 55
        or day_context.wearable.hrv_status is HrvStatus.BELOW_BASELINE
    )
    return low_capacity or best_score.score < 55


def _task_recommendation(
    task: Task,
    score: EnergyFitScore,
    action: RecommendationAction,
    comparison_score: EnergyFitScore | None = None,
) -> Recommendation:
    target_start = None if action is RecommendationAction.DEFER else score.block_start
    target_end = None if action is RecommendationAction.DEFER else min(
        score.block_end, score.block_start + timedelta(minutes=task.duration_minutes)
    )
    return Recommendation(
        task_id=task.id,
        action=action,
        target_start=target_start,
        target_end=target_end,
        reason=_reason_for(task, score, action, comparison_score),
        trace=_trace_from_score(score, comparison_score),
    )


def _reason_for(
    task: Task,
    score: EnergyFitScore,
    action: RecommendationAction,
    comparison_score: EnergyFitScore | None,
) -> str:
    if action is RecommendationAction.DEFER:
        return (
            f"Defer low-priority {task.task_type.value} because today's capacity signals "
            f"make this a weaker use of usable time; best EnergyFit is {score.score}."
        )
    if action is RecommendationAction.SPLIT:
        return (
            f"Split high-priority work because the task needs {task.duration_minutes} minutes "
            "and no available block can comfortably hold the full session."
        )
    if action is RecommendationAction.MOVE and comparison_score:
        return (
            f"Move to {score.block_start.isoformat()} because its EnergyFit score "
            f"({score.score}) is materially better than the earliest block "
            f"({comparison_score.score})."
        )
    if action is RecommendationAction.DO_NOW:
        return (
            f"Use the earliest suitable block with EnergyFit {score.score} for this "
            f"priority-{task.priority} task."
        )
    return f"Schedule in the best available block with EnergyFit {score.score}."


def _trace_from_score(
    score: EnergyFitScore, comparison_score: EnergyFitScore | None = None
) -> DecisionTrace:
    factors = [
        TraceFactor(
            name=factor.name,
            value={"value": factor.value, "impact": factor.impact},
            explanation=factor.explanation,
        )
        for factor in score.factors
    ]
    factors.append(
        TraceFactor(
            name="energyfit_score",
            value={"score": score.score, "label": score.label.value},
            explanation="The recommendation is chosen from deterministic task/block EnergyFit scores.",
        )
    )
    if comparison_score:
        factors.append(
            TraceFactor(
                name="score_comparison",
                value={
                    "chosen_score": score.score,
                    "earliest_score": comparison_score.score,
                    "delta": round(score.score - comparison_score.score, 2),
                },
                explanation="A materially better block can justify moving a task.",
            )
        )
    return DecisionTrace(
        factors=factors,
        research_basis=RESEARCH_BASIS,
        confidence=score.confidence,
    )


def _recovery_signal_is_high(day_context: DayContext) -> bool:
    return (
        day_context.wearable.readiness_score < 50
        or day_context.wearable.sleep_score < 55
        or day_context.wearable.hrv_status is HrvStatus.BELOW_BASELINE
        or _has_meeting_cluster(day_context)
    )


def _has_meeting_cluster(day_context: DayContext) -> bool:
    meetings = sorted(
        [event for event in day_context.calendar_events if event.event_type is EventType.MEETING],
        key=lambda event: event.start,
    )
    for index, meeting in enumerate(meetings):
        cluster = [meeting]
        for candidate in meetings[index + 1 :]:
            if (candidate.end - meeting.start) <= timedelta(hours=2):
                cluster.append(candidate)
        minutes = sum(int((item.end - item.start).total_seconds() // 60) for item in cluster)
        if len(cluster) >= 2 and minutes >= 60:
            return True
    return False


def _recovery_recommendation(
    day_context: DayContext, scores: list[EnergyFitScore]
) -> Recommendation | None:
    if not _recovery_signal_is_high(day_context):
        return None

    recovery_score = next(
        (
            score
            for score in sorted(scores, key=lambda item: item.block_start)
            if _meeting_fatigue_value(score) >= 2 or score.block_start.hour >= 12
        ),
        scores[0] if scores else None,
    )
    if not recovery_score:
        return None

    target_start = recovery_score.block_start
    target_end = min(recovery_score.block_end, target_start + timedelta(minutes=30))
    factors = [
        TraceFactor(
            name="wearable_readiness",
            value=day_context.wearable.readiness_score,
            explanation="Low readiness indicates lower planning capacity today.",
        ),
        TraceFactor(
            name="sleep_quality",
            value={
                "sleep_score": day_context.wearable.sleep_score,
                "sleep_duration_hours": day_context.wearable.sleep_duration_hours,
            },
            explanation="Poor or short sleep supports adding recovery buffer.",
        ),
        TraceFactor(
            name="hrv_status",
            value=day_context.wearable.hrv_status.value,
            explanation="Below-baseline HRV is treated as a decision-support signal for recovery.",
        ),
        TraceFactor(
            name="meeting_cluster",
            value={"clustered_meetings_present": _has_meeting_cluster(day_context)},
            explanation="Meeting clusters can create fatigue before cognitively demanding work.",
        ),
    ]
    return Recommendation(
        task_id=None,
        action=RecommendationAction.RECOVER,
        target_start=target_start,
        target_end=target_end,
        reason="Add a recovery buffer because readiness, sleep, HRV, or meeting load indicate lower usable time.",
        trace=DecisionTrace(
            factors=factors,
            research_basis=RESEARCH_BASIS,
            confidence=0.72,
        ),
    )


def _meeting_fatigue_value(score: EnergyFitScore) -> int:
    for factor in score.factors:
        if factor.name == "meeting_fatigue":
            return int(factor.value.get("meeting_count_last_2h", 0))
    return 0


def _unscheduled_defer(task: Task) -> Recommendation:
    return Recommendation(
        task_id=task.id,
        action=RecommendationAction.DEFER,
        reason="No available scored block exists for this task today.",
        trace=DecisionTrace(
            factors=[
                TraceFactor(
                    name="available_blocks",
                    value=0,
                    explanation="The workday has no available candidate block of at least 30 minutes.",
                )
            ],
            research_basis=RESEARCH_BASIS,
            confidence=0.6,
        ),
    )
