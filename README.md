# DayFit Engine

DayFit Engine is an auditable decision layer for energy-aware scheduling.

Most calendars optimize for free time. DayFit optimizes for usable time: the blocks where a specific task is most likely to fit the user's current energy, calendar load, cognitive load, and stated preferences.

## What It Does

DayFit combines:

- Calendar events
- Wearable-style readiness signals
- Task cognitive load and priority
- Structured preference memory

It produces deterministic recommendations:

- `DO_NOW`: use the current or earliest suitable block
- `MOVE`: schedule the task in a materially better block
- `SPLIT`: break up work when no available block can hold it well
- `DEFER`: push low-priority work when today is a poor fit
- `RECOVER`: add a recovery buffer when readiness, sleep, HRV, strain, or meeting clusters suggest lower usable capacity

Every recommendation includes a decision trace with named factors, values, explanations, and confidence. The trace is the product: users can inspect why the engine made a recommendation.

## Demo Output

![DayFit CLI demo](docs/assets/dayfit_cli_demo.png)

## Architecture

`app/models.py` defines the typed Pydantic models for calendar events, tasks, wearable snapshots, preference memory, EnergyFit scores, decision traces, recommendations, day plans, override feedback, and API envelopes.

`app/scoring.py` is the deterministic scoring engine. It generates available blocks in a default workday window, scores task/block pairs from 0-100, labels them `poor`, `fair`, `good`, or `excellent`, and explains each factor.

`app/planner.py` converts EnergyFit scores into auditable `DO_NOW`, `MOVE`, `SPLIT`, `DEFER`, and `RECOVER` recommendations.

`app/memory.py` learns structured preference facts from user overrides. It stores inspectable facts such as `deep_work after 10:00` with source, confidence, and timestamp.

`app/api.py` exposes a stateless FastAPI surface for planning, scoring, and override learning.

`app/cli.py` provides a local demo path for the sample day.

An LLM could be added later to rewrite or explain recommendations in a more natural voice. It must not be the scheduler. The decision is made by deterministic scoring and planner constraints.

## Quickstart

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
./init.sh
python -m app.cli plan --input samples/day_low_readiness.json
python -m pytest
```

If your shell does not resolve `python` correctly, use the local virtualenv path:

```bash
PATH=.venv/bin:$PATH python -m pytest
PATH=.venv/bin:$PATH python -m app.cli plan --input samples/day_low_readiness.json
PATH=.venv/bin:$PATH python -m app.cli plan --input samples/day_low_readiness.json --json
```

The readable CLI output shows recommendations and trace factor names. Use `--json` to inspect full decision traces with factor values and explanations.

## CLI Demo Output

For a README or demo screenshot, run:

```bash
PATH=.venv/bin:$PATH python -m app.cli plan --input samples/day_low_readiness.json
```

The readable output includes a compact signal summary and scannable recommendation cards. Add `--json` to expose the full structured trace values, explanations, confidence, warnings, and top EnergyFit scores.

## API Usage

Start the app locally:

```bash
python -m uvicorn app.api:app --reload
```

Endpoints:

- `GET /health`: returns service health.
- `POST /score`: accepts a `DayContext` and returns EnergyFit scores for task/block pairs without selecting recommendations.
- `POST /plan`: accepts a `DayContext` and returns a deterministic `DayPlan`.
- `POST /override`: accepts `{ "day_context": ..., "feedback": ... }`, learns structured preference memory, and returns the updated context, changed preferences, and a new plan.

Example health response:

```json
{
  "status": "ok",
  "service": "dayfit-engine"
}
```

The API responses include full structured traces. This is the best surface for inspecting exact factor values, confidence, warnings, top scores, and learned preferences.

## Why This Fits CelestiOS

CelestiOS is about building AI systems that make personal context useful without turning the model into an opaque decision maker. DayFit follows that shape:

- It turns personal signals into inspectable state.
- It separates deterministic decisions from optional language generation.
- It learns from feedback as structured memory, not raw chat logs.
- It treats calendar behavior as task-specific context instead of a generic availability grid.
- It is small enough to audit but complete enough to demo end to end.

The spike demonstrates a practical AI engineering principle: the LLM can improve communication, but the product needs a reliable decision layer underneath it.

## Repository Summary

- Core engine: `app/models.py`, `app/scoring.py`, `app/planner.py`, `app/memory.py`
- Interfaces: `app/cli.py`, `app/api.py`
- Sample input: `samples/day_low_readiness.json`
- Tests: `tests/`
- Docs: `README.md`, `docs/research_notes.md`, `docs/demo_script.md`

## Current Limitations

- Data is mocked in `samples/day_low_readiness.json`.
- There is no real Google Calendar, Oura, WHOOP, Apple Health, or wearable integration.
- There is no database persistence; learned preferences are returned in request/response state.
- There are no medical or productivity claims. Readiness and sleep inputs are decision-support signals only.
- LLM explanation is not implemented yet and is intentionally outside the scheduler.
- Planner rules are deterministic heuristics for a product spike and do not yet resolve every scheduling conflict.
