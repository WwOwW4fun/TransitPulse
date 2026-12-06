# TransitPulse Milestone 0 — Data feasibility

**Status as of December 6, 2026:** H0 approved for Route 1. H1 approved for the live data collection pilot.

## Source audit on December 5, 2026 (Eastern time)

### Live API and access

- MBTA V3 provides live vehicle position and status through `/vehicles`, observed arrivals and departures through `/stop_events`, scheduled stop times through `/schedules`, agency ETAs through `/predictions`, and reference data through `/routes`, `/route_patterns`, `/trips`, and `/stops`. The documented stop-event filters have no date range. Use it to test prospective outcome matching and measure retention and first-seen lag. [V3 API reference](https://api-v3.mbta.com/docs/swagger)
- A keyless `/routes` request returned HTTP 200 and `x-ratelimit-limit: 20`. MBTA documents 20 requests/minute without a key and 1,000/minute with a standard key. The proposed pilot uses keyless polling with cached schedules and reference data, at most one vehicle request and one stop-event request every 30 seconds on average. Count pagination and retries in a shared budget, and back off on HTTP 429. [MBTA API best practices](https://www.mbta.com/developers/v3-api/best-practices) · [API portal](https://api-v3.mbta.com/)
- The developer agreement conditions data use on acceptance. It requires MassDOT attribution, restricts use of agency marks, and prohibits presenting the app as an agency or partner. Confirm source use under these terms at H0. No account or manual download is needed for the proposed pilot. [MassDOT Developers License Agreement, §§2–4](https://cdn.mbta.com/sites/default/files/2023-08/mbta-massdot-develop-license-agreement.pdf)

### Historical downloads

| Source | Direct verification | Pilot use |
| --- | --- | --- |
| LAMP dated bus events | An anonymous byte-range GET returned HTTP 206 and `PAR1` on October 15 (27,085,161 bytes), November 18 (27,061,762 bytes), and December 3 (26,938,529 bytes). | First choice for observed stop arrivals and schedule cross-checks. Route coverage and row quality still need measurement. [October 15](https://performancedata.mbta.com/lamp/bus_vehicle_events/20261015.parquet) · [November 18](https://performancedata.mbta.com/lamp/bus_vehicle_events/20261118.parquet) · [December 3](https://performancedata.mbta.com/lamp/bus_vehicle_events/20261203.parquet) |
| LAMP Tableau bus exports | The same probe confirmed both the recent file (190,079,049 bytes) and all-events file (9,260,274,956 bytes). The MBTA code identifies the daily and Tableau object paths. | Prefer daily partitions to limit bandwidth. [Publisher paths](https://github.com/mbta/lamp/blob/main/src/lamp_py/runtime_utils/remote_files.py) |
| LAMP GTFS archive | The 2026 `feed_info.parquet` probe returned HTTP 206 and `PAR1` (246,047 bytes). | Planned service. Select the schedule version applicable to the service date and verify its publication precedes the prediction. [GTFS archive instructions](https://performancedata.mbta.com/) |
| MBTA Open Data Portal | The 2026 item metadata says CC0. A byte-range GET of the ZIP directory returned HTTP 206 and showed monthly CSVs from January through October. The ZIP is 315,343,244 bytes. | The portal defines `actual` as timepoint departure and warns about incomplete coverage. Useful for timepoint cross-checks and a separately defined departure analysis. [Item metadata and data dictionary](https://www.arcgis.com/sharing/rest/content/items/9d8a8cad277545c984c1b25ed10b7d3c?f=json) |

The LAMP dictionary describes a derived event export. It distinguishes the earliest GTFS-RT `STOPPED_AT` source timestamp, `gtfs_arrival_dt`, from `stop_arrival_dt`, which can use TransitMaster and be adjusted to preserve stop order. The probes establish file availability. Historical GPS snapshot availability and the receipt time of upstream observations remain unverified. [LAMP data dictionary](https://github.com/mbta/lamp/blob/main/Data_Dictionary.md#lamp_bus_events)

### Candidate routes

| Route | V3 endpoints | Matching route patterns returned |
| --- | --- | ---: |
| 1 | Harvard Square–Nubian Station | 2, one in each direction |
| 39 | Forest Hills Station–Back Bay Station | 8 |
| 66 | Harvard Square–Nubian Station | 7 |

Counts are the patterns returned with the exact requested route ID in the resource relationship. Some route-filter responses also contained other routes. Route 1 returned 46 stop resources and is the recommended pilot because it had the simplest observed pattern structure. [V3 routes](https://api-v3.mbta.com/routes?filter%5Bid%5D=1,39,66) · [Route 1 patterns](https://api-v3.mbta.com/route_patterns?filter%5Broute%5D=1)

Each of the Route 1 schedule, vehicle, and stop-event probes returned one resource using `page[limit]=1`. The vehicle had status `STOPPED_AT`, stop sequence 4, and source update time `2026-12-05T22:17:15-05:00`. The stop event reported service date `2026-12-05` and arrival at `2026-12-05T22:17:05-05:00`, stop sequence 3, trip `79301646`, stop `2`. The vehicle and stop-event probes independently sampled different trips. [V3 API reference](https://api-v3.mbta.com/docs/swagger)

### Reproduce the availability checks

```sh
curl -fgsS -D - 'https://api-v3.mbta.com/routes?filter[id]=1,39,66&filter[type]=3'
curl -fgsS 'https://api-v3.mbta.com/stop_events?filter[route]=1&page[limit]=1'
curl -fsSL -D /dev/stderr -r 0-3 --max-filesize 2048 \
  'https://performancedata.mbta.com/lamp/bus_vehicle_events/20261118.parquet' | xxd
curl -fsSL -D /dev/stderr -r -32768 --max-filesize 65536 \
  'https://www.arcgis.com/sharing/rest/content/items/9d8a8cad277545c984c1b25ed10b7d3c/data' \
  | strings | rg '2026.*csv'
```

## Route 1 feasibility results after H0 approval

Examined seven consecutive service days from November 16–22, 2026, including both directions and a weekend. The sample contains 36,120 Route 1 LAMP rows. The independent archived GTFS schedule supplied 1,503 planned trip instances and 34,569 adjacent stop pairs. The two applicable feed versions were published November 13 at 21:35:28 UTC and November 19 at 01:01:13 UTC. Every replay uses a feed published before its decision time. [Dated LAMP input example](https://performancedata.mbta.com/lamp/bus_vehicle_events/20261116.parquet) · [GTFS archive](https://performancedata.mbta.com/)

### Arrival labels and matching

Use LAMP `gtfs_arrival_dt` as the historical arrival candidate. This UTC timestamp records the earliest GTFS-RT `STOPPED_AT` message for the trip-stop and is a proxy for arrival in the stop area. Live V3 `arrived` is the prospective candidate. Cross-source agreement and revision behavior for the same trip-stop remain unmeasured. [LAMP data dictionary](https://github.com/mbta/lamp/blob/main/Data_Dictionary.md#lamp_bus_events) · [V3 API reference](https://api-v3.mbta.com/docs/swagger)

The replay joins the service date, route, direction, scheduled trip ID, `gtfs_stop_sequence`, and stop ID. It requires the raw GTFS trip ID to agree and rejects competing vehicle/pullout assignments or raw arrival times. Preserve stop sequence for repeated stop IDs. Keep source event times separate from receipt times. Of all 36,120 source rows, 3,113 lacked the raw arrival, 1,596 lacked the derived LAMP arrival, 1,386 lacked the raw GTFS trip ID, and 37 had differing raw and normalized trip IDs. The route, normalized trip, direction, stop, and GTFS stop sequence were present on every Route 1 row in the sample. Among 30,768 eligible unique raw matches with a derived timestamp available, 511 timestamps differed and 11 differed by more than 60 seconds.

| Outcome among 33,741 eligible schedule pairs | Count | Share |
| --- | ---: | ---: |
| Unique raw arrival after the replay decision | 25,641 | 76.0% |
| Unique raw arrival at or before the replay decision | 5,127 | 15.2% |
| Matching trip-stop with missing raw arrival | 2,927 | 8.7% |
| Ambiguous vehicle or arrival | 46 | 0.1% |

There were zero absent scheduled stop keys and zero unresolved raw-trip ID mismatches after eligibility filtering. The 2,973 missing or ambiguous labels make up 8.8% of eligible pairs. The 5,127 already-arrived rows are also ineligible for remaining-time evaluation. Daily counts are emitted by the script. The denominator comes from the published schedule, so a missing observation cannot by itself remove a trip-stop from the audit.

The replay command below regenerates the matched rows. On service date November 16, trip `78181030` at stop `2` (sequence 3) was scheduled to arrive at `09:38:00Z` and observed at `09:39:15Z`. Trip `78181076` kept service date November 16 while arriving at the same stop at `2026-11-17T06:14:42Z` (`01:14:42 EST`). Across the full raw Route 1 sample, 2,327 recorded raw arrivals fell after local midnight for their service date. The GTFS parser uses the service-day noon-minus-12-hours convention and retains hours greater than 23. The sample window does not span a daylight saving transition. [GTFS Schedule reference](https://gtfs.org/documentation/schedule/reference/#field-types)

### Chronological schedule baseline

The decision timestamp is the upstream stop's scheduled departure. The predicted remaining time is the target stop's scheduled arrival minus that timestamp. Include pairs with scheduled remaining time of 60–900 seconds. The label is the target's raw observed arrival minus the decision time. The fitted baseline adds the training median signed residual of **137 seconds** to the schedule ETA and floors the result at zero. No live vehicle status, GPS, agency predictions, or completed-trip fields enter either baseline.

| Service dates | Matched rows | Schedule MAE | Schedule + training offset MAE |
| --- | ---: | ---: | ---: |
| Nov 16–19, training | 14,446 | 269.76 s | 233.27 s |
| Nov 20–22, holdout | 11,195 | 359.64 s | 297.56 s |

| Holdout scheduled horizon | Matched rows | Schedule MAE | Schedule + training offset MAE |
| --- | ---: | ---: | ---: |
| 60–179 s | 9,514 | 363.45 s | 297.59 s |
| 180–359 s | 1,613 | 336.77 s | 294.05 s |
| 360–900 s | 68 | 368.63 s | 377.37 s |

The main scores condition on arrivals after a scheduled trigger, which can be determined only in hindsight in this replay. As a sensitivity check, scoring **arrival time** on all 12,896 uniquely labeled holdout rows, including the 1,701 arrivals at or before the trigger, gave 338.69 s schedule MAE and 302.87 s adjusted MAE with the same training offset. These are schedule replay results. A live trigger based on observed bus progress changes the eligible population and needs its own benchmark. Stops within a trip are correlated, and the one-week sample has limited support beyond six minutes.

### Live parity and data availability at prediction time

Seven pairs of keyless Route 1 vehicle and stop-event responses were recorded at 15-second intervals from 22:40:18 to 22:41:50 EST on December 5. All 56 vehicle observations, covering eight trips, could join to the V3 schedule on trip, direction, stop ID, and stop sequence. The dated schedule query returned 192 rows. A separate GTFS-RT Vehicle Positions snapshot supplied an explicit service date for all eight Route 1 entries. The V3 stop-event probe read the first 30 results each round, so its 34 unique observed arrivals and three later next-stop matches show join feasibility. They cannot estimate route-level event coverage or latency. A point query for historical LAMP trip `78182075` returned zero V3 stop events. [V3 API reference](https://api-v3.mbta.com/docs/swagger) · [GTFS-RT Vehicle Positions](https://cdn.mbta.com/realtime/VehiclePositions_enhanced.json)

For example, trip `79301320` in direction 1 was observed `STOPPED_AT` sequence 18 at receipt time `2026-12-06T03:40:18.860Z`. V3 later reported an arrival at stop `856`, sequence 19, at `2026-12-06T03:40:34Z`. That arrival was first seen by the probe at `2026-12-06T03:40:49.419Z`, with service date December 5. The schedule was queried separately for parity, so this demonstrates a later matching event and the necessary serving fields, with no retrospective live ETA score.

| Input or outcome | Historical replay | Live availability rule |
| --- | --- | --- |
| Local time, weekday, service date | Decision clock and active GTFS calendar | Use the prediction clock and producer trip service date; retain UTC instants. |
| Trip, direction, scheduled stop order, scheduled remaining time | Published GTFS only | Use a versioned schedule fetched before decision time and require an exact trip and stop match. |
| Current/next stop, vehicle freshness, upstream delay | Excluded. The files do not establish when upstream data reached a consumer. | Save vehicle status and `updated_at` or GTFS-RT timestamp along with collector receipt. Use progress and any upstream delay only after receipt and when consistent with the active trip. |
| Position, speed, or path progression over time | Excluded. The dated LAMP export contains aggregate event fields without a verified full position history or historical receipt times. | Build only from prospectively recorded snapshots received by the decision time. |
| Target arrival | Historical raw observed arrival used only after prediction for labeling | Match a later `arrived` event and retain its first-seen time and any revisions. Keep missing or conflicting events unresolved. |

### H1 recommendation

Approve prospective Route 1 data collection for both directions and the next scheduled alighting stop, initially in a **1–6 minute scheduled-horizon** band where the sample is strongest. Use versioned timetable data plus fresh observed stop progress, and treat the first later V3 `arrived` as a provisional stop-area arrival. Compare the live label to LAMP for overlapping trips before accepting it for continuous validation. Suppress ETA when trip identity, schedule match, progress, or freshness cannot be established.

The schedule replay can support an offline benchmark. Hold live-feature model training until receipt-stamped observations demonstrate usable as-of coverage, and reserve new later data for model and conformal evaluation. The initial live probe establishes field and join feasibility while leaving sustained coverage and timestamp agreement open.

### Reproduce the historical audit

From the project directory, using Python 3.12 and PyArrow 22.0.0:

```sh
data_dir=$(mktemp -d)
for day in 20261116 20261117 20261118 20261119 20261120 20261121 20261122; do
  curl -fLSs --retry 2 --max-time 120 \
    "https://performancedata.mbta.com/lamp/bus_vehicle_events/$day.parquet?transitpulse=milestone0" \
    -o "$data_dir/$day.parquet" || exit 1
done
for name in feed_info trips stop_times calendar calendar_dates; do
  curl -fLSs --retry 2 --max-time 120 \
    "https://performancedata.mbta.com/lamp/gtfs_archive/2026/$name.parquet?transitpulse=milestone0" \
    -o "$data_dir/$name.parquet" || exit 1
done
python scripts/route1_feasibility.py "$data_dir" --matched-csv "$data_dir/matched.csv"
```

LAMP can republish historical partitions. Exact counts above reflect downloads retrieved December 5, 2026 Eastern time. Raw downloads and the full derived CSV were kept outside the workspace.

## Approved live pilot

Capture Route 1 vehicle updates and observed V3 stop arrivals every 15 seconds with the local [pilot collector](../scripts/route1_pilot.py). Join to a V3 schedule fetched before the decision. Use the service date in the GTFS-RT trip descriptor and admit vehicle positions no more than 45 seconds old. Select the next scheduled stop that allows alighting within the approved 60–360 second timetable horizon, and record one prediction per vehicle and target. After collection, classify each target using its exact trip-stop and vehicle key. Keep arrivals that have yet to appear pending.

```sh
mkdir -p data
python3 scripts/route1_pilot.py "data/route1-pilot-$(date -u +%Y%m%dT%H%M%SZ).jsonl"
```

### First collection run

The first local run covered 23:30:59–23:38:59 EST on December 5, 2026. It completed 32 polls without request errors, captured 232 vehicle observations and 117 distinct V3 arrival keys, and recorded one eligible next-stop prediction. Of the vehicle observations, 198 were outside the scheduled-horizon band and seven were stale or missing a position timestamp. Observations for the same target after a prediction were skipped, so those counts represent observations rather than trips. At the end of collection, the sole prediction was pending.

The targeted follow-up matched trip `79301333`, stop `66` (sequence 2), and vehicle `y1909` to a V3 arrival. The prediction was recorded at 23:32:14.991 EST, the bus arrived at 23:39:25 EST, and the targeted check first saw the label at 23:39:43.080 EST. The follow-up is recorded in the local pilot data.

Verified the prediction's source, receipt, and decision order, the schedule and stop key, the configured horizon, and outcome reconciliation against the local log. The latest raw Route 1 arrival in the retrieved December 5 LAMP partition was 20:52:09 EST. That version of the archive cannot validate the later pilot prediction. The nighttime run establishes the collection path and is too sparse for a live accuracy estimate or model training.

On December 6, the refreshed LAMP partition included the first run's matched trip, stop, and vehicle. Its raw GTFS arrival was 23:39:19 EST, six seconds before the V3 arrival of 23:39:25 EST. Reconstructing the first run's window exclusions from recorded receipt times split the 198 observations into 128 whose scheduled arrival time had passed and 70 whose scheduled arrival was more than six minutes away. [Refreshed December 5 LAMP partition](https://performancedata.mbta.com/lamp/bus_vehicle_events/20261205.parquet)

### Sunday daytime rerun

On December 6 from 15:10 to 15:18 EST, the same collector completed 32 polls without request errors. It recorded 352 vehicle observations across 15 revenue trips, 143 distinct V3 arrival keys, and six schedule-based predictions. At the eight-minute cutoff, three predictions had a matched arrival and three were pending.

Reconstructing the 295 window exclusions from the logged receipt times gave 255 observations whose scheduled arrival had already passed, nine with less than one minute left, and 31 with more than six minutes left. The reconstruction reconciled to the collector total. These are repeated observations across trips.

A two-minute targeted follow-up matched one more prediction, leaving two pending. The four matched schedule ETAs had a mean absolute error of 64.5 seconds. All six predictions passed the as-of and schedule key checks. The matched sample is too small to estimate live accuracy, and the available December 6 LAMP partition was published before the run. [December 6 LAMP partition](https://performancedata.mbta.com/lamp/bus_vehicle_events/20261206.parquet)

### Readiness review status

The two runs yielded seven predictions across both directions, with five later arrival matches and two pending at the last check. Their 493 combined timetable-window exclusions included 383 observations whose scheduled arrival had already passed. Only one matched prediction has a documented V3–LAMP comparison. Weekday coverage, a measured label maturity cutoff, and enough eligible trips for disjoint chronological windows remain open. Continue the bounded pilot under its existing settings and bring those results to H1 before fitting LightGBM.
