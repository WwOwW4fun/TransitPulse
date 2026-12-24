# TransitPulse — Codex Implementation Plan and Human Checkpoints

**Status (December 22, 2026)** — H0 approved Route 1. H1 approved the timetable trigger and timetable-only offline modeling. The [morning pilot and its LAMP cross-check](data_feasibility.md#monday-morning-pilot) are complete, and H1 approved the local Route 1 timetable-only replay MVP and deferred live-training readiness. At H2, the project owner accepted the [offline baseline](route1_model_card.md#h2-decision) and held live serving.

**Target:** 4–6 weeks part-time, initially one MBTA bus route, optionally expand to 2–3 if data permits.

**Primary goal:** Public real-time MBTA ETA app with statistically motivated uncertainty and continuously measured real-world reliability.

**Success depends first on historical/live data feasibility.** Do not promise a live ML ETA if the available data cannot support valid as-of features.

## 1. Fixed product scope

### Must-have MVP
- Pull permitted MBTA route, stop, vehicle, schedule, and relevant prediction/arrival information from official sources.
- Train a **standalone** LightGBM model predicting remaining seconds to a downstream stop using only as-of inputs.
- Serve point ETA and an **80% nominal split-conformal interval**, with a model/calibrator version.
- Provide a public web app with a map, route/stop selector, vehicle positions where available, ETA, interval, and freshness information.
- Persist every evaluated prediction (or a documented and statistically sound, explicitly approved sampling policy), including prediction time, target arrival, trip/route/direction/stop/service date, feature provenance, model/calibrator versions, and interval bounds.
- Match predictions to delayed actual stop arrival observations using stable IDs and event-time logic. Distinguish valid, pending, ambiguous, missing, and excluded observations.
- Dashboard: rolling MAE, empirical interval coverage, mean interval width, matched count, unresolved rate, basic alerts. Include analysis by ETA horizon if sample sizes permit.
- Weekly training: ingest eligible newly labeled examples; train challenger; fit calibrator on a separate window; evaluate on later data; **promote only when evaluation gates pass**; retain production version otherwise.
- Automated tests, reproducible runbook, `.env.example`, Docker local development, minimal CI, and a public demo after authorization.

### Two engineering contributions (keep both)
**C1. Conformal Prediction Reliability Layer**
- Offline: fit conformal residual quantile on chronologically separated calibration examples (with correct finite-sample quantile convention).
- Online: transform model ETA into nonnegative lower/upper remaining-time bounds and absolute arrival interval.
- Validate: point MAE, empirical coverage against nominal 80%, mean width, and coverage by prediction-horizon bins; track calibrator version separately.
- Claim correctly: standard split conformal's finite-sample marginal guarantee requires exchangeability; transit time series may violate it. Do not imply a per-bus 80% probability guarantee.

**C2. Continuous Prediction Validation Engine**
- Record prediction-time evidence before ground truth becomes known.
- Join later observations by service date, trip, direction, stop sequence/target stop, and (if needed) vehicle with careful timestamp semantics.
- Run idempotent evaluation workers; avoid duplicate evaluation; allow late-arriving corrections with audit trail.
- Track matched/unmatched/ambiguous/excluded outcomes, measured evaluation lag, MAE, coverage, width, model versions; show evidence for individual records.
- Alert only with enough observations and a documented rule; avoid spuriously treating correlated repeated predictions as independent.
- Position it honestly as well-engineered production delayed-label validation, not a newly invented monitoring technique.

### Explicitly out of scope for v1
Adaptive conformal, automated recalibration, failure-aware model routing, Kafka, Kubernetes, Airflow, distributed microservices, complex drift algorithms, native phone app, multi-agency feeds, weather/traffic integrations, transformer/LSTM training, continuous model-triggered redeployment.

## 2. Architecture and stack

```text
MBTA live API / schedules / accessible historical bus events
               |
      collector + validators
               |
      PostgreSQL + Parquet
        |               |
  serving features    offline pipeline (weekly via GitHub Actions)
        |               |-> LightGBM challenger
  LightGBM model        |-> split-conformal calibrator
        |               |-> chronological evaluation / gates
  conformal layer       |-> MLflow + approved artifacts
        |
  FastAPI -> Next.js rider map (MapLibre/OSM)
        |
  immutable prediction record
        |
  delayed actual-arrival observation -> outcome matching worker
        |
  evaluation records + rolling aggregates -> engineering dashboard/alerts
```

Preferred MVP process layout: 1 API process, 1 continuously running collector, 1 periodically running validation worker, PostgreSQL, frontend; weekly training runs separately. Share Python modules where appropriate; **do not build a microservice mesh**.

**Tools:** Python 3.12+; LightGBM, scikit-learn, NumPy, Polars/PyArrow, MLflow; FastAPI, Pydantic, SQLAlchemy, Alembic; PostgreSQL; Next.js, TypeScript, MapLibre GL JS, OpenStreetMap, a simple chart library; Docker Compose; pytest; GitHub Actions. All version selections should be verified against current compatibility and captured in lockfiles. A custom, unit-tested split-conformal implementation is enough; MAPIE optional as a cross-check.

## 3. Mandatory human gates (Codex MUST stop here)

| Gate | When | Human intervention / decision | Codex prepares before asking |
|---|---|---|---|
| **H0 — Data access & route** | Immediately after initial source audit | Select/approve first MBTA route(s), approve API account/key registration if needed, confirm permissible data source/access terms and any manual download required | Source links, endpoint test plan, candidate route coverage and exact blockers |
| **H1 — Data feasibility** | Pilot authorization recorded. Review sustained pilot evidence before model development or broader collection. | Approve the live trigger, horizon, feature set, arrival definition and maturity rule, and whether data support model development. | Pilot sample and denominators, as-of checks, V3–LAMP comparison, live-trigger baseline and proposed chronological windows |
| **H2 — Model/reliability acceptance** | After offline LightGBM + conformal prototype | Review quality vs schedule baseline, interval coverage/width, and go/no-go for live serving; approve revised feature/horizon limits if necessary | Chronological evaluation with sample counts, leakage checks, charts, test commands |
| **H3 — Ground truth / monitoring acceptance** | After validation worker is built | Review ambiguous/missing-label rules and alert behavior; approve whether resulting metrics are credible enough for public display | Audit samples, matching statistics, tests for duplicate/late/out-of-order arrivals, limitations |
| **H4 — Cloud/credentials/publication** | Before provisioning or deploying ANY public resource | Choose host/domain/cost cap, approve any cost/billing and public exposure, insert secrets yourself in host settings; approve data retention/privacy decisions | Deployment options/cost estimate, secret inventory, `.env.example`, security checklist |
| **H5 — Retraining/deployment policy** | Before enabling scheduled promotion to production | Approve promotion thresholds and whether deploy is automatic after gates or requires manual approval; provision CI secrets and scheduled workflow permissions | Challenger-vs-production scorecard, rollback method, tested deployment workflow |
| **H6 — Final release signoff** | Before publishing final portfolio-facing claims or marking complete | Approve demo URL, results, README/resume claims and known limitations | Working demo, reproducible tests, honest metrics, deployment/operations runbook |

**Additional stop conditions:** Any real-money expense, use of a new commercial service, login/2FA/CAPTCHA, API key or consent workflow, changes to authorization/license terms, public deployment, high-impact data deletion, changing finalized contributions, or inability to produce leakage-free training data requires explicit human action/approval. Codex can draft instructions, scripts, or a safe migration plan but must not presume authorization.

## 4. Milestones and tasks

Treat 4–6 part-time weeks as a planning estimate. The model start date depends on observed collection yield, label maturity, and coverage across service days. Track milestone completion here and keep supporting evidence in the linked reports.

### Milestone 0A — Source audit and initial Route 1 feasibility (complete)

- [x] Audit official sources, verify dated LAMP downloads and keyless live endpoints, and compare candidate routes.
- [x] Record H0 approval for Route 1 and the pilot data access described in the feasibility report.
- [x] Audit seven service days of Route 1 stop events against archived timetables. Document as-of availability, trip-stop identity, missingness, and the prospective arrival candidate.
- [x] Measure schedule and training-offset baselines on a chronological historical replay. Document the hindsight eligibility issue and keep those results separate from the future live-trigger benchmark.
- [x] Record H1 approval for a limited live collection pilot and demonstrate one delayed match. The overnight pilot produced one eligible schedule-based prediction and no live accuracy estimate.
- [x] Record evidence in [data_feasibility.md](data_feasibility.md).

### Milestone 0B — Sustained collection and training readiness (in progress)

Current execution plan for the morning pilot: make incomplete responses visible in the collector log without increasing request volume, then use local fixtures to verify that collection continues and retries incomplete schedules. Run the morning capture within the existing authorization and bring the combined evidence to H1. H2 still gates model integration into live serving.

Test delayed-arrival matching through the collector using synthetic polls with a later arrival, a duplicate, a conflicting event, an already-arrived event, and a missing exact-key match. Check the saved outcomes and receipt lag.

- [x] Run the initial set of six live captures across weekday midday, afternoon, evening, and weekend service. Record 205 unique timetable predictions, 193 later V3 matches, and 159 exact-key LAMP corroborations through December 8. [Pilot results](data_feasibility.md#readiness-review-status)
- [x] Use a [local fixture](../tests/test_route1_pilot.py) to verify that the collector records incomplete responses and retries the schedule on the next poll.
- [x] Verify [delayed-arrival matching with synthetic polls](../tests/test_route1_pilot.py), including exact vehicle identity, duplicate receipt, conflicting timestamps, and invalid event ordering.
- [x] Capture [weekday-morning service](data_feasibility.md#monday-morning-pilot) in both directions and follow up pending trip-stops. Record 18 predictions, 14 later V3 matches, and four pending outcomes.
- [x] Cross-check all 14 weekday-morning V3 matches against the refreshed LAMP archive. The maximum timestamp difference was six seconds. [Pilot results](data_feasibility.md#monday-morning-pilot)

- [ ] Use the [approved pilot settings and commands](data_feasibility.md#approved-live-pilot). Verify bounded polling, complete-or-explicitly-incomplete responses, and recovery across collection runs before depending on unattended capture. The existing collector reads the first page of stop events. Use exact trip-stop checks to follow up pending labels when possible, and retain raw logs locally.
- [ ] Collect across both directions, weekday peak and off-peak service, and a weekend. Report candidate counts and rejection reasons, actual trip and service-day counts, and collection gaps. Retain observations and availability timestamps under the pilot's existing local scope. Track unique trips and targets alongside poll and observation counts, and deduplicate repeated target keys across runs for the first-decision benchmark.
- [ ] Measure V3 arrival first-seen lag, match and ambiguity rates, and agreement against LAMP on exactly matched trip-stops from partitions covering the pilot. Keep incomplete collection and immature labels visible in the denominators.
- [ ] Freeze the pilot replay rules before scoring. On receipt-stamped data, apply the same live eligibility at each decision time and compare the timetable baseline on mature rows. Report MAE and label denominators by direction, service window, and supported horizon bin. Count later-discovered already-arrived cases as live eligibility errors. Separate the exploratory pilot from the later model test window.
- [ ] Use observed eligible trips and mature labels per day to propose collection duration and disjoint train, optional tuning, calibration, and final test windows. **Stop at H1 before expanding the approved scope or starting model development.** Ask for approval of the feature set, trigger and horizon, label and maturity definition, and readiness criteria. If the data falls short, present the measured bottleneck and the smallest viable change.

The approved [five- and ten-minute checks](data_feasibility.md#december-22-prospective-arrival-checks) found nine and ten matches respectively across 11 targets. Keep unresolved labels pending and cross-check the December 22 archive when it covers the capture. H1 live-training readiness remains open.

### Milestone 1 — Offline model and conformal layer

For the approved historical prototype, retain the next-stop timetable horizon of 60–360 seconds and use the published upstream scheduled departure as the replay decision. Verify feed publication before each decision. Use scheduled remaining seconds, target stop sequence, direction, local decision time, and weekend indicator as model inputs. Use raw LAMP GTFS arrivals as labels. Separate November 16–22 for training, November 23–24 for calibration, and December 1–4 for final testing. Freeze the model configuration before opening the final labels. Use no tuning window for this baseline experiment.

Reuse the historical audit to build rows and count attrition. Fit and save LightGBM, calibrate the existing 80% interval on later dates, and then evaluate both on the final dates. Compare raw schedule and training-median-adjusted schedule MAE on identical rows. Report coverage, mean interval width, and label exclusions, with scheduled horizon bins 60–179 and 180–360 seconds. H2 reviews whether the model beats both point baselines and whether the observed coverage and width are acceptable. Track the run in local MLflow and summarize its evidence in the model card.

- [x] Implement the [as-of timetable feature contract](../transitpulse/timetable.py) and enforce published schedule availability in replay.
- [ ] Verify shared live feature parity with stored source and receipt timestamps and document live label maturity.
- [x] Freeze chronological service-day windows and fit LightGBM on earlier archived data. Keep calibration and final test dates separate and read the final labels after freezing both artifacts. The archive provides event time and the local run records fit time. Original receipt times remain unavailable.
- [x] Compare LightGBM and both schedule baselines on the same test rows. Report dates, sample and trip counts, MAE, and attrition in the [model card](route1_model_card.md).
- [x] Implement [split-conformal interval math](../transitpulse/conformal.py) and test quantile rank, ties, small samples, missing and nonfinite values, JSON round trips, and ordered bounds with synthetic inputs. Use `ceil((n + 1) * 0.80)` (one-indexed), reject an out-of-range rank, and clip the point estimate and lower bound at zero.
- [x] Fit the conformal radius on absolute residuals from the separate calibration window using the frozen offline model.
- [x] Evaluate coverage and width on final test dates, overall and by scheduled horizon. Record artifact versions, feature schema, and data and code hashes in local MLflow and summarize the results in the [model card](route1_model_card.md). [Split conformal reference](https://arxiv.org/abs/2107.07511)
- [x] Record the December 11 H2 decision to accept the offline point-model baseline and hold live serving. [Model card](route1_model_card.md#h2-decision)
- [ ] Obtain an explicit H2 go-ahead for the model and intervals before wiring them into live serving.

### Milestone 2 — Local prediction API and durable evidence (local replay MVP complete)

Local MVP execution plan: expose saved timetable decisions and discovery endpoints on loopback, verify responses against PostgreSQL, and label each response as replay. H1 defers the maturity cutoff and live training windows. H2 holds live model serving.

December 22 execution plan: migrate a local database, replay recorded pilot decisions and later arrivals, and verify retry and late-label behavior. H1 approved bounded Route 1 trip-stop checks at five and ten minutes after scheduled arrival. Live training and model serving remain on hold.

- [x] Serve recorded timetable ETAs from PostgreSQL over loopback with route, stop, vehicle and readiness endpoints. Verify the HTTP ETA against its source record and handle missing, stale and ambiguous targets. [Local API](../README.md#local-timetable-eta-api)
- [x] Create the local PostgreSQL schema for raw observations, predictions, arrivals, model-run metadata and evaluation history. [Migrations](../db/001_pilot.sql) · [Model runs](../db/002_model_runs.sql)
- [x] Replay the first seven captures and follow-ups with the [local importer](../scripts/replay_pilot.py). A database restart and repeat import preserved all 223 decisions and their 207 matched, 14 pending and two already-arrived outcomes.
- [x] Verify that repeated decisions for a trip-stop stay distinct, a late arrival revises a pending evaluation, a later conflict creates an ambiguous revision, and changed source evidence rolls back. [PostgreSQL fixture test](../tests/test_replay_db.py)

- [x] Verify bounded collector requests, backoff and recovery, deduplication, and position freshness. The [collector fixtures](../tests/test_route1_pilot.py) cover timeout recovery and incomplete responses.
- [x] Reconstruct scheduled remaining time with the shared timetable feature function. The replay API requires schedule and vehicle evidence available at decision time and suppresses invalid, missing, stale or ambiguous ETAs.
- [x] Use recorded collector decisions as the evaluation cohort. PostgreSQL preserves the timetable version and immutable source reference. Repeated requests read the stored decision, and distinct decisions for the same target retain separate IDs.
- [x] Verify the local migrations, restart and replay behavior. On December 24, all 18 tests passed with PostgreSQL enabled, including latest-decision selection and response parity for repeated trip-stops. An HTTP sweep across all 234 recorded targets returned 234 ETAs matching the stored seconds, version and source-record ID.
- [ ] **Deferred under H2:** Load a model/calibrator pair and serve fresh model predictions when explicitly approved. The approved replay scope evaluates freshness at the historical decision time.

### Milestone 3 — Continuous validation and monitoring

Execution plan: snapshot receipt-time evaluation revisions during local replay, expose windowed timetable error and individual evidence, then test alert and matching behavior before H3. H1 defers automatic label expiry. H2 holds model serving.

- [x] Refresh the PostgreSQL validation history during atomic replay imports, independently of HTTP reads. Match exact Route 1 identities, preserve receipt-time revisions and expose source records via the audit endpoint.
- [x] Implement the approved timetable MVP policy: leave unresolved arrivals pending. Automatic expiry and a mature-label denominator are deferred under H1.
- [x] Expose windowed replay MAE, receipt lag, status and unique-trip counts. Interval metrics are null with zero interval samples. [Monitoring contract](../README.md#local-validation-review)
- [x] Verify retries, late and out-of-order evidence, after-midnight service, incomplete feeds, invalid ordering, ambiguity, historical cutoff queries and alert boundaries. All 16 tests passed with PostgreSQL enabled.
- H3 review evidence: the 30-day replay contains 234 predictions on 49 trips, including 217 matched on 45 trips, 15 pending and two already-arrived errors. Matched MAE was 122.7 seconds and mean receipt lag was 28.8 seconds. The seven-day window has ten matches across five trips, below the proposed alert minimum.
- [x] December 24: H3 approved exact later-arrival matching, visible unresolved counts, timetable replay labeling, and a local alert for matched MAE strictly above 210 seconds with at least ten distinct matched trips.

### Milestone 4 — Local rider app and dashboard (replay MVP complete)

- [x] Display recorded Route 1 bus positions, direction, stop, decision timestamp, timetable ETA and observation age in the local Next.js rider map. Missing decisions show unavailable.
- [x] Show H3-approved windowed metrics, outcome counts, interval availability and the 210-second alert in a separate engineering dashboard.
- [x] Verify 234 recorded decisions with corresponding vehicle positions. Browser checks exercised a 353-second ETA with pending then matched history, an unavailable stop, and both the 30-day dashboard and seven-day insufficient-trips state. PostgreSQL-enabled tests passed (18). [Local replay UI](../README.md#local-replay-ui)

### Milestone 5 — Weekly retraining and release preparation

Local execution plan: exercise weekly candidate training, calibration, paired scoring and rollback with synthetic receipt-stamped data. Prepare read-only CI and a hosting decision brief. Stop at H4 before provisioning.

- [x] Exercise the local training, calibration and evaluation job with cutoff-filtered synthetic labels and separate chronological windows. Compare frozen reference and challenger pairs on identical evaluation rows. [Job](../scripts/retraining_dry_run.py)
- [x] Prepare minimal replay CI and a manual synthetic retraining workflow with a weekly schedule draft. Verify accept, reject, insufficient-data, failure retention and rollback in isolated local artifacts. [Workflow](../.github/workflows/local-replay.yml)
- [x] Prepare the synthetic scorecard, hosting alternatives and estimated costs, secret inventory, retention proposal and release runbook. [H4 decision brief](release_runbook.md)
- [ ] **Stop at H4** before provisioning or deploying any public resource. **Stop at H5** before enabling scheduled production promotion. Record each approval separately.

### Milestone 6 — Authorized deployment and release evidence

- [ ] After H4, deploy within the approved host, public exposure, and budget. The user provisions secrets through the approved secret store. Enable scheduled promotion only after H5.
- [ ] Run real end-to-end checks, including freshness, unavailable states, restart, persistence, and later matching. Report genuine holdout and available production metrics with dates, counts, and missingness.
- [ ] Demonstrate both engineering contributions and finish the reproducible quickstart, architecture diagram, provenance, limitations, rollback and operations runbook.
- [ ] **Stop at H6** before publishing final portfolio-facing claims or marking the project complete.

## 5. Evaluation methodology and safeguards

- **Target:** remaining seconds until a verified downstream stop arrival. Record prediction time, service date, vehicle/trip/stop, target horizon and actual arrival separately.
- **Time splits:** chronological windows, with no feature leakage and no reuse of final-test outcomes to tune the model or intervals. Keep related observations from the same trip together where required.
- **Model metrics:** MAE and optionally p90 absolute error; report schedule benchmark on identical eligible rows.
- **Conformal metrics:** nominal 80% coverage, *empirical* coverage, interval width, sample count and horizon subgroup results. Mention that exchangeability may be violated, so nominal guarantee is not assured on shifted transit data.
- **Validation metrics:** outcome-matching rate, unresolved/ambiguous count, evaluation latency (actual event to completed evaluation), and label provenance.
- **Alert logic:** define rolling window and minimum eligible samples; use a minimum distinct-trip count and a documented threshold. If using uncertainty estimates, account for dependence across repeated predictions.
- **Honest reporting:** Never claim that calibration improves point MAE; it primarily provides uncertainty. Missing labels can bias observed coverage; report missingness.

## 6. Example API and data contracts (provisional; change only with documented rationale)

```text
GET /health
GET /routes
GET /routes/{route_id}/stops
GET /vehicles?route_id=...
GET /eta?route_id=...&trip_id=...&stop_id=...
GET /metrics/reliability?route_id=...&window=7d
GET /predictions/{prediction_id}/audit
```

Example ETA response shape (synthetic values):

```json
{
  "route_id": "66",
  "trip_id": "example-trip",
  "stop_id": "example-stop",
  "predicted_at": "2026-11-11T13:00:00Z",
  "predicted_eta_seconds": 420,
  "interval_lower_seconds": 300,
  "interval_upper_seconds": 660,
  "nominal_coverage": 0.80,
  "model_version": "v1",
  "calibrator_version": "v1",
  "input_freshness_seconds": 15,
  "status": "prediction_available"
}
```

Return an explicit status with no numeric ETA or interval when prerequisites fail. Resolve the request to one active service-date, trip, direction and stop sequence before serving an ETA. Include the persisted prediction ID for the audit link. Avoid storing personally identifiable rider data; retain only transit events and operational metadata needed for this project.

## 7. Human interaction protocol (show this verbatim at gates)

```text
HUMAN GATE <ID>: <name>
Why this is blocking: ...
What Codex completed: ...
Evidence: <paths + test commands + results>
I need you to: <one or more specific actions or choices>
Recommended choice: ...
If you approve, I will next: ...
```

If data or access is not feasible, provide options and a recommended smallest-scope fallback instead of guessing or proceeding with fabricated data. When a task can proceed locally without affecting the decision, Codex may do safe preparatory work, but must not cross the gate.

## 8. Definition of done

- [ ] At least one supported route with verified, leakage-free training and serving features.
- [ ] Public rider app with actual model-produced ETA and 80% interval, or explicitly unavailable when live input is insufficient.
- [ ] Tested conformal implementation and genuine held-out coverage/width results.
- [ ] Persisted prediction trail + correct delayed-arrival matching with ambiguous cases exposed.
- [ ] Engineering dashboard with genuine reliability metrics, sample counts and basic alerts.
- [ ] Weekly challenger evaluation that safely rejects failures and retains production model.
- [ ] Reproducible setup, tests, documented assumptions, secure secret handling, deployment authorization and approved final demo.
