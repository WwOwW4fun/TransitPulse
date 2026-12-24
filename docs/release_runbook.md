# Local release rehearsal and H4 decision

## Reproduce the rehearsal

Use Python 3.12 in an isolated environment and the locked dry-run dependencies. macOS LightGBM requires the OpenMP runtime. Supply a new output directory for each run.

```sh
python -m pip install -r requirements-dry-run.txt
python -m scripts.retraining_dry_run data/release-rehearsal-01
```

The rehearsal creates its own synthetic reference and challenger. Both use the shared timetable features, LightGBM and an 80% split-conformal calibrator. Each fit uses earlier decisions with later labels received by the fit cutoff. Calibration follows training and the evaluation day follows both frozen pairs. The generated manifest records the split dates relative to January 5, 2026, cutoffs, counts and both artifact hashes. Scorecards contain the evaluation cohort hash. The existing real historical benchmark remains reproducible via the [model card](route1_model_card.md).

## Synthetic results and policy

The rehearsal proposes ten distinct evaluation trips, strictly improved MAE, empirical coverage of at least 80%, and mean interval width at most 120 seconds. These are test settings pending H5. The H3 dashboard alert has a separate purpose and threshold.

| Fixture | Trips | Reference MAE | Challenger MAE | Challenger coverage | Challenger mean width | Simulated decision |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Variable arrivals | 63 | 60.0 s | 0.11 s | 100% | 0.43 s | Accept |
| Constant arrivals | 63 | 0.0 s | 59.89 s | 0% | 0.43 s | Reject |
| Small cohort | 3 | — | — | — | — | Insufficient data |

Each comparison uses identical later rows for both pairs. Inspect `scorecard.json` and the two manifests before considering a release. The simulated pin is a single atomic model/calibrator selection. The exercise restores the original verified pair after acceptance and checks that a corrupt hash cannot replace it. The replay API reads timetable evidence exclusively.

## Hosting decision

| Option | Estimated incremental cost | Scope |
| --- | --- | --- |
| Current local replay | $0/month in cloud fees | Loopback rider map, metrics and audit on this computer |
| Proposed public replay on one Lightsail Linux instance | $12/month base for 2 GB RAM, 2 vCPUs and 60 GB SSD | Prebuild the web app; validate memory use before sizing. Domain, snapshots, tax and excess transfer may add cost. |

The estimate uses the [AWS Lightsail price list](https://aws.amazon.com/lightsail/pricing/). A billing alert is advisory. H4 requires an approved region, hostname, spending limit and response to overruns before provisioning.

**Proposed public scope.** Serve only read-only replay data approved for release. Keep raw JSONL files, database access, CI credentials and administrative endpoints private. The local API shells into Docker for database queries. Before public exposure, replace that access path with a least-privilege database connection, configure HTTPS and bounded requests, and verify the public response fields. Keep the Docker socket and database unreachable from the public web service.

**Retention proposal.** Keep raw captures privately for 30 days after verified import and approved backups. Keep replay evidence and revisions for 90 days or for the approved demo lifetime. Review retained evidence before expiry because deleting it affects audit reproducibility. Retention approval and a tested restore precede any cleanup.

**Secret inventory.** Local replay and the synthetic job use keyless MBTA data and require no deployment secrets. If hosted, the owner provisions restricted host access and database credentials in the host secret store. TLS certificates belong in the host's managed renewal mechanism. CI uses read-only repository access. [Placeholder inventory](../.env.example)

**Release sequence.** Review H4 for host, budget, exposure and retention. After a separate implementation authorization, restore an approved replay snapshot privately, verify health, metrics and representative audits, and test rollback to the previous snapshot before opening public access. H5 separately governs any weekly model promotion or live-serving pin.
