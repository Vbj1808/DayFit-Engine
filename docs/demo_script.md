# Demo Script

This demo shows one thing: most calendars optimize for free time; DayFit optimizes for usable time.

## 1. Run Verification

```bash
./init.sh
PATH=.venv/bin:$PATH python -m pytest
```

Expected result: all tests pass.

## 2. Run The CLI Demo

```bash
PATH=.venv/bin:$PATH python -m app.cli plan --input samples/day_low_readiness.json
PATH=.venv/bin:$PATH python -m app.cli plan --input samples/day_low_readiness.json --json
```

The CLI loads the sample `DayContext`, generates available blocks, scores every task/block pair, and prints a readable `DayPlan`.

Use the readable command for the live walkthrough. Use `--json` when you want to show full decision traces with factor values, confidence, warnings, and top scores.

## 3. Explain The Sample

The sample represents a founder-style day:

- Low/moderate readiness: `readiness_score = 42`
- Poor sleep: `sleep_score = 49`, `sleep_duration_hours = 5.8`
- Below-baseline HRV
- Several meetings across the day
- A high-priority, high-cognitive-load deep work task
- A medium-load meeting-prep task
- A low-priority admin task
- An explicit preference: deep work works best after 10am

This is exactly where free/busy scheduling is not enough. A calendar might see open time at 8am. DayFit asks whether that time is usable for the task.

## 4. Walk Through The Recommendations

The sample currently produces four recommendations:

1. `RECOVER`
   Add a recovery buffer because readiness, sleep, HRV, or meeting load indicate lower usable capacity. The trace shows wearable readiness, sleep quality, HRV status, and meeting cluster factors.

2. `SPLIT` for `task-architecture-brief`
   The deep-work task is high priority and needs 120 minutes, but the best available window cannot comfortably hold the full session. DayFit recommends splitting rather than pretending the block is perfect.

3. `DO_NOW` for `task-demo-notes`
   The meeting-prep task is priority 4 and has an earliest suitable block. The trace shows how timing, readiness, sleep, HRV, meeting fatigue, and duration fit contributed.

4. `DEFER` for `task-expense-cleanup`
   The admin task is low priority. On a low-readiness day, DayFit preserves usable time for higher-value work and recovery.

Key talking point: the recommendations are not magic. Each one carries named factors, values, explanations, and confidence.

In readable CLI output, the trace is summarized as factor names. In `--json` output and API responses, the full trace includes factor values and explanations.

## 5. Show Override Learning

The API endpoint `POST /override` demonstrates structured preference learning.

If running the server locally:

```bash
PATH=.venv/bin:$PATH python -m uvicorn app.api:app --reload
```

Example request shape:

```json
{
  "day_context": {
    "...": "same shape as samples/day_low_readiness.json"
  },
  "feedback": {
    "task_id": "task-architecture-brief",
    "original_action": "SPLIT",
    "accepted": false,
    "reason": "I do deep work after 10am",
    "created_at": "2026-06-22T17:30:00-04:00"
  }
}
```

Expected behavior:

- DayFit converts the feedback into a structured `PreferenceMemory` fact.
- The learned preference has `subject = "deep_work"`, `value = "deep_work after 10:00"`, `source = "override"`, confidence, and `last_updated`.
- The API returns the updated context, the new or updated preference, and a new deterministic plan.

This shows memory as inspectable state, not hidden chat history.

## 6. Founder-Facing Takeaway

DayFit is a small, auditable decision engine for energy-aware scheduling.

It proves the product thesis with a working loop:

1. Ingest mocked calendar, wearable-style readiness, tasks, and preferences.
2. Score usable time by task type.
3. Generate auditable recommendations.
4. Learn from user overrides as structured memory.
5. Expose the behavior through CLI and stateless API.

The LLM is intentionally not the scheduler. A future LLM layer could rewrite the explanation, but the decision remains deterministic and inspectable.
