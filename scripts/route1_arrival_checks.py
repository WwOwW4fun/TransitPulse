"""Follow an active bounded Route 1 pilot and check each target at +5 and +10 minutes."""
import argparse
from datetime import timedelta
from http.client import IncompleteRead
import json
from pathlib import Path
import time
from urllib.error import URLError

from scripts.route1_pilot import API, fetch, now, related, utc


def check(key, predicted_at, scheduled, minutes):
    due = scheduled + timedelta(minutes=minutes)
    started = now()
    result = dict(kind="arrival_check", key=key, predicted_at=predicted_at,
                  minutes=minutes, due_at=due.isoformat(), started_at=started.isoformat())
    if (started - due).total_seconds() >= 15:
        return dict(result, status="missed_window", arrivals=[])
    try:
        feed, receipt, _ = fetch(f"{API}/stop_events", **{
            "filter[route]": "1", "filter[trip]": key[1], "page[limit]": 100})
    except (URLError, TimeoutError, IncompleteRead, json.JSONDecodeError) as error:
        return dict(result, status="request_error", error=str(error), arrivals=[])
    arrivals = []
    for row in feed["data"]:
        a = row["attributes"]
        identity = [a["start_date"], related(row, "trip"), a["direction_id"],
                    a["stop_sequence"], related(row, "stop"), related(row, "vehicle")]
        if identity == key and a["revenue"] == "REVENUE" and a["arrived"]:
            arrivals.append(a["arrived"])
    return dict(result, status="incomplete" if (feed.get("links") or {}).get("next") else "complete",
                received_at=receipt.isoformat(), arrivals=sorted(set(arrivals)))


def follow(path, output):
    pending = {}
    complete = False
    last_record = time.monotonic()
    with path.open() as source, output.open("x") as evidence:
        while True:
            while True:
                offset = source.tell()
                line = source.readline()
                if not line.endswith("\n"):
                    source.seek(offset)
                    break
                last_record = time.monotonic()
                row = json.loads(line)
                if row["kind"] == "prediction":
                    scheduled = utc(row["scheduled_arrival"])
                    for minutes in (5, 10):
                        pending[(tuple(row["key"]), row["predicted_at"], minutes)] = scheduled
                elif row["kind"] == "summary":
                    complete = True
            for identity, scheduled in list(pending.items()):
                key, decision, minutes = identity
                if now() >= scheduled + timedelta(minutes=minutes):
                    result = check(list(key), decision, scheduled, minutes)
                    evidence.write(json.dumps(result) + "\n")
                    evidence.flush()
                    del pending[identity]
            if complete and not pending:
                return
            if not complete and not pending and time.monotonic() - last_record > 120:
                raise RuntimeError("Capture stopped updating before its summary")
            time.sleep(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    follow(args.capture, args.output)
