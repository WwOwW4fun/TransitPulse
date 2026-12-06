# TransitPulse

TransitPulse is an MBTA Route 1 project for bus arrival estimates, prediction intervals, and delayed validation against observed arrivals.

The historical schedule audit and two bounded live pilot runs are complete. The split-conformal interval component has synthetic test coverage. LightGBM training and real-data interval evaluation await the Route 1 data-readiness review.

## Run locally

Use Python 3.12 or newer. The interval tests and pilot collector use the standard library.

```sh
python3 -m unittest discover -s tests -v
mkdir -p data
python3 scripts/route1_pilot.py "data/route1-pilot-$(date -u +%Y%m%dT%H%M%SZ).jsonl"
```

The pilot makes keyless requests to MBTA feeds for eight minutes by default. Raw captures are kept in the ignored `data/` directory. For the historical Parquet audit, install the pinned dependency with `python3 -m pip install -r requirements.txt` and follow the download and replay commands in the [feasibility report](docs/data_feasibility.md).

See the [project plan](docs/PROJECT_PLAN.md) for milestones and acceptance criteria. Data provided by MassDOT and the MBTA. TransitPulse is an independent project. [Developer agreement](https://cdn.mbta.com/sites/default/files/2023-08/mbta-massdot-develop-license-agreement.pdf)
