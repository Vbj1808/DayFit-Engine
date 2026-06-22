import json
import subprocess
import sys
from pathlib import Path

from app.models import DayContext, RecommendationAction
from app.planner import plan_day


ROOT = Path(__file__).resolve().parents[1]
SAMPLE_PATH = ROOT / "samples" / "day_low_readiness.json"


def load_sample_context() -> DayContext:
    return DayContext.model_validate(json.loads(SAMPLE_PATH.read_text()))


def test_sample_day_generates_day_plan_with_recommendations():
    plan = plan_day(load_sample_context())

    assert plan.date.isoformat() == "2026-06-22"
    assert plan.recommendations
    assert plan.summary


def test_every_recommendation_has_decision_trace_with_factors():
    plan = plan_day(load_sample_context())

    for recommendation in plan.recommendations:
        assert recommendation.trace
        assert recommendation.trace.factors
        assert 0 <= recommendation.trace.confidence <= 1
        assert all(factor.name and factor.explanation for factor in recommendation.trace.factors)


def test_high_priority_deep_work_is_not_deferred():
    plan = plan_day(load_sample_context())
    deep_work = next(
        recommendation
        for recommendation in plan.recommendations
        if recommendation.task_id == "task-architecture-brief"
    )

    assert deep_work.action in {
        RecommendationAction.DO_NOW,
        RecommendationAction.MOVE,
        RecommendationAction.SPLIT,
    }


def test_low_priority_admin_can_be_deferred_on_low_readiness_day():
    plan = plan_day(load_sample_context())
    admin = next(
        recommendation
        for recommendation in plan.recommendations
        if recommendation.task_id == "task-expense-cleanup"
    )

    assert admin.action is RecommendationAction.DEFER


def test_recover_appears_for_poor_readiness_sleep_hrv_or_meeting_clusters():
    plan = plan_day(load_sample_context())

    assert any(
        recommendation.action is RecommendationAction.RECOVER
        for recommendation in plan.recommendations
    )


def test_scheduled_recommendations_include_target_start_and_end():
    plan = plan_day(load_sample_context())

    for recommendation in plan.recommendations:
        if recommendation.action in {
            RecommendationAction.DO_NOW,
            RecommendationAction.MOVE,
            RecommendationAction.SPLIT,
            RecommendationAction.RECOVER,
        }:
            assert recommendation.target_start is not None
            assert recommendation.target_end is not None


def test_cli_command_works_on_sample_day():
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.cli",
            "plan",
            "--input",
            str(SAMPLE_PATH),
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )

    assert "DayFit Engine" in result.stdout
    assert "Auditable energy-aware plan" in result.stdout
    assert "[RECOVER]" in result.stdout
    assert "Day signals" in result.stdout
    assert "Recommendations:" in result.stdout
    assert "EnergyFit score (" not in result.stdout
    assert "lowerusable" not in result.stdout
    assert "materiallybetter" not in result.stdout
    assert "ofusable" not in result.stdout


def test_cli_json_output_remains_valid_structured_json():
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.cli",
            "plan",
            "--input",
            str(SAMPLE_PATH),
            "--json",
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )

    payload = json.loads(result.stdout)
    assert payload["date"] == "2026-06-22"
    assert payload["recommendations"]
    assert payload["recommendations"][0]["trace"]["factors"]
    assert payload["top_scores"][0]["score"] is not None


def test_planner_output_is_deterministic_for_same_input():
    context = load_sample_context()

    first = plan_day(context)
    second = plan_day(context)

    assert first.model_dump(mode="json") == second.model_dump(mode="json")
