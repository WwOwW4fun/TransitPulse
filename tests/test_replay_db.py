"""Run the opt-in PostgreSQL replay test against a running local Compose db."""
from datetime import UTC, datetime, timedelta
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from scripts import eta_api, replay_pilot


@unittest.skipUnless(os.environ.get("TRANSITPULSE_DB_TEST") == "1", "requires local PostgreSQL")
class DatabaseReplayTest(unittest.TestCase):
    def test_repeated_decisions_and_late_conflict(self):
        db = "fixture_" + uuid4().hex
        admin = replay_pilot.PSQL
        subprocess.run([*admin, "-c", f"CREATE DATABASE {db}"], check=True)
        self.addCleanup(subprocess.run, [*admin, "-c", f"DROP DATABASE {db}"], check=True)
        client = [*admin[:-1], db]

        def query(sql):
            return subprocess.check_output([*client, "-Atc", sql], text=True).strip()

        epoch = datetime(2026, 12, 1, 12, tzinfo=UTC)

        def stamp(seconds):
            return (epoch + timedelta(seconds=seconds)).isoformat()

        key = ["2026-12-01", "fixture-trip", 0, 3, "fixture-stop", "fixture-bus"]
        predictions = [dict(kind="prediction", key=key, predicted_at=stamp(offset),
                            scheduled_arrival=stamp(120), scheduled_eta_seconds=120-offset,
                            vehicle_observed_at=stamp(-5), vehicle_received_at=stamp(-2),
                            schedule_received_at=stamp(-1)) for offset in (0, 15)]
        with TemporaryDirectory() as directory, patch.object(replay_pilot, "PSQL", client):
            capture = Path(directory) / "synthetic.jsonl"
            capture.write_text("".join(json.dumps(r) + "\n" for r in predictions))
            replay_pilot.replay([capture])
            with patch.object(eta_api, "PSQL", client):
                code, result = eta_api.respond("/eta", dict(route_id="1", trip_id=key[1], stop_id=key[4]))
                self.assertEqual(code, 200)
                self.assertEqual(result["prediction_id"], "synthetic.jsonl:2")
                self.assertEqual(result["predicted_eta_seconds"], 105)
            latest = "SELECT status FROM transitpulse.latest_evaluations ORDER BY predicted_at"
            self.assertEqual(query(latest), "pending\npending")
            with patch.object(eta_api, "PSQL", client):
                code, eta = eta_api.respond("/eta", {"route_id": "1", "trip_id": key[1], "stop_id": key[4]})
                self.assertEqual(code, 200)
                self.assertEqual(eta["prediction_id"], "synthetic.jsonl:2")
                self.assertEqual(eta["predicted_eta_seconds"], predictions[1]["scheduled_eta_seconds"])
                self.assertEqual(eta["version"], "route1-timetable-v1")
                self.assertEqual(query("SELECT count(*) FROM transitpulse.predictions"), "2")
            checks = Path(directory) / "synthetic-checks.jsonl"

            def checkpoint(arrived, receipt):
                return json.dumps(dict(kind="arrival_check", key=key, status="complete",
                                       arrivals=[stamp(arrived)], received_at=stamp(receipt))) + "\n"

            checks.write_text(checkpoint(50, 300))
            replay_pilot.replay([checks])
            self.assertEqual(query(latest), "matched\nmatched")
            checks.write_text(checkpoint(50, 300) + checkpoint(53, 600))
            for _ in range(2):
                replay_pilot.replay([checks, capture])
            self.assertEqual(query(latest), "ambiguous\nambiguous")
            self.assertEqual(query("SELECT count(*) FROM transitpulse.evaluation_history"), "6")
            self.assertEqual(query("SELECT count(*) FROM transitpulse.evidence"), "4")
            checks.write_text(checkpoint(50, 333))
            with self.assertRaises(subprocess.CalledProcessError):
                replay_pilot.replay([checks])
            self.assertEqual(query(latest), "ambiguous\nambiguous")

            # Import an earlier pending decision after its evidence has been loaded.
            # UTC 05:01 is after local midnight on the following calendar day.
            midnight = dict(predictions[0], predicted_at="2026-12-02T05:01:00+00:00",
                            scheduled_arrival="2026-12-02T05:03:00+00:00")
            new_key = [*key[:3], 4, "next-stop", key[-1]]
            midnight["key"] = new_key
            after = dict(kind="arrival", key=new_key,
                         source_arrived_at="2026-12-02T05:02:00+00:00",
                         received_at="2026-12-02T05:02:15+00:00")
            arrivals = Path(directory) / "out-of-order.jsonl"
            arrivals.write_text(json.dumps(after) + "\n")
            replay_pilot.replay([arrivals])
            later = Path(directory) / "after-midnight.jsonl"
            later.write_text(json.dumps(midnight) + "\n")
            replay_pilot.replay([later])
            with patch.object(eta_api, "PSQL", client):
                def metrics(timestamp):
                    return eta_api.respond("/metrics/reliability", {
                        "route_id": "1", "window": "1d", "as_of": timestamp})[1]
                self.assertEqual(metrics(midnight["predicted_at"])["statuses"]["pending"], 1)
                self.assertEqual(metrics(after["received_at"])["mae_seconds"], 60)
                code, evidence = eta_api.respond("/predictions/after-midnight.jsonl:1/audit", {})
                self.assertEqual(code, 200)
                self.assertEqual(evidence["arrival_evidence"][0]["source"], arrivals.name)
                self.assertEqual([r["status"] for r in evidence["history"]], ["pending", "matched"])
