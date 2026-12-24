"""Serve recorded Route 1 timetable decisions on localhost."""
import argparse
from datetime import datetime
import json
import subprocess
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

from scripts.replay_pilot import PSQL
from scripts.validation_api import audit, reliability
from transitpulse.timetable import timetable_features

SELECT_DECISIONS = """
SELECT p.target, p.predicted_at, p.scheduled_arrival, p.version, p.source, p.record_number,
       e.body->>'schedule_received_at' AS schedule_received_at,
       e.body->>'vehicle_received_at' AS vehicle_received_at,
       e.body->>'vehicle_observed_at' AS vehicle_observed_at,
       e.body->'scheduled_eta_seconds' AS predicted_eta_seconds,
       extract(epoch FROM p.predicted_at - (e.body->>'vehicle_observed_at')::timestamptz)
           AS input_freshness_seconds
FROM transitpulse.predictions p JOIN transitpulse.evidence e USING (source, record_number)
"""


def query(sql, **params):
    args = [*PSQL, "-qAt"]
    for name, value in params.items():
        args.extend(["-v", f"{name}={value}"])
    result = subprocess.run(args, input=f"BEGIN READ ONLY;\nSELECT row_to_json(r) FROM ({sql}) r;\nCOMMIT;\n",
                            capture_output=True, text=True, check=True, timeout=8)
    return [json.loads(line) for line in result.stdout.splitlines()]


def respond(path, params):
    if path == "/metrics/reliability":
        return reliability(params, query)
    if path.startswith("/predictions/") and path.endswith("/audit"):
        return audit(path[len("/predictions/"):-len("/audit")], query)
    if path == "/replay/decisions":
        rows = query("""
            SELECT p.target, p.predicted_at, p.source || ':' || p.record_number AS id,
                   o.body->'position'->'position' AS position
            FROM transitpulse.predictions p JOIN transitpulse.evidence e USING(source,record_number)
            LEFT JOIN transitpulse.evidence o ON o.source=p.source AND o.body->>'kind'='vehicle'
                AND o.body->>'received_at'=e.body->>'vehicle_received_at'
                AND o.body->'position'->'vehicle'->>'id'=p.target->>5
            ORDER BY p.predicted_at DESC,p.record_number DESC""")
        return 200, {"decisions": rows}
    if path == "/health":
        return 200, {"status": "ok"}
    if path == "/ready":
        rows = query("SELECT EXISTS (SELECT FROM transitpulse.predictions) AS ready")
        return (200 if rows[0]["ready"] else 503), rows[0]
    if path == "/routes":
        return 200, {"routes": [{"route_id": "1"}]}
    if path not in {"/routes/1/stops", "/vehicles", "/eta"}:
        return 404, {"status": "unknown_endpoint"}
    if path != "/routes/1/stops" and params.get("route_id") != "1":
        return 400, {"status": "route_id_must_be_1"}
    if path == "/routes/1/stops":
        return 200, {"stops": query("SELECT DISTINCT target->>4 AS stop_id, target->2 AS direction_id "
                                    "FROM transitpulse.predictions ORDER BY 2, 1")}
    if path == "/vehicles":
        return 200, {"vehicles": query("SELECT DISTINCT target->>0 AS service_date, target->>1 AS trip_id, "
                                       "target->>5 AS vehicle_id FROM transitpulse.predictions ORDER BY 1,2,3")}
    if not params.get("trip_id") or not params.get("stop_id"):
        return 400, {"status": "trip_id_and_stop_id_required"}
    filters = ["target->>1 = :'trip_id'", "target->>4 = :'stop_id'"]
    values = {name: params[name] for name in ("trip_id", "stop_id")}
    for name, index in (("service_date", 0), ("direction_id", 2), ("stop_sequence", 3), ("vehicle_id", 5)):
        if name in params:
            filters.append(f"target->>{index} = :'{name}'")
            values[name] = params[name]
    if "prediction_id" in params:
        filters.append("p.source || ':' || p.record_number = :'prediction_id'")
        values["prediction_id"] = params["prediction_id"]
    sql = SELECT_DECISIONS + " WHERE " + " AND ".join(filters)
    rows = query("SELECT DISTINCT ON (target) * FROM (" + sql +
                 ") decisions ORDER BY target, predicted_at DESC LIMIT 2", **values)
    if not rows:
        return 404, {"status": "no_recorded_prediction"}
    if len(rows) > 1:
        return 409, {"status": "ambiguous_target"}
    row = rows[0]
    age = row["input_freshness_seconds"]
    if age is None or not 0 <= age <= 45 or row["predicted_eta_seconds"] is None:
        return 200, {"status": "unavailable"}
    day, trip, direction, sequence, stop, vehicle = row.pop("target")
    try:
        decision = datetime.fromisoformat(row["predicted_at"])
        schedule_seen = datetime.fromisoformat(row["schedule_received_at"])
        vehicle_seen = datetime.fromisoformat(row["vehicle_received_at"])
        observed = datetime.fromisoformat(row["vehicle_observed_at"])
        # Receipt establishes the timetable was available by this instant.
        features = timetable_features(decision, datetime.fromisoformat(row["scheduled_arrival"]),
                                      schedule_seen, sequence, direction)
        if not observed <= vehicle_seen <= decision or features[0] != row["predicted_eta_seconds"]:
            return 200, {"status": "unavailable"}
    except (TypeError, ValueError):
        return 200, {"status": "unavailable"}
    source, number = row.pop("source"), row.pop("record_number")
    return 200, dict(row, status="prediction_available", route_id="1", trip_id=trip,
                     service_date=day, direction_id=direction, stop_sequence=sequence,
                     stop_id=stop, vehicle_id=vehicle, prediction_id=f"{source}:{number}")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            url = urlsplit(self.path)
            args = parse_qs(url.query, keep_blank_values=True, max_num_fields=12)
            if any(len(v) != 1 or "\x00" in v[0] for v in args.values()):
                raise ValueError("invalid query")
            status, body = respond(url.path, {k: v[0] for k, v in args.items()})
        except ValueError:
            status, body = 400, {"status": "invalid_query"}
        except (subprocess.SubprocessError, OSError):
            status, body = 503, {"status": "database_unavailable"}
        payload = json.dumps(dict(body, mode="replay", prediction_source="timetable")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    with HTTPServer(("127.0.0.1", parser.parse_args().port), Handler) as server:
        server.serve_forever()
