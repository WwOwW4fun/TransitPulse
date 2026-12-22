# TransitPulse Milestone 0 — Data feasibility

**Status as of December 22, 2026** — H0 approved Route 1. The approved live pilot completed its weekday-morning capture and the LAMP cross-check. The H1 live-data readiness review remains open.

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

The December 7 refresh of that partition covered all four Sunday matches. LAMP and V3 differed by 0, 7, 0, and 6 seconds on those exact trip-stop and vehicle matches. For the two pending V3 targets, LAMP subsequently supplied one raw arrival at 15:21:06 EST, after the follow-up window, and one derived-only arrival. Neither is counted as a V3 match.

### Weekday pilot comparison

For the December 7 capture, run the approved collector for 30 minutes, check unresolved live predictions with trip-filtered V3 results, and compare the two eligibility rules in a local replay. The replay uses each vehicle response's receipt time as the decision time. Both rules require revenue service, a source observation no older than 45 seconds, a schedule received by that time, an exact current and target stop match, and no target arrival already seen. The timetable rule also requires 60–360 scheduled seconds remaining. The exploratory progress rule requires the feed to show the vehicle approaching a stop (`IN_TRANSIT_TO` or `INCOMING_AT`), and uses no timetable cutoff. Compare unique first decisions by trip-stop and vehicle. Count later-discovered arrivals at or before the replay decision as eligibility errors. Keep unmatched outcomes pending when collection ends.

The Monday run covered 16:22:42–16:52:42 EST. It completed 120 polls with no request errors, captured 1,671 observations across 20 revenue trips (11 in direction 0 and nine in direction 1), and saw 241 distinct V3 arrival keys. The largest vehicle snapshot gap was 20.7 seconds. The collector read the first page of Route 1 stop events. A spot check confirmed further pages were available. The targeted follow-up queried the trips for 18 unresolved keys across both rules for two minutes, found arrivals for nine keys, and had no request or pagination errors.

| Rule | Unique targets | Trips | Matched | Pending | Had already arrived |
| --- | ---: | ---: | ---: | ---: | ---: |
| Timetable window | 83 | 13 | 82 | 1 | 0 |
| Vehicle progress, replay only | 135 | 16 | 111 | 9 | 15 |

The timetable replay reproduced all 83 live target keys. At the capture cutoff it had 75 matches and eight pending. After follow-up, the matched schedule baseline MAE was 144 seconds and the median time between arrival and first receipt was 22 seconds. Direction 0 matched 37 of 38 targets (118 s MAE), and direction 1 matched 45 of 45 (165 s MAE). Scheduled horizons from one to under three minutes matched 24 of 25 (58 s MAE), and three to six minutes matched 58 of 58 (179 s MAE). These scores cover the matched rows from a single collection window.

Of 831 live timetable-window exclusions, the receipt-time reconstruction found 602 with more than six minutes remaining, 206 whose scheduled time had passed, and 23 with less than a minute remaining. The progress rule found more matches, with 15 already-arrived errors among its 135 candidate targets and zero conflicting timestamps observed. The local raw log is `data/route1-pilot-20261207T212242Z.jsonl`, alongside the `-arrival-checks.json` and `-replay.json` evidence. The December 7 LAMP object checked after collection was published at 14:33 EST, before this capture, so its labels cannot yet be cross-checked for this window. [December 7 LAMP partition](https://performancedata.mbta.com/lamp/bus_vehicle_events/20261207.parquet)

The December 8 refresh included a unique raw LAMP arrival for all 82 of Monday's V3-matched timetable targets. The timestamps were identical for 59 targets and differed by at most eight seconds. All 111 progress-replay matches also had a unique raw LAMP arrival, with 77 exact timestamps and a maximum difference of 11 seconds. The rules share some targets.

### Tuesday midday pilot

On December 8 from 13:38:03 to 14:08:03 EST, the same collector recorded 1,025 vehicle observations across 13 revenue trips and 207 distinct V3 arrival keys. It completed 114 polls. One read timed out and collection resumed after a 105-second snapshot gap. The live collector issued 46 timetable predictions, with 37 matches, seven pending, and two already-arrived events at cutoff. The two-minute trip-filtered follow-up found arrivals for seven of 15 unresolved keys across the three cohorts below, with no request or pagination errors.

| Rule | Targets | Trips | Matched | Pending | Already arrived |
| --- | ---: | ---: | ---: | ---: | ---: |
| Live timetable | 46 | 8 | 42 | 2 | 2 |
| Timetable replay | 45 | 8 | 42 | 2 | 1 |
| Vehicle progress replay | 99 | 12 | 87 | 6 | 6 |

The extra live target used a schedule fetched between the vehicle receipt and the live decision. The replay required the schedule to be available at vehicle receipt. Of 698 live window exclusions, the receipt-time reconstruction found 352 with more than six minutes remaining, 312 whose scheduled arrival had passed, and 34 with less than one minute remaining. The two already-arrived live labels occurred roughly one and two seconds before their decisions and were received afterward.

Across the 42 live matches, the timetable had a mean absolute error of 128 seconds and a median label receipt lag of 23 seconds. Direction 0 matched 13 of 14 targets (95 s MAE), and direction 1 matched 29 of 32 (143 s MAE). Scheduled horizons from one to under three minutes matched 23 of 24 (68 s MAE), and three to six minutes matched 19 of 22 (201 s MAE). These are matched-only pilot results. The December 8 LAMP partition available after collection was published at 09:24 EST, before the run. Raw, follow-up, and replay evidence is local under `data/route1-pilot-20261208T183803Z*`. [December 8 LAMP partition](https://performancedata.mbta.com/lamp/bus_vehicle_events/20261208.parquet)

The December 8 evening refresh included a unique raw LAMP arrival for all 42 of Tuesday midday's V3-matched timetable targets. The timestamps were identical for 26 and differed by at most six seconds. All 87 progress-replay matches also had exact-key LAMP arrivals, with 62 identical timestamps and a maximum difference of six seconds.

### Tuesday evening pilot

On December 8 from 20:17:50 to 20:47:50 EST, the collector completed 120 polls with no request errors. It recorded 703 vehicle observations across eight trips (four per direction) and 194 distinct V3 arrival keys. The largest snapshot gap was 15.1 seconds. The live timetable issued 31 predictions. Twenty-nine matched by the cutoff, and the two-minute trip-filtered follow-up matched one more. Across both replay rules, follow-up found arrivals for three of nine unresolved keys with no request or pagination errors.

| Rule | Targets | Trips | Matched | Pending | Already arrived |
| --- | ---: | ---: | ---: | ---: | ---: |
| Timetable, live and replay | 31 | 5 | 30 | 1 | 0 |
| Vehicle progress replay | 86 | 7 | 75 | 5 | 6 |

The timetable replay reproduced all 31 live target keys. The matched live timetable MAE was 112 seconds, and the median arrival receipt lag was 23 seconds. Direction 0 matched 13 of 13 (154 s MAE), and direction 1 matched 17 of 18 (80 s MAE). Scheduled horizons from one to under three minutes matched 15 of 15 (62 s MAE), and three to six minutes matched 15 of 16 (163 s MAE).

Of 439 live window exclusions, the receipt-time reconstruction found 376 whose scheduled arrival had passed, 42 with more than six minutes remaining, and 21 with less than one minute remaining. The progress replay yielded 45 more matches with six already-arrived targets. The latest available December 8 LAMP partition ended before the evening capture. Raw, follow-up, and replay evidence is local under `data/route1-pilot-20261209T011750Z*`.

The December 9 LAMP refresh included a unique raw arrival for all 30 of Tuesday evening's V3-matched timetable targets. Seventeen timestamps were identical and the largest difference was 11 seconds. All 75 progress-replay matches also had exact-key LAMP arrivals, with 49 identical timestamps and a maximum difference of 11 seconds.

### Wednesday afternoon pilot

On December 9 from 14:21:15 to 14:51:15 EST, the collector completed 108 polls and logged 804 vehicle observations across 11 trips (seven in direction 0 and four in direction 1) and 193 distinct V3 arrival keys. Two requests timed out. The largest snapshot gap was 204 seconds, and collection resumed within the same window. The live timetable issued 38 predictions. Thirty-two matched by the cutoff, and two more matched during follow-up. Across both replay rules, the two-minute trip-filtered follow-up returned arrivals for four of 13 unresolved keys with no request or pagination errors.

| Rule | Targets | Trips | Matched | Pending | Already arrived |
| --- | ---: | ---: | ---: | ---: | ---: |
| Timetable, live and replay | 38 | 6 | 34 | 4 | 0 |
| Vehicle progress replay | 85 | 10 | 72 | 8 | 5 |

The timetable replay reproduced all 38 live target keys. The matched live timetable MAE was 117 seconds, and the median arrival receipt lag was 24 seconds. Direction 0 matched 11 of 13 (95 s MAE), and direction 1 matched 23 of 25 (128 s MAE). Scheduled horizons from one to under three minutes matched 17 of 19 (55 s MAE), and three to six minutes matched 17 of 19 (180 s MAE).

Of 485 live window exclusions, the receipt-time reconstruction found 391 whose scheduled arrival had passed, 74 with more than six minutes remaining, and 20 with less than one minute remaining. The progress replay produced 38 more matches, with five already-arrived targets. The December 9 LAMP object checked after collection was published at 13:54 EST, before the run. Raw, follow-up, and replay evidence is local under `data/route1-pilot-20261209T192115Z*`. [December 9 LAMP partition](https://performancedata.mbta.com/lamp/bus_vehicle_events/20261209.parquet)

The December 14 refresh of the December 9 partition supplied a unique raw arrival for all 34 later V3 matches from this capture. Twenty-one timestamps agreed exactly and the largest difference was 23 seconds. The refreshed archive supplied a later arrival for three of the four targets still pending in V3. Those three remain outside the V3 match and receipt-lag denominators.

### Monday morning pilot

On December 14, the collector ran from 09:16:20 to 09:46:20 EST. All 120 polls returned, and all 120 stop-event responses indicated more pages beyond the first. The largest gap between Route 1 vehicle receipts was 15.3 seconds. The run included 1,226 vehicle observations across 19 revenue trips, with nine in direction 0 and ten in direction 1. The collector rejected 921 observations outside the timetable horizon and 141 with a stale or missing position. It issued 18 timetable predictions across seven trips.

Ten predictions matched by the cutoff. Eight trip-filtered follow-up polls found exact arrivals for four of the eight pending predictions, with no request errors or pagination. Four remain pending, including one that had already been open for about 29 minutes at the original cutoff. The observed outcomes included zero ambiguous or already-arrived cases.

| Slice | Predictions | Later matches | Pending | Timetable MAE on matches |
| --- | ---: | ---: | ---: | ---: |
| All | 18 | 14 | 4 | 54.1 s |
| Direction 0 | 9 | 7 | 2 | 65.3 s |
| Direction 1 | 9 | 7 | 2 | 43.0 s |
| Scheduled 60 to under 180 seconds | 12 | 10 | 2 | 52.0 s |
| Scheduled 180 to 360 seconds | 6 | 4 | 2 | 59.5 s |

Median arrival-to-first-receipt lag was 23.6 seconds across the 14 matches, with a maximum of 29.5 seconds. A replay using vehicle receipt time and only schedules and arrivals available by that time selected all 18 of the same trip-stop and vehicle keys. Each logged prediction had source and receipt times in the expected order. The December 22 LAMP refresh corroborated all 14 V3 matches by exact service date, trip, direction, stop sequence, stop ID and vehicle. Nine timestamps agreed exactly and the largest difference was six seconds. The partition supplied no exact-key raw arrival for the four pending predictions. The raw capture and targeted follow-up are under `data/route1-pilot-20261214T141619Z*`. [December 14 LAMP partition](https://performancedata.mbta.com/lamp/bus_vehicle_events/20261214.parquet)

### Readiness review status

The first seven captures yielded 223 unique live timetable predictions across 44 trip instances on six service days. After targeted follow-up, 207 matched a later V3 arrival, 14 remained pending in V3, and two were already-arrived errors. The receipt-time replay reproduced 222 of the 223 target keys across captures and selected no extra keys. LAMP corroborated all 207 V3 matches, with a maximum timestamp difference of 23 seconds. The pilot now covers weekday morning, midday, afternoon, evening, and weekend service.

At the original collection cutoffs, before targeted follow-up, the first six raw logs contained 176 matches, 27 pending predictions, and two unusable event times. For the 176 matches, first receipt followed the observed arrival by a median of 22.4 seconds, a 90th percentile of 30.9 seconds, and a maximum of 204.1 seconds. Targeted follow-up found 17 additional matches. The lag figures cover arrivals seen during collection. A maturity cutoff also needs evidence on how long initially pending predictions take to resolve.

Of 134 predictions made early enough for collection to continue at least five minutes past scheduled arrival, 129 had a V3 match by that point, one matched later, two were already-arrived errors, and two remained pending. One later match was first seen more than 10 minutes past schedule. Treat a five-minute check as a follow-up opportunity and keep unresolved labels pending when polling is incomplete. The pilot supports continued testing of the timetable trigger. A label maturity cutoff and fresh, disjoint service-day windows for live-progress model development remain open for H1.

### December 22 prospective arrival checks

An eight-minute Route 1 capture from 14:55 to 15:03 EST produced 11 timetable predictions across five trips. Seven matched during collection. All 32 route-wide stop-event polls indicated additional pages. Each target then received one trip-filtered request at five minutes and one at ten minutes past scheduled arrival. All 22 responses were complete, and all requests began within 1.3 seconds of their due times.

| Checkpoint | Later arrivals matched | Pending |
| --- | ---: | ---: |
| Five minutes | 9 | 2 |
| Ten minutes | 10 | 1 |

For the additional match, V3 eventually reported an arrival timestamp 14.3 seconds before the five-minute response was received. The exact event was absent from that response and present at ten minutes. Keep the last target pending. This small sample supports a second check and leaves a general maturity cutoff open. The December 22 LAMP partition available after the checks was last modified at 13:29 EST, before collection. The local evidence is under `data/route1-pilot-20261222T195500Z*`. [LAMP partition](https://performancedata.mbta.com/lamp/bus_vehicle_events/20261222.parquet)

The local PostgreSQL replay now covers eight captures and 234 decisions, with 217 later V3 matches, 15 pending and two already-arrived errors.
