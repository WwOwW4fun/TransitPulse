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

from scripts import replay_pilot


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
                            scheduled_arrival=stamp(120)) for offset in (0, 15)]
        with TemporaryDirectory() as directory, patch.object(replay_pilot, "PSQL", client):
            capture = Path(directory) / "synthetic.jsonl"
            capture.write_text("".join(json.dumps(r) + "\n" for r in predictions))
            replay_pilot.replay([capture])
            latest = "SELECT status FROM transitpulse.latest_evaluations ORDER BY predicted_at"
            self.assertEqual(query(latest), "pending\npending")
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
