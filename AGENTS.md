# AGENTS.md

This repo is DayFit Engine: a research-backed decision layer for energy-aware scheduling.

The product spike is for the CelestiOS AI Engineering Intern application. It demonstrates how calendar events, wearable-style readiness signals, user preferences, and task cognitive load can be combined into auditable scheduling recommendations.

## Prime Directive

Build a small working decision engine, not a full calendar app.

The demo must prove one thing clearly: most calendars optimize for free time; DayFit optimizes for usable time.

## Product Thesis

DayFit scores each calendar block by how fit it is for a specific task type: deep work, meetings, admin, or recovery. It models usable time as task-specific, not universal.

The system should:
- ingest mocked calendar events and wearable readiness data
- compute an EnergyFit score for available blocks
- recommend DO_NOW, MOVE, SPLIT, DEFER, or RECOVER
- explain each recommendation with a decision trace
- learn from user overrides as structured preference memory
- learn task-specific chronotypes from calendar behavior and user overrides

The LLM must not be the scheduler. Deterministic scoring and constraints make the decision. The LLM, if added, only explains or rewrites recommendations.

## Research Anchors

Use these as product framing:

- Task-specific chronotype from real-world calendar data: newer chronotype research suggests users may not have one universal rhythm. Their best timing can differ by behavior type such as work, sleep, exercise, meals, social activity, and recovery. DayFit should model task-specific rhythms, not label a user as simply "morning" or "evening."
- Wearable and mobile cognitive-performance sensing: recent work links wearable sleep signals, mobile typing metrics, and attention tests to real-world cognitive performance. DayFit should treat readiness as a decision-support signal, not a perfect productivity predictor.
- Contextual bandit-style adaptation: adaptive health systems increasingly combine contextual signals with feedback loops. DayFit should learn from accepted, rejected, and edited recommendations over time.
- Graph-structured preference memory: personal assistants need structured long-term memory, not raw conversation dumps. DayFit should store preferences as inspectable facts with source, confidence, and timestamps.
- Historical lineage: PTIME/CALO showed that calendar assistants need preference learning, constraint reasoning, and user interaction. DayFit applies that idea to energy-aware planning.

## System Map

- `app/` contains Python application code.
- `app/models.py` contains Pydantic/domain models.
- `app/scoring.py` contains EnergyFit scoring logic.
- `app/planner.py` contains recommendation generation.
- `app/memory.py` contains user preference memory.
- `app/api.py` contains FastAPI endpoints.
- `samples/` contains mocked calendar, wearable, task, and preference data.
- `tests/` contains unit and integration tests.
- `docs/` contains research notes, architecture, and demo script.
- `outputs/` contains generated plans and evaluation artifacts.

## Working Rules

1. Read `feature_list.json` and `codex-progress.md` before coding.
2. Work on one feature at a time.
3. Only mark a feature as `passing` after running its verification.
4. Record evidence in `feature_list.json` and `codex-progress.md`.
5. Keep the repo runnable from a fresh clone.
6. Do not add real Google, Oura, WHOOP, or Apple Health credentials.
7. Use mocked data first; live integrations are out of scope for the first spike.
8. Keep the decision trace inspectable and deterministic.
9. Do not overbuild UI before the engine works.
10. End each session with a clean handoff.

## Preferred Commands

```bash
./init.sh
python -m pytest
python -m app.cli plan --input samples/day_low_readiness.json
python -m uvicorn app.api:app --reload
```
