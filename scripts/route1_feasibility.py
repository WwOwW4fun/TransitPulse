"""Audit Route 1 stop labels and replay a schedule-only ETA at scheduled departures."""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import UTC, date, datetime, time, timedelta
import json
from pathlib import Path
from statistics import mean, median
from zoneinfo import ZoneInfo

import pyarrow.parquet as pq

ROUTE = "1"
EASTERN = ZoneInfo("America/New_York")
DAYS = [date(2026, 11, day) for day in range(16, 23)]
TRAIN_END = date(2026, 11, 19)
EVENT_COLUMNS = [
    "service_date", "trip_id", "trip_id_gtfs", "route_id", "direction_id",
    "gtfs_stop_sequence", "stop_id", "vehicle_label", "tm_pullout_id",
    "gtfs_arrival_dt", "stop_arrival_dt", "tm_actual_arrival_dt",
    "gtfs_first_in_transit_dt", "schedule_joined",
]


def read(data_dir, filename, columns, filters=None):
    return pq.read_table(
        data_dir / f"{filename}.parquet", columns=columns, filters=filters,
    ).to_pylist()


def scheduled_time(day, value):
    hours, minutes, seconds = map(int, value.split(":"))
    service_start = datetime.combine(day, time(12), EASTERN).astimezone(UTC) - timedelta(hours=12)
    return service_start + timedelta(hours=hours, minutes=minutes, seconds=seconds)


def schedule(data_dir, day):
    day_number = int(day.strftime("%Y%m%d"))
    active = [("gtfs_active_date", "<=", day_number), ("gtfs_end_date", ">=", day_number)]
    feeds = read(data_dir, "feed_info", ["feed_version"], active)
    if len(feeds) != 1:
        raise ValueError(f"{day}: expected one feed version, found {len(feeds)}")
    version = feeds[0]["feed_version"]
    published = datetime.fromisoformat(version.split(", ")[1])

    weekday = day.strftime("%A").lower()
    calendar = read(
        data_dir, "calendar", ["service_id", weekday],
        active + [("start_date", "<=", day_number), ("end_date", ">=", day_number)],
    )
    services = {row["service_id"] for row in calendar if row[weekday]}
    exceptions = read(
        data_dir, "calendar_dates", ["service_id", "exception_type"],
        active + [("date", "=", day_number)],
    )
    for exception in exceptions:
        service = exception["service_id"]
        if exception["exception_type"] == 1:
            services.add(service)
        elif exception["exception_type"] == 2:
            services.discard(service)

    trip_rows = read(
        data_dir, "trips", ["trip_id", "direction_id"],
        active + [("route_id", "=", ROUTE), ("service_id", "in", sorted(services))],
    )
    directions = {row["trip_id"]: row["direction_id"] for row in trip_rows}
    if not directions or len(directions) != len(trip_rows):
        raise ValueError(f"{day}: missing or duplicate scheduled trip IDs")

    stops = defaultdict(list)
    for row in read(
        data_dir, "stop_times",
        ["trip_id", "stop_id", "stop_sequence", "arrival_time", "departure_time", "drop_off_type"],
        active + [("trip_id", "in", sorted(directions))],
    ):
        stops[row["trip_id"]].append(row)
    if stops.keys() != directions.keys():
        raise ValueError(f"{day}: scheduled trips missing stop times")
    return version, published, directions, stops


def audit_day(data_dir, day, *, horizon_bounds=(60, 900)):
    version, published, directions, stops = schedule(data_dir, day)
    events = read(data_dir, day.strftime("%Y%m%d"), EVENT_COLUMNS, [("route_id", "=", ROUTE)])
    if any(event["service_date"] != day for event in events):
        raise ValueError(f"{day}: unexpected event service date")
    candidates = defaultdict(list)
    for event in events:
        key = tuple(event[field] for field in ("trip_id", "direction_id", "gtfs_stop_sequence", "stop_id"))
        candidates[key].append(event)

    counts = Counter(
        trips=len(stops), lamp_rows=len(events),
        **{f"null_{column}": sum(row[column] is None for row in events) for column in EVENT_COLUMNS},
    )
    counts["raw_id_differs"] = sum(
        row["trip_id_gtfs"] is not None and row["trip_id_gtfs"] != row["trip_id"] for row in events
    )
    counts["events_after_local_midnight"] = sum(
        row["gtfs_arrival_dt"] is not None and row["gtfs_arrival_dt"].astimezone(EASTERN).date() > day
        for row in events
    )
    labels = []
    comparisons = []
    early_arrivals = []
    for trip, trip_stops in sorted(stops.items()):
        ordered = sorted(trip_stops, key=lambda row: row["stop_sequence"])
        if len({row["stop_sequence"] for row in ordered}) != len(ordered):
            raise ValueError(f"{day}: duplicate GTFS stop sequence on trip {trip}")

        direction = directions[trip]
        for upstream, target in zip(ordered, ordered[1:]):
            counts["schedule_pairs"] += 1
            if target["drop_off_type"] == 1 or not upstream["departure_time"] or not target["arrival_time"]:
                counts["schedule_unusable"] += 1
                continue
            decision_at = scheduled_time(day, upstream["departure_time"])
            scheduled_at = scheduled_time(day, target["arrival_time"])
            if published > decision_at:
                raise ValueError(f"{day}: feed published after replay decision time")
            horizon = int((scheduled_at - decision_at).total_seconds())
            if not horizon_bounds[0] <= horizon <= horizon_bounds[1]:
                counts["outside_scheduled_horizon"] += 1
                continue

            counts["eligible"] += 1
            key = (trip, direction, target["stop_sequence"], target["stop_id"])
            rows = candidates[key]
            if not rows:
                counts["missing_stop_key"] += 1
                continue
            participants = {(row["vehicle_label"], row["tm_pullout_id"]) for row in rows}
            arrivals = {row["gtfs_arrival_dt"] for row in rows if row["gtfs_arrival_dt"] is not None}
            if len(participants) != 1 or len(arrivals) > 1:
                counts["ambiguous_stop_key"] += 1
                continue
            if not arrivals:
                counts["missing_raw_arrival"] += 1
                continue
            actual_at = next(iter(arrivals))
            if any(row["trip_id_gtfs"] != trip for row in rows if row["gtfs_arrival_dt"] is not None):
                counts["raw_trip_id_unverified"] += 1
                continue
            derived = {row["stop_arrival_dt"] for row in rows if row["stop_arrival_dt"] is not None}
            if len(derived) == 1:
                comparisons.append(abs((next(iter(derived)) - actual_at).total_seconds()))
            if actual_at <= decision_at:
                counts["already_arrived"] += 1
                early_arrivals.append({
                    "scheduled_eta_s": horizon,
                    "observed_eta_s": int((actual_at - decision_at).total_seconds()),
                })
                continue
            counts["matched"] += 1
            labels.append({
                "split": "train" if day <= TRAIN_END else "holdout",
                "service_date": day.isoformat(), "route_id": ROUTE, "trip_id": trip,
                "direction_id": direction, "upstream_stop_id": upstream["stop_id"],
                "target_stop_id": target["stop_id"], "target_stop_sequence": target["stop_sequence"],
                "prediction_at_utc": decision_at.isoformat(timespec="seconds"),
                "scheduled_arrival_utc": scheduled_at.isoformat(timespec="seconds"),
                "observed_arrival_utc": actual_at.isoformat(timespec="seconds"),
                "scheduled_eta_s": horizon,
                "observed_eta_s": int((actual_at - decision_at).total_seconds()),
                "feed_version": version,
            })

    outcomes = ("missing_stop_key", "ambiguous_stop_key", "missing_raw_arrival",
                "raw_trip_id_unverified", "already_arrived", "matched")
    if sum(counts[outcome] for outcome in outcomes) != counts["eligible"]:
        raise ValueError(f"{day}: outcomes do not reconcile to the eligible schedule")
    return counts, labels, comparisons, early_arrivals


def score(rows, adjustment):
    return {
        "n": len(rows),
        "schedule_mae_s": round(mean(abs(row["scheduled_eta_s"] - row["observed_eta_s"]) for row in rows), 2),
        "adjusted_mae_s": round(mean(
            abs(max(0, row["scheduled_eta_s"] + adjustment) - row["observed_eta_s"]) for row in rows
        ), 2),
    } if rows else {"n": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data_dir", type=Path, help="Directory containing the five archived GTFS and seven LAMP files")
    parser.add_argument("--matched-csv", type=Path, help="Optional path for all matched replay rows")
    args = parser.parse_args()

    daily = {}
    totals = Counter()
    labels = []
    comparable = []
    early_holdout = []
    for day in DAYS:
        counts, rows, differences, early_arrivals = audit_day(args.data_dir, day)
        daily[day.isoformat()] = dict(counts)
        totals.update(counts)
        labels.extend(rows)
        comparable.extend(differences)
        if day > TRAIN_END:
            early_holdout.extend(early_arrivals)

    train = [row for row in labels if row["split"] == "train"]
    holdout = [row for row in labels if row["split"] == "holdout"]
    if not train or not holdout:
        raise ValueError("Expected matched labels in both chronological windows")
    if max(row["observed_arrival_utc"] for row in train) >= min(row["prediction_at_utc"] for row in holdout):
        raise ValueError("Training labels overlap the first holdout prediction")
    adjustment = median(row["observed_eta_s"] - row["scheduled_eta_s"] for row in train)
    bands = {}
    for lower, upper in ((60, 179), (180, 359), (360, 900)):
        bands[f"{lower}-{upper}_seconds"] = score(
            [row for row in holdout if lower <= row["scheduled_eta_s"] <= upper], adjustment,
        )

    if args.matched_csv:
        with args.matched_csv.open("w", newline="") as output:
            writer = csv.DictWriter(output, fieldnames=list(labels[0]))
            writer.writeheader()
            writer.writerows(labels)
    print(json.dumps({
        "daily": daily,
        "total": dict(totals),
        "raw_vs_derived": {
            "n": len(comparable), "different": sum(delta != 0 for delta in comparable),
            "median_abs_s": median(comparable) if comparable else None,
            "over_60_s": sum(delta > 60 for delta in comparable),
        },
        "train_median_adjustment_s": adjustment,
        "train": score(train, adjustment),
        "holdout": score(holdout, adjustment),
        "holdout_arrival_time_sensitivity": score(holdout + early_holdout, adjustment),
        "holdout_horizon_bands": bands,
        "holdout_by_service_date": {
            day.isoformat(): score([row for row in holdout if row["service_date"] == day.isoformat()], adjustment)
            for day in DAYS if day > TRAIN_END
        },
    }, indent=2))


if __name__ == "__main__":
    main()
