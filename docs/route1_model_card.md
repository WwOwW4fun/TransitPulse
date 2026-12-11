# Route 1 offline model card

LightGBM predicts seconds from a scheduled upstream departure to an observed downstream arrival. It uses the published timetable, target stop sequence, direction, local decision minute, and weekend indicator. The model uses five numeric features and a fixed 150-round absolute-error objective. The replay checks that the GTFS feed version was published by the decision and that the scheduled arrival is 60–360 seconds away.

The pilot recordings remain separate from this experiment. The model's intended scope is offline timetable replay. A scheduled upstream departure does not establish where the bus was at that instant.

| Window | Service dates in 2026 | Matched rows | Trip instances |
| --- | --- | ---: | ---: |
| Training | November 16–22 | 25,545 | 1,446 |
| Calibration | November 23–24 | 6,978 | 427 |
| Final test | December 1–4 | 13,952 | 809 |

All labels came from archived LAMP partitions read before the corresponding fit. Chronological checks compare event times across windows. The archive has no original consumer receipt timestamps, so this benchmark does not simulate historical ingestion latency. The final window was read after saving the model and calibration radius. [Data audit](data_feasibility.md) · [LAMP bus events](https://github.com/mbta/lamp/blob/main/Data_Dictionary.md#lamp_bus_events)

## Final test results

| Scheduled horizon | Matched rows | Schedule MAE | Schedule + offset MAE | LightGBM MAE | Coverage | Mean interval width |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 60–360 s | 13,952 | 336.2 s | 285.2 s | 266.6 s | 73.5% | 532.6 s |
| 60–179 s | 11,396 | 336.8 s | 279.6 s | 260.3 s | 74.3% | 526.5 s |
| 180–360 s | 2,556 | 333.6 s | 310.4 s | 294.6 s | 69.9% | 559.9 s |

The offset baseline uses the training median residual of 168 seconds. The 80% split-conformal interval uses a radius of 288.4 seconds fitted on November 23–24, with the lower bound clipped to zero. The model improved point MAE over both schedule baselines. Coverage fell 6.5 percentage points below the nominal target overall. Time shift and repeated stops on the same trip limit the interpretation of the nominal level. [Split conformal reference](https://arxiv.org/abs/2107.07511)

Of 19,376 eligible scheduled test targets, 3,236 had already arrived by the replay decision, 2,165 lacked a raw arrival, and 23 had an ambiguous match. The reported errors apply to later matched arrivals. Eligibility based on observed vehicle progress and the handling of pending live labels remain separate pilot questions.

## Reproduce

Use Python 3.12 and the [locked model dependencies](../requirements-model.txt). On macOS, LightGBM needs the OpenMP runtime. Download the five 2026 timetable files using the feasibility report, plus the daily LAMP partitions for November 16–24 and December 1–4. [LightGBM installation](https://pypi.org/project/lightgbm/)

```sh
python -m pip install -r requirements-model.txt
python -m unittest discover -s tests -v
python -m scripts.train_route1 "$data_dir" data/route1-offline-recheck
```

The original artifacts are under `data/route1-offline-v1/`. The metrics JSON records code and data hashes, model and calibrator hashes, runtime versions, splits, and exclusions. The local SQLite MLflow run is `cfced221f83b4c948fb66e8eb86c69dd`. Later LAMP revisions can change replay results.

## H2 decision

On December 11, 2026, the project owner accepted the Route 1 LightGBM point model as the offline baseline and held live serving. The nominal 80% interval achieved 73.5% coverage, and live feature parity and label maturity remain open. Wiring an approved model and calibrator into serving requires a later H2 go-ahead.
