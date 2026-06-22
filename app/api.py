from __future__ import annotations

from fastapi import FastAPI, HTTPException

from app.memory import learn_from_override
from app.models import (
    DayContext,
    DayPlan,
    OverrideRequest,
    OverrideResponse,
    ScoreResponse,
)
from app.planner import plan_day
from app.scoring import score_day


app = FastAPI(title="DayFit Engine")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "dayfit-engine"}


@app.post("/plan", response_model=DayPlan)
def plan(day_context: DayContext) -> DayPlan:
    return plan_day(day_context)


@app.post("/score", response_model=ScoreResponse)
def score(day_context: DayContext) -> ScoreResponse:
    return ScoreResponse(date=day_context.date, scores=score_day(day_context))


@app.post("/override", response_model=OverrideResponse)
def override(request: OverrideRequest) -> OverrideResponse:
    before = {
        (preference.preference_type, preference.subject, preference.value): preference
        for preference in request.day_context.preferences
    }
    try:
        updated_context = learn_from_override(request.day_context, request.feedback)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    changed_preferences = []
    for preference in updated_context.preferences:
        key = (preference.preference_type, preference.subject, preference.value)
        if key not in before or before[key] != preference:
            changed_preferences.append(preference)

    return OverrideResponse(
        updated_context=updated_context,
        new_or_updated_preferences=changed_preferences,
        plan=plan_day(updated_context),
    )
