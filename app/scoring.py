from __future__ import annotations

import re
from datetime import datetime, time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.models import (
    CognitiveLoad,
    DayContext,
    EnergyFitLabel,
    EnergyFitScore,
    EventType,
    HrvStatus,
    PreferenceType,
    ScoreFactor,
    StrainLevel,
    Task,
    TaskType,
    TimeBlock,
)


WORKDAY_START = time(8, 0)
WORKDAY_END = time(18, 0)
MIN_BLOCK_MINUTES = 30


def generate_available_blocks(day_context: DayContext) -> list[TimeBlock]:
    tz = _timezone_for(day_context)
    work_start = datetime.combine(day_context.date, WORKDAY_START, tzinfo=tz)
    work_end = datetime.combine(day_context.date, WORKDAY_END, tzinfo=tz)

    busy_ranges = []
    for event in day_context.calendar_events:
        start = max(event.start.astimezone(tz), work_start)
        end = min(event.end.astimezone(tz), work_end)
        if end > start:
            busy_ranges.append((start, end))

    busy_ranges.sort(key=lambda item: item[0])
    merged_busy = []
    for start, end in busy_ranges:
        if not merged_busy or start > merged_busy[-1][1]:
            merged_busy.append([start, end])
        else:
            merged_busy[-1][1] = max(merged_busy[-1][1], end)

    blocks = []
    cursor = work_start
    for busy_start, busy_end in merged_busy:
        if busy_start > cursor:
            block = _make_block(cursor, busy_start)
            if block.duration_minutes >= MIN_BLOCK_MINUTES:
                blocks.append(block)
        cursor = max(cursor, busy_end)

    if cursor < work_end:
        block = _make_block(cursor, work_end)
        if block.duration_minutes >= MIN_BLOCK_MINUTES:
            blocks.append(block)

    return blocks


def score_task_for_block(
    day_context: DayContext, task: Task, block: TimeBlock
) -> EnergyFitScore:
    factors = [
        _wearable_readiness_factor(day_context, task),
        _sleep_quality_factor(day_context, task),
        _hrv_status_factor(day_context, task),
        _strain_level_factor(day_context, task),
        _circadian_window_factor(task, block),
        _task_specific_preference_factor(day_context, task, block),
        _meeting_fatigue_factor(day_context, task, block),
        _duration_fit_factor(task, block),
    ]

    raw_score = 70 + sum(factor.impact for factor in factors)
    score = _clamp(raw_score, 0, 100)
    return EnergyFitScore(
        task_id=task.id,
        block_start=block.start,
        block_end=block.end,
        score=round(score, 2),
        label=_label_for(score),
        factors=factors,
        confidence=_confidence_for(day_context, factors),
    )


def score_day(day_context: DayContext) -> list[EnergyFitScore]:
    blocks = generate_available_blocks(day_context)
    return [
        score_task_for_block(day_context, task, block)
        for task in day_context.tasks
        for block in blocks
    ]


def _make_block(start: datetime, end: datetime) -> TimeBlock:
    minutes = int((end - start).total_seconds() // 60)
    return TimeBlock(start=start, end=end, duration_minutes=minutes)


def _timezone_for(day_context: DayContext):
    try:
        return ZoneInfo(day_context.timezone)
    except ZoneInfoNotFoundError:
        if day_context.calendar_events:
            return day_context.calendar_events[0].start.tzinfo
        return None


def _wearable_readiness_factor(day_context: DayContext, task: Task) -> ScoreFactor:
    readiness = day_context.wearable.readiness_score
    load_weight = {
        CognitiveLoad.LOW: 0.25,
        CognitiveLoad.MEDIUM: 0.45,
        CognitiveLoad.HIGH: 0.75,
    }[task.cognitive_load]
    impact = (readiness - 70) * load_weight
    return ScoreFactor(
        name="wearable_readiness",
        value=readiness,
        impact=round(impact, 2),
        explanation=(
            "Readiness influences all tasks; low readiness is weighted more heavily "
            "for higher cognitive load."
        ),
    )


def _sleep_quality_factor(day_context: DayContext, task: Task) -> ScoreFactor:
    wearable = day_context.wearable
    is_deep_or_high = task.task_type is TaskType.DEEP_WORK or task.cognitive_load is CognitiveLoad.HIGH
    sleep_deficit = max(0, 70 - wearable.sleep_score) * (0.35 if is_deep_or_high else 0.12)
    duration_deficit = max(0, 7.0 - wearable.sleep_duration_hours) * (
        3.0 if is_deep_or_high else 1.0
    )
    impact = -(sleep_deficit + duration_deficit)
    return ScoreFactor(
        name="sleep_quality",
        value={
            "sleep_score": wearable.sleep_score,
            "sleep_duration_hours": wearable.sleep_duration_hours,
        },
        impact=round(impact, 2),
        explanation=(
            "Poor sleep score or short sleep duration reduces fit, especially for "
            "deep work and high-load tasks."
        ),
    )


def _hrv_status_factor(day_context: DayContext, task: Task) -> ScoreFactor:
    status = day_context.wearable.hrv_status
    impact = 0.0
    if status is HrvStatus.BELOW_BASELINE:
        impact = -10 if task.task_type is TaskType.DEEP_WORK or task.cognitive_load is CognitiveLoad.HIGH else -3
    elif status is HrvStatus.ABOVE_BASELINE:
        impact = 4 if task.cognitive_load is not CognitiveLoad.LOW else 2
    return ScoreFactor(
        name="hrv_status",
        value=status.value,
        impact=impact,
        explanation=(
            "Below-baseline HRV reduces fit for high-load work as a decision-support signal."
        ),
    )


def _strain_level_factor(day_context: DayContext, task: Task) -> ScoreFactor:
    strain = day_context.wearable.strain_level
    impact = 0.0
    if strain is StrainLevel.HIGH:
        if task.task_type in {TaskType.RECOVERY, TaskType.ADMIN}:
            impact = 8
        elif task.task_type is TaskType.DEEP_WORK or task.cognitive_load is CognitiveLoad.HIGH:
            impact = -10
        else:
            impact = -4
    elif strain is StrainLevel.LOW and task.task_type is TaskType.DEEP_WORK:
        impact = 3
    return ScoreFactor(
        name="strain_level",
        value=strain.value,
        impact=impact,
        explanation=(
            "High strain shifts fit toward recovery/admin and away from demanding deep work."
        ),
    )


def _circadian_window_factor(task: Task, block: TimeBlock) -> ScoreFactor:
    hour = block.start.hour + block.start.minute / 60
    if hour < 10:
        window = "morning"
    elif hour < 14:
        window = "midday"
    elif hour < 17:
        window = "afternoon"
    else:
        window = "evening"

    matrix = {
        TaskType.DEEP_WORK: {
            "morning": -6,
            "midday": 8,
            "afternoon": 2,
            "evening": -8,
        },
        TaskType.MEETING_PREP: {
            "morning": 1,
            "midday": 5,
            "afternoon": 2,
            "evening": -4,
        },
        TaskType.ADMIN: {
            "morning": 1,
            "midday": 0,
            "afternoon": 6,
            "evening": 2,
        },
        TaskType.RECOVERY: {
            "morning": 2,
            "midday": 3,
            "afternoon": 5,
            "evening": 6,
        },
        TaskType.PERSONAL: {
            "morning": 0,
            "midday": 2,
            "afternoon": 3,
            "evening": 4,
        },
    }
    impact = matrix[task.task_type][window]
    return ScoreFactor(
        name="circadian_window",
        value=window,
        impact=impact,
        explanation=(
            "Task-specific timing varies by workday window rather than assuming one universal rhythm."
        ),
    )


def _task_specific_preference_factor(
    day_context: DayContext, task: Task, block: TimeBlock
) -> ScoreFactor:
    impact = 0.0
    matched = []
    for preference in day_context.preferences:
        if preference.preference_type is not PreferenceType.TASK_TIMING:
            continue
        if preference.subject != task.task_type.value:
            continue
        timing = _timing_rule_from_preference(preference.value)
        if timing:
            matches = _block_matches_timing_rule(block, timing)
            boost = 22 if timing[0] == "around" else 10
            penalty = -8 if timing[0] == "around" else -5
            impact += (boost if matches else penalty) * preference.confidence
            matched.append(preference.id)

    return ScoreFactor(
        name="task_specific_preference",
        value={"matched_preferences": matched, "block_hour": block.start.hour},
        impact=round(impact, 2),
        explanation=(
            "Structured timing preferences adjust task-specific fit when a block matches the preference."
        ),
    )


def _timing_rule_from_preference(value: str) -> tuple[str, time] | None:
    normalized = value.lower()
    match = re.search(r"\b(after|before|around)\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b", normalized)
    if not match:
        return None

    direction = match.group(1)
    hour = int(match.group(2))
    minute = int(match.group(3) or 0)
    meridiem = match.group(4)
    if meridiem == "pm" and hour != 12:
        hour += 12
    elif meridiem == "am" and hour == 12:
        hour = 0
    if not 0 <= hour <= 23 or not 0 <= minute <= 59:
        return None
    return direction, time(hour, minute)


def _block_matches_timing_rule(block: TimeBlock, timing: tuple[str, time]) -> bool:
    direction, preferred = timing
    block_minutes = block.start.hour * 60 + block.start.minute
    preferred_minutes = preferred.hour * 60 + preferred.minute
    if direction == "after":
        return block_minutes >= preferred_minutes
    if direction == "before":
        return block_minutes <= preferred_minutes
    return abs(block_minutes - preferred_minutes) <= 90


def _meeting_fatigue_factor(day_context: DayContext, task: Task, block: TimeBlock) -> ScoreFactor:
    if task.task_type in {TaskType.ADMIN, TaskType.RECOVERY} or task.cognitive_load is CognitiveLoad.LOW:
        load_multiplier = 0.35
    elif task.cognitive_load is CognitiveLoad.MEDIUM:
        load_multiplier = 0.7
    else:
        load_multiplier = 1.0

    lookback_start = block.start.timestamp() - 120 * 60
    meetings = [
        event
        for event in day_context.calendar_events
        if event.event_type is EventType.MEETING
        and lookback_start <= event.end.timestamp() <= block.start.timestamp()
    ]
    meeting_minutes = sum(
        int((event.end - event.start).total_seconds() // 60) for event in meetings
    )
    meeting_count = len(meetings)
    cluster_penalty = 0
    if meeting_count >= 2:
        cluster_penalty += 8
    if meeting_minutes >= 90:
        cluster_penalty += 8
    impact = -cluster_penalty * load_multiplier

    return ScoreFactor(
        name="meeting_fatigue",
        value={"meeting_count_last_2h": meeting_count, "meeting_minutes_last_2h": meeting_minutes},
        impact=round(impact, 2),
        explanation=(
            "Recent clustered meetings reduce fit for cognitively demanding work more than light tasks."
        ),
    )


def _duration_fit_factor(task: Task, block: TimeBlock) -> ScoreFactor:
    buffer_minutes = block.duration_minutes - task.duration_minutes
    if buffer_minutes < 0:
        impact = max(-30, buffer_minutes * 0.4)
        fit = "too_short"
    elif buffer_minutes < 15:
        impact = -8
        fit = "barely_fits"
    elif buffer_minutes <= 45:
        impact = 8
        fit = "good_buffer"
    else:
        impact = 5
        fit = "ample_buffer"

    return ScoreFactor(
        name="duration_fit",
        value={"fit": fit, "buffer_minutes": buffer_minutes},
        impact=round(impact, 2),
        explanation=(
            "Blocks that barely fit or are too short are penalized; blocks with practical buffer are rewarded."
        ),
    )


def _confidence_for(day_context: DayContext, factors: list[ScoreFactor]) -> float:
    preference_factor = next(
        factor for factor in factors if factor.name == "task_specific_preference"
    )
    has_preference_match = bool(preference_factor.value["matched_preferences"])
    confidence = 0.68 + (0.08 if has_preference_match else 0.0)
    if day_context.wearable.readiness_score < 35:
        confidence -= 0.04
    return round(_clamp(confidence, 0, 1), 2)


def _label_for(score: float) -> EnergyFitLabel:
    if score < 40:
        return EnergyFitLabel.POOR
    if score < 60:
        return EnergyFitLabel.FAIR
    if score < 80:
        return EnergyFitLabel.GOOD
    return EnergyFitLabel.EXCELLENT


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))
