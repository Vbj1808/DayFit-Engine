from __future__ import annotations

import argparse
import json
import textwrap
from pathlib import Path

from app.models import DayContext
from app.planner import plan_day
from app.scoring import generate_available_blocks, score_day


ACTION_SYMBOLS = {
    "RECOVER": "++",
    "SPLIT": "><",
    "DO_NOW": ">>",
    "MOVE": "->",
    "DEFER": "--",
}
WRAP_WIDTH = 88


def main() -> None:
    parser = argparse.ArgumentParser(prog="dayfit")
    subparsers = parser.add_subparsers(dest="command", required=True)

    plan_parser = subparsers.add_parser("plan")
    plan_parser.add_argument("--input", required=True, help="Path to a DayContext JSON file.")
    plan_parser.add_argument("--json", action="store_true", help="Print DayPlan as JSON.")

    args = parser.parse_args()
    if args.command == "plan":
        context = DayContext.model_validate(json.loads(Path(args.input).read_text()))
        plan = plan_day(context)
        if args.json:
            print(plan.model_dump_json(indent=2))
        else:
            print(_format_plan(plan, context))


def _format_plan(plan, context: DayContext) -> str:
    available_blocks = generate_available_blocks(context)
    task_block_scores = score_day(context)
    tasks_by_id = {task.id: task for task in context.tasks}

    lines = [
        "DayFit Engine",
        f"Auditable energy-aware plan for {plan.date}",
        "=" * 44,
        "",
        "Day signals",
    ]
    lines.extend(
        _summary_rows(
            [
                ("Readiness score", str(context.wearable.readiness_score)),
                ("Sleep score", str(context.wearable.sleep_score)),
                ("Sleep duration", f"{context.wearable.sleep_duration_hours:.1f}h"),
                ("HRV status", context.wearable.hrv_status.value.replace("_", " ")),
                ("Available blocks", str(len(available_blocks))),
                ("Task/block scores", str(len(task_block_scores))),
                ("Recommendations", str(len(plan.recommendations))),
            ]
        )
    )

    if plan.warnings:
        lines.append("")
        lines.append("Warnings:")
        for warning in plan.warnings:
            lines.append(f"  ! {warning}")

    lines.append("")
    lines.append("Recommendations:")
    for index, recommendation in enumerate(plan.recommendations, start=1):
        action = recommendation.action.value
        symbol = ACTION_SYMBOLS.get(action, "  ")
        title = "Recovery buffer"
        if recommendation.task_id:
            task = tasks_by_id.get(recommendation.task_id)
            title = task.title if task else recommendation.task_id

        lines.append("")
        lines.append(f"{index}. {symbol} [{action}] {title}")
        if recommendation.target_start and recommendation.target_end:
            lines.append(
                "   Window: "
                f"{_format_time(recommendation.target_start)}-"
                f"{_format_time(recommendation.target_end)}"
            )
        _append_wrapped(lines, "   Reason: ", _readable_reason(recommendation))
        factor_names = ", ".join(
            factor.name for factor in recommendation.trace.factors[:5]
        )
        lines.append(f"   Trace: {factor_names}")
        lines.append(f"   Confidence: {recommendation.trace.confidence:.0%}")

    return "\n".join(lines)


def _summary_rows(rows: list[tuple[str, str]]) -> list[str]:
    label_width = max(len(label) for label, _ in rows)
    return [f"  {label:<{label_width}}  {value}" for label, value in rows]


def _append_wrapped(lines: list[str], label: str, text: str) -> None:
    wrapped = textwrap.wrap(
        text,
        width=WRAP_WIDTH,
        initial_indent=label,
        subsequent_indent=" " * len(label),
        break_long_words=False,
        break_on_hyphens=False,
    )
    lines.extend(wrapped or [label.rstrip()])


def _readable_reason(recommendation) -> str:
    action = recommendation.action.value
    if action == "MOVE" and recommendation.target_start and recommendation.target_end:
        window = f"{_format_time(recommendation.target_start)}-{_format_time(recommendation.target_end)}"
        return (
            f"Move to {window} because this block is materially better than the "
            "earliest available option."
        )
    if action == "DO_NOW":
        return "Use this block because it is the earliest suitable option for this priority task."
    if action == "DEFER":
        return (
            "Defer for today because capacity signals make this a weaker use of "
            "usable time."
        )
    if action == "SPLIT":
        return "Split the work because no available block can comfortably hold the full session."
    return recommendation.reason


def _format_time(value) -> str:
    return value.strftime("%H:%M")


if __name__ == "__main__":
    main()
