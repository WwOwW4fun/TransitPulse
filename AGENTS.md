# TransitPulse — Instructions for Codex

Read [docs/PROJECT_PLAN.md](docs/PROJECT_PLAN.md) before implementing. It is the source of truth for project scope, milestones, acceptance criteria, and human intervention gates.

## Project mission
Build a publicly accessible, real-time MBTA bus ETA prediction and MLOps demonstration for **1–3 bus routes**, delivered incrementally in **4–6 weeks part-time**. Use a standalone LightGBM model and basic split conformal prediction, with a public map/ETA UI and an engineering dashboard. Aim for simplicity and correctness, not infrastructure complexity.

## Finalized contributions — DO NOT replace without approval
1. **Conformal Prediction Reliability Layer:** Produce nominal 80% prediction intervals for LightGBM ETA estimates; evaluate empirical coverage and interval width using a chronologically held-out calibration/test design.
2. **Continuous Model Validation Engine:** Persist timestamped predictions and model/calibrator versions, match them against **later** observed bus arrivals, compute rolling MAE/coverage/interval width, expose auditable records and basic alerts. This is conventional MLOps monitoring with nontrivial delayed-label engineering; **do not claim it is a novel algorithm**.

**Continuous validation stays Contribution #2.** Do not silently swap it for failure-aware model routing or adaptive serving. These are out of scope.

## Decisions already made
- Transit: MBTA, first deliver one route, optionally extend to three.
- ML: **standalone LightGBM** remaining-time-to-stop regression, not an MBTA ETA correction model.
- Reliability: **basic split conformal first**, adaptive methods optional *after* v1.
- Monitoring: MAE, empirical coverage, mean interval width, sample counts, and simple alerts.
- Model lifecycle: weekly scheduled retraining with evaluation gates, not continuous automatic retraining.
- UX: interactive live bus map, route/stop selection, ETA + uncertainty, separate engineering dashboard.
- Stack preference: Python, LightGBM, NumPy/scikit-learn, Polars/PyArrow, FastAPI/Pydantic, PostgreSQL/SQLAlchemy/Alembic, Next.js/TypeScript, MapLibre/OpenStreetMap, MLflow, Docker, GitHub Actions, pytest. Do not add Kafka/Kubernetes/Airflow/Redis by default.

## Working rules
- Verify current library compatibility when adding dependencies. Lock the versions used.
- Always choose the simplest approach. Never over-engineer or add unnecessary defensive programming.
- Be concise. Keep the README minimal. Never use emojis.
- Inspect the repository first; preserve already-implemented functionality and adopt existing conventions where sensible.
- Before each milestone, write a short execution plan and identify any blocked `HUMAN GATE` items in `PROJECT_PLAN.md`.
- Proceed autonomously on reversible local work, tests, mock fixtures, documentation, and code scaffolding.
- **Stop and request specific human approval/actions** at every mandatory `HUMAN GATE`; do not treat lack of reply as approval. Provide the exact requested action, why it is necessary, and the minimum information needed.
- Never obtain, print, commit, or request secrets in chat or code. Human provisions API keys and deployment secrets via `.env` or platform secret stores. Maintain `.env.example` with placeholders only.
- Do not deploy publicly, purchase resources, change billing, provision paid services, modify remote infrastructure, or publish user data without explicit approval.
- Do not manufacture benchmark results, API observations, ground-truth records, calibration guarantees, coverage figures, or public demo URLs. Label synthetic examples.
- **No target leakage:** any training feature must be available *as of the prediction timestamp*. Keep source timestamps and ingestion/receipt timestamps distinct.
- Keep train/tune/calibration/final-test time periods separate. Never fit or re-fit calibrators on final test data.
- Keep repeated predictions for the same trip-stop distinct; do not assume those samples are statistically independent.
- When ground-truth matching is missing/ambiguous, mark unresolved instead of fabricating an arrival.
- Model retraining and validation must not block live serving. On evaluation-gate failure, retain current deployed model.
- Run appropriate tests and report what ran, what failed, open risks, and next human gate at each milestone.
- Mark completed steps and milestones in `PROJECT_PLAN.md` and link supporting evidence.
- Limit unnecessary docs

## Immediate next step

Use the Milestone 0B checklist in [docs/PROJECT_PLAN.md](docs/PROJECT_PLAN.md). H0 approved Route 1 and H1 approved the limited local pilot. Bring sustained pilot results to H1 before expanding collection or developing the model. Local synthetic tests can verify the conformal math independently.

## Expected reporting format after each milestone
- Implemented: short description and relevant paths
- Evidence: tests, dataset checks, benchmark numbers (real vs synthetic clearly identified)
- Open risks / deviations
- **HUMAN GATE:** exact decision or action needed next. Refer to the approved secret store for any credential provisioning.
- Proposed next milestone
