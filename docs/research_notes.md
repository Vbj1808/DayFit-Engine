# Research Notes

DayFit Engine is research-backed in the product sense: it translates credible research directions into explicit engineering assumptions. It is not a scientifically validated productivity predictor, and it does not make medical claims.

## 1. Task-Specific Chronotype

Classic scheduling tools tend to treat a person as available or unavailable. Some chronotype framing also collapses people into broad labels like morning person or evening person.

DayFit uses a more practical assumption: timing preference can be task-specific. A person might prefer deep work after 10am, admin late afternoon, recovery after meeting clusters, and personal tasks in the evening.

Engineering translation:

- `Task.task_type` separates deep work, meeting prep, admin, recovery, and personal work.
- `PreferenceMemory.subject` stores facts by task type, such as `deep_work`.
- Scoring applies timing preferences to matching task types only.
- Decision traces expose the timing factor instead of hiding it behind a model output.

## 2. Wearable And Mobile Cognitive-Performance Sensing

Wearable and mobile signals can correlate with cognitive performance, sleep inertia, and recovery state, but they are noisy and context-dependent. DayFit treats them as directional signals, not ground truth.

Engineering translation:

- `WearableSnapshot` includes readiness, sleep score, sleep duration, HRV status, resting heart-rate status, and strain.
- `EnergyFitScore` includes separate factors for readiness, sleep quality, HRV, and strain.
- Low readiness penalizes high-cognitive-load tasks more than low-load admin tasks.
- The planner can recommend recovery buffers, but it does not claim diagnosis or guaranteed performance.

## 3. Contextual Bandit-Style Adaptation

Adaptive systems improve by observing context, action, and feedback. DayFit does not implement a full bandit algorithm yet, but it uses the same product loop: recommend, observe override, update future behavior.

Engineering translation:

- `OverrideFeedback` captures accepted/rejected recommendations, edits, reasons, and timestamps.
- `learn_from_override` converts feedback into structured preference facts.
- Repeated similar overrides increase confidence instead of duplicating memory.
- Updated preferences flow back into scoring and planning.

## 4. Graph-Structured Preference Memory

Personal assistants need durable, inspectable memory. Raw conversation history is hard to audit and easy to misuse. DayFit stores preferences as typed facts.

Engineering translation:

- `PreferenceMemory` stores `preference_type`, `subject`, `value`, `source`, `confidence`, and `last_updated`.
- Override-derived memory uses `source = "override"`.
- Preferences are visible in API responses and can be tested directly.
- Confidence is bounded between 0 and 1.

This is not a full graph database, but the shape is graph-ready: subject, relation-like type, value, provenance, confidence, and timestamp.

## 5. PTIME/CALO Lineage

PTIME and CALO are useful historical references because they framed calendar assistants as more than free/busy lookup. They needed constraints, preferences, feedback, and interaction.

DayFit applies that lineage to energy-aware planning:

- Constraints come from calendar events and workday windows.
- Preferences come from explicit memory and overrides.
- Feedback updates future recommendations.
- The system explains decisions through traces.

## Honest Boundary

DayFit is decision support. It demonstrates how to combine calendar state, mocked wearable-style signals, task load, and structured memory into auditable scheduling recommendations.

It does not prove that a user will perform better at a chosen time. It does not diagnose fatigue or health state. It does not use live wearable data. The value of the spike is the architecture: deterministic decisions first, optional language explanation later.
