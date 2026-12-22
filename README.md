# TransitPulse

TransitPulse is an MBTA Route 1 project for bus arrival estimates, prediction intervals, and delayed validation against observed arrivals.

The timetable-only LightGBM prototype has completed its offline evaluation. See the [model card](docs/route1_model_card.md) for results and reproduction commands.

## Run locally

Use Python 3.12 or newer. The interval tests and pilot collector use the standard library.

```sh
python3 -m unittest discover -s tests -v
mkdir -p data
python3 scripts/route1_pilot.py "data/route1-pilot-$(date -u +%Y%m%dT%H%M%SZ).jsonl"
```

The pilot makes keyless requests to MBTA feeds for eight minutes by default. Raw captures are kept in the ignored `data/` directory. For the historical Parquet audit, install the pinned dependency with `python3 -m pip install -r requirements.txt` and follow the download and replay commands in the [feasibility report](docs/data_feasibility.md).

See the [project plan](docs/PROJECT_PLAN.md) for milestones and acceptance criteria. Data provided by MassDOT and the MBTA. TransitPulse is an independent project. [Developer agreement](https://cdn.mbta.com/sites/default/files/2023-08/mbta-massdot-develop-license-agreement.pdf)

## Local PostgreSQL replay

Start the socket-only database with `docker compose up -d --wait db`. Replay a completed Route 1 JSONL capture and any corresponding follow-up or checkpoint files together. For example:

```sh
python3 -m scripts.replay_pilot data/route1-pilot-20261214T141619Z.jsonl data/route1-pilot-20261214T141619Z-arrival-checks.json
docker compose exec -T db psql -U postgres -d transitpulse -c 'SELECT status, count(*) FROM transitpulse.latest_evaluations GROUP BY status'
TRANSITPULSE_DB_TEST=1 python3 -m unittest discover -s tests -v
```

The importer applies numbered migrations and commits each batch atomically. Replaying the same inputs preserves decisions and evidence. Query `transitpulse.evaluation_history` for the status at each receipt time. The Compose volume persists across restarts.

For a bounded prospective pilot, start `python3 -m scripts.route1_arrival_checks CAPTURE.jsonl CHECKPOINTS.jsonl` in a second terminal once the collector creates its capture file. Use a fresh checkpoint filename. The checker queries each exact trip-stop at five and ten minutes past scheduled arrival and logs both request and receipt times. Import both JSONL files after completion.

## Local timetable ETA API

With the database running and captures imported, run `python3 -m scripts.eta_api`. The API listens on `127.0.0.1:8000`. Use `GET /ready` to check replay availability, `GET /routes/1/stops` for recorded stops, and `GET /vehicles?route_id=1` for recorded trip and vehicle IDs.

```sh
curl 'http://127.0.0.1:8000/eta?route_id=1&trip_id=80383746&stop_id=1'
```

This example uses the December 22 capture. The ETA is the timetable estimate in seconds **at the recorded decision time**. The endpoint returns the latest stored decision for the selected target. If multiple targets match, narrow the request with `service_date`, `direction_id`, `stop_sequence`, or `vehicle_id`. Each available ETA includes its source filename and record number in `prediction_id`.
