from __future__ import annotations

import re
from datetime import time

from app.models import (
    DayContext,
    OverrideFeedback,
    PreferenceMemory,
    PreferenceSource,
    PreferenceType,
    Task,
)


def learn_from_override(
    day_context: DayContext, feedback: OverrideFeedback
) -> DayContext:
    task = _task_for_feedback(day_context, feedback)
    learned = _preference_from_feedback(task, feedback)
    if not learned:
        return day_context

    preferences = _upsert_preference(day_context.preferences, learned)
    return day_context.model_copy(update={"preferences": preferences})


def _task_for_feedback(day_context: DayContext, feedback: OverrideFeedback) -> Task:
    for task in day_context.tasks:
        if task.id == feedback.task_id:
            return task
    raise ValueError(f"unknown task_id for override feedback: {feedback.task_id}")


def _preference_from_feedback(
    task: Task, feedback: OverrideFeedback
) -> PreferenceMemory | None:
    subject = task.task_type.value
    value = None
    confidence = 0.65

    if feedback.edited_start:
        value = f"{subject} around {_format_time(feedback.edited_start.time())}"
        confidence = 0.7
    elif feedback.reason and not feedback.accepted:
        timing = _extract_timing_preference(feedback.reason)
        if timing:
            direction, preferred_time = timing
            value = f"{subject} {direction} {_format_time(preferred_time)}"

    if not value:
        return None

    return PreferenceMemory(
        id=_preference_id(subject, value),
        preference_type=PreferenceType.TASK_TIMING,
        subject=subject,
        value=value,
        source=PreferenceSource.OVERRIDE,
        confidence=confidence,
        last_updated=feedback.created_at,
    )


def _extract_timing_preference(reason: str) -> tuple[str, time] | None:
    normalized = reason.lower()
    match = re.search(r"\b(after|before)\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b", normalized)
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


def _upsert_preference(
    preferences: list[PreferenceMemory], learned: PreferenceMemory
) -> list[PreferenceMemory]:
    updated = []
    matched = False
    for preference in preferences:
        if _same_preference(preference, learned):
            matched = True
            updated.append(
                preference.model_copy(
                    update={
                        "confidence": _clamp(preference.confidence + 0.08, 0.0, 1.0),
                        "last_updated": learned.last_updated,
                        "source": learned.source,
                    }
                )
            )
        else:
            updated.append(preference)

    if not matched:
        updated.append(learned)
    return updated


def _same_preference(existing: PreferenceMemory, learned: PreferenceMemory) -> bool:
    return (
        existing.preference_type is learned.preference_type
        and existing.subject == learned.subject
        and existing.value.lower() == learned.value.lower()
    )


def _preference_id(subject: str, value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", f"{subject}-{value.lower()}").strip("-")
    return f"pref-override-{slug}"


def _format_time(value: time) -> str:
    return f"{value.hour:02d}:{value.minute:02d}"


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))
