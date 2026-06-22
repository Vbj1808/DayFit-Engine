import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.api import app


ROOT = Path(__file__).resolve().parents[1]
SAMPLE_PATH = ROOT / "samples" / "day_low_readiness.json"


client = TestClient(app)


def sample_payload():
    return json.loads(SAMPLE_PATH.read_text())


def override_payload():
    return {
        "day_context": sample_payload(),
        "feedback": {
            "task_id": "task-architecture-brief",
            "original_action": "SPLIT",
            "accepted": False,
            "reason": "I do deep work after 10am",
            "created_at": "2026-06-22T17:30:00-04:00",
        },
    }


def test_health_returns_status_ok():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "dayfit-engine"}


def test_plan_with_sample_day_returns_recommendations():
    response = client.post("/plan", json=sample_payload())

    assert response.status_code == 200
    body = response.json()
    assert body["recommendations"]
    assert body["summary"]


def test_plan_recommendations_include_decision_traces():
    response = client.post("/plan", json=sample_payload())

    recommendations = response.json()["recommendations"]
    assert all(recommendation["trace"]["factors"] for recommendation in recommendations)
    assert all(
        recommendation["trace"]["confidence"] >= 0
        and recommendation["trace"]["confidence"] <= 1
        for recommendation in recommendations
    )


def test_score_returns_scores_without_recommendations():
    response = client.post("/score", json=sample_payload())

    assert response.status_code == 200
    body = response.json()
    assert body["date"] == "2026-06-22"
    assert body["scores"]
    assert "recommendations" not in body


def test_override_returns_updated_preferences_and_new_plan():
    response = client.post("/override", json=override_payload())

    assert response.status_code == 200
    body = response.json()
    assert body["updated_context"]["preferences"]
    assert body["new_or_updated_preferences"]
    assert body["plan"]["recommendations"]


def test_override_deep_work_after_10_feedback_changes_preference_memory():
    response = client.post("/override", json=override_payload())

    preferences = response.json()["new_or_updated_preferences"]
    learned = preferences[0]
    assert learned["preference_type"] == "task_timing"
    assert learned["subject"] == "deep_work"
    assert learned["value"] == "deep_work after 10:00"
    assert learned["source"] == "override"


def test_invalid_request_body_returns_422():
    response = client.post("/plan", json={"date": "2026-06-22"})

    assert response.status_code == 422


def test_plan_is_deterministic_for_same_input():
    payload = sample_payload()

    first = client.post("/plan", json=payload)
    second = client.post("/plan", json=payload)

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json() == second.json()
