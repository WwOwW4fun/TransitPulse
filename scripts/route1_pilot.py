"""Capture Route 1 progress and later stop arrivals to a local JSON Lines file."""

import argparse
from collections import Counter, defaultdict
from datetime import UTC, datetime
import json
from pathlib import Path
from statistics import median
import time
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen

API = "https://api-v3.mbta.com"
POSITIONS = "https://cdn.mbta.com/realtime/VehiclePositions_enhanced.json"
POLL_SECONDS = 15
FRESH_SECONDS = 45


def now():
    return datetime.now(UTC)


def utc(value):
    return datetime.fromisoformat(value).astimezone(UTC)


def fetch(url, **query):
    if query:
        url = f"{url}?{urlencode(query)}"
    with urlopen(url, timeout=10) as response:
        body = json.load(response)
        return body, now(), response.headers.get("Last-Modified")


def related(row, name):
    return (row["relationships"][name]["data"] or {}).get("id")


def next_stop(position, stops):
    sequence = position.get("current_stop_sequence")
    current = stops.get(sequence)
    if not current or related(current, "stop") != position.get("stop_id"):
        return None
    status = position.get("current_status")
    if status not in {"STOPPED_AT", "INCOMING_AT", "IN_TRANSIT_TO"}:
        return None
    first = sequence + (status == "STOPPED_AT")
    return next(
        (row for number, row in sorted(stops.items()) if number >= first
         and row["attributes"]["drop_off_type"] != 1 and row["attributes"]["arrival_time"]),
        None,
    )


def collect(minutes, path):
    started = now()
    deadline = time.monotonic() + minutes * 60
    schedules = {}
    predictions = {}
    arrivals = defaultdict(dict)
    counts = Counter()

    with path.open("x") as output:
        def record(kind, **fields):
            output.write(json.dumps({"kind": kind, **fields}, default=datetime.isoformat) + "\n")
            output.flush()

        record("run", started_at=started, route_id="1", poll_seconds=POLL_SECONDS,
               max_vehicle_age_seconds=FRESH_SECONDS, schedule_horizon_seconds=[60, 360])
        while time.monotonic() < deadline:
            tick = time.monotonic()
            try:
                feed, receipt, _ = fetch(POSITIONS)
                stop_feed, event_receipt, _ = fetch(
                    f"{API}/stop_events", **{"filter[route]": "1", "page[limit]": 100},
                )
            except (URLError, TimeoutError) as error:
                counts["poll_errors"] += 1
                record("poll_error", received_at=now(), error=str(error))
                time.sleep(min(60, max(0, deadline - time.monotonic())))
                continue

            counts["polls"] += 1
            if (stop_feed.get("links") or {}).get("next"):
                counts["incomplete_stop_event_polls"] += 1
                record("stop_events_incomplete", received_at=event_receipt,
                       rows_received=len(stop_feed["data"]))
            for row in stop_feed["data"]:
                fields = row["attributes"]
                if not fields["arrived"] or fields["revenue"] != "REVENUE":
                    continue
                key = (fields["start_date"], related(row, "trip"), fields["direction_id"],
                       fields["stop_sequence"], related(row, "stop"), related(row, "vehicle"))
                arrived = utc(fields["arrived"])
                if arrived not in arrivals[key]:
                    arrivals[key][arrived] = event_receipt
                    record("arrival", key=key, source_arrived_at=arrived, received_at=event_receipt)

            vehicles = [entry["vehicle"] for entry in feed["entity"]
                        if entry.get("vehicle", {}).get("trip", {}).get("route_id") == "1"]
            unscheduled = defaultdict(set)
            for position in vehicles:
                trip = position["trip"]
                if trip.get("start_date") and trip.get("trip_id") and trip["revenue"]:
                    day = datetime.strptime(trip["start_date"], "%Y%m%d").date().isoformat()
                    if (day, trip["trip_id"]) not in schedules:
                        unscheduled[day].add(trip["trip_id"])

            for day, trips in unscheduled.items():
                try:
                    response, schedule_receipt, version = fetch(
                        f"{API}/schedules",
                        **{"filter[date]": day, "filter[trip]": ",".join(sorted(trips)), "page[limit]": 500},
                    )
                except (URLError, TimeoutError) as error:
                    counts["schedule_errors"] += 1
                    record("schedule_error", received_at=now(), error=str(error))
                    continue
                if (response.get("links") or {}).get("next"):
                    counts["incomplete_schedule_responses"] += 1
                    record("schedule_incomplete", received_at=schedule_receipt,
                           service_date=day, rows_received=len(response["data"]))
                    continue
                by_trip = defaultdict(dict)
                for row in response["data"]:
                    by_trip[related(row, "trip")][row["attributes"]["stop_sequence"]] = row
                for trip_id in trips:
                    if trip_id in by_trip:
                        schedules[(day, trip_id)] = (schedule_receipt, by_trip[trip_id])
                record("schedule", received_at=schedule_receipt, last_modified=version,
                       service_date=day, rows=response["data"])

            for position in vehicles:
                trip = position["trip"]
                counts["vehicle_observations"] += 1
                source_time = datetime.fromtimestamp(position["timestamp"], UTC) if position.get("timestamp") else None
                record("vehicle", received_at=receipt, observed_at=source_time, position=position)
                if not trip.get("revenue") or not trip.get("start_date") or not trip.get("trip_id"):
                    counts["unusable_trip"] += 1
                    continue
                day = datetime.strptime(trip["start_date"], "%Y%m%d").date().isoformat()
                cached = schedules.get((day, trip["trip_id"]))
                decision = now()
                if source_time is None or not 0 <= (decision - source_time).total_seconds() <= FRESH_SECONDS:
                    counts["stale_or_missing_position"] += 1
                    continue
                if cached is None:
                    counts["missing_schedule"] += 1
                    continue
                schedule_receipt, stops = cached
                target = next_stop(position, stops)
                if not target or target["attributes"]["direction_id"] != trip.get("direction_id"):
                    counts["unusable_progress"] += 1
                    continue
                attrs = target["attributes"]
                scheduled_arrival = utc(attrs["arrival_time"])
                horizon = (scheduled_arrival - decision).total_seconds()
                key = (day, trip["trip_id"], attrs["direction_id"], attrs["stop_sequence"],
                       related(target, "stop"), position["vehicle"]["id"])
                if key in predictions:
                    continue
                if not 60 <= horizon <= 360:
                    counts["outside_horizon"] += 1
                    continue
                if arrivals[key]:
                    counts["arrival_already_seen"] += 1
                    continue
                predictions[key] = decision
                record("prediction", key=key, predicted_at=decision, scheduled_arrival=scheduled_arrival,
                       scheduled_eta_seconds=horizon, schedule_received_at=schedule_receipt,
                       vehicle_received_at=receipt, vehicle_observed_at=source_time,
                       vehicle_status=position["current_status"],
                       vehicle_stop_sequence=position["current_stop_sequence"])

            remaining = min(deadline, tick + POLL_SECONDS) - time.monotonic()
            if remaining > 0:
                time.sleep(remaining)

        lags = []
        for key, decision in predictions.items():
            observed = arrivals[key]
            if len(observed) > 1:
                outcome = "ambiguous"
            elif not observed:
                outcome = "pending"
            else:
                arrived, first_seen = next(iter(observed.items()))
                outcome = "matched" if decision < arrived <= first_seen else "unusable_event_time"
                if outcome == "matched":
                    lags.append((first_seen - arrived).total_seconds())
                record("outcome", key=key, status=outcome, predicted_at=decision,
                       source_arrived_at=arrived, first_seen_at=first_seen)
                counts[outcome] += 1
                continue
            record("outcome", key=key, status=outcome, predicted_at=decision)
            counts[outcome] += 1

        summary = {
            "started_at": started.isoformat(), "ended_at": now().isoformat(),
            "predictions": len(predictions), "unique_arrival_keys": sum(bool(rows) for rows in arrivals.values()),
            "counts": dict(counts), "matched_receipt_lag_median_s": median(lags) if lags else None,
        }
        record("summary", **summary)
        print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--minutes", type=float, default=8)
    args = parser.parse_args()
    if args.minutes <= 0:
        parser.error("--minutes must be positive")
    collect(args.minutes, args.output)
