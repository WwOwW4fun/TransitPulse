from contextlib import redirect_stdout
from datetime import UTC, datetime, timedelta
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import route1_pilot


class Route1PilotTest(unittest.TestCase):
    def test_delayed_arrival_outcomes(self):
        decision = datetime(2026, 12, 11, 13, tzinfo=UTC)
        first_seen = decision + timedelta(seconds=15)
        last_seen = decision + timedelta(seconds=30)

        def relationships(vehicle="bus"):
            return {
                name: {"data": {"id": identifier}}
                for name, identifier in (("trip", "trip"), ("stop", "stop"), ("vehicle", vehicle))
            }

        def arrival(seconds, vehicle="bus"):
            return {
                "attributes": {
                    "start_date": "2026-12-11", "direction_id": 0, "stop_sequence": 1,
                    "arrived": (decision + timedelta(seconds=seconds)).isoformat(),
                    "revenue": "REVENUE",
                },
                "relationships": relationships(vehicle),
            }

        position = {
            "timestamp": decision.timestamp(), "vehicle": {"id": "bus"},
            "current_stop_sequence": 1, "stop_id": "stop", "current_status": "IN_TRANSIT_TO",
            "trip": {
                "route_id": "1", "trip_id": "trip", "start_date": "20261211",
                "revenue": True, "direction_id": 0,
            },
        }
        schedule = {
            "attributes": {
                "stop_sequence": 1, "direction_id": 0, "drop_off_type": 0,
                "arrival_time": (decision + timedelta(minutes=2)).isoformat(),
            },
            "relationships": relationships(),
        }
        cases = [
            ("duplicate", [arrival(10)], [arrival(10)], "matched", 1),
            ("conflict", [arrival(10)], [arrival(12)], "ambiguous", 2),
            ("already arrived", [arrival(-1)], [], "unusable_event_time", 1),
            ("event after receipt", [arrival(20)], [], "unusable_event_time", 1),
            ("different vehicle", [arrival(10, "other-bus")], [], "pending", 1),
        ]
        for name, first_events, last_events, status, unique_arrivals in cases:
            with self.subTest(name=name), TemporaryDirectory() as directory:
                path = Path(directory) / "pilot.jsonl"
                feeds = [
                    ({"entity": [{"vehicle": position}]}, decision, None),
                    ({"data": []}, decision, None),
                    ({"data": [schedule]}, decision, None),
                    ({"entity": []}, first_seen, None),
                    ({"data": first_events}, first_seen, None),
                    ({"entity": []}, last_seen, None),
                    ({"data": last_events}, last_seen, None),
                ]
                with (
                    patch.object(route1_pilot, "now", side_effect=[decision, decision, last_seen]),
                    patch.object(route1_pilot.time, "monotonic",
                                 side_effect=[0, 0, 0, 0, 15, 15, 15, 30, 30, 30, 45]),
                    patch.object(route1_pilot.time, "sleep"),
                    patch.object(route1_pilot, "fetch", side_effect=feeds),
                    redirect_stdout(StringIO()),
                ):
                    route1_pilot.collect(0.75, path)
                records = [json.loads(line) for line in path.read_text().splitlines()]

                prediction, = [row for row in records if row["kind"] == "prediction"]
                outcome, = [row for row in records if row["kind"] == "outcome"]
                self.assertEqual(outcome["key"], prediction["key"])
                self.assertEqual(outcome["status"], status)
                self.assertEqual(sum(row["kind"] == "arrival" for row in records), unique_arrivals)
                self.assertEqual(records[-1]["counts"][status], 1)
                if status == "matched":
                    self.assertEqual(outcome["first_seen_at"], first_seen.isoformat())
                    self.assertEqual(records[-1]["matched_receipt_lag_median_s"], 5)
                else:
                    self.assertIsNone(records[-1]["matched_receipt_lag_median_s"])

    def test_incomplete_feeds_are_logged_and_schedule_is_retried(self):
        receipt = datetime(2026, 12, 11, 13, tzinfo=UTC)
        position = {
            "timestamp": receipt.timestamp(),
            "trip": {"route_id": "1", "trip_id": "trip", "start_date": "20261211", "revenue": True},
        }
        vehicles = {"entity": [{"vehicle": position}]}
        partial = {"data": [], "links": {"next": "/next-page"}}
        schedule = {
            "attributes": {"stop_sequence": 1},
            "relationships": {"trip": {"data": {"id": "trip"}}},
        }
        partial_schedule = {**partial, "data": [schedule]}
        feeds = [
            vehicles, partial, partial_schedule,
            vehicles, {"data": []}, {"data": [schedule]},
        ]
        with TemporaryDirectory() as directory:
            path = Path(directory) / "pilot.jsonl"
            with (
                patch.object(route1_pilot, "now", return_value=receipt),
                patch.object(route1_pilot.time, "monotonic", side_effect=[0, 0, 0, 0, 15, 15, 15, 30]),
                patch.object(route1_pilot.time, "sleep"),
                patch.object(route1_pilot, "fetch",
                             side_effect=[(feed, receipt, None) for feed in feeds]) as fetch,
                redirect_stdout(StringIO()),
            ):
                route1_pilot.collect(0.5, path)
            records = [json.loads(line) for line in path.read_text().splitlines()]

        self.assertEqual(fetch.call_count, 6)
        self.assertEqual(fetch.call_args_list[2], fetch.call_args_list[5])
        self.assertEqual(
            [record["kind"] for record in records],
            ["run", "stop_events_incomplete", "schedule_incomplete", "vehicle",
             "schedule", "vehicle", "summary"],
        )
        counts = records[-1]["counts"]
        self.assertEqual(counts["incomplete_stop_event_polls"], 1)
        self.assertEqual(counts["incomplete_schedule_responses"], 1)
        self.assertEqual(counts["missing_schedule"], 1)
        self.assertEqual(counts["polls"], 2)

    def test_poll_timeout_backs_off_then_recovers(self):
        receipt = datetime(2026, 12, 11, 13, tzinfo=UTC)
        responses = [TimeoutError(), ({"entity": []}, receipt, None), ({"data": []}, receipt, None)]
        with TemporaryDirectory() as directory:
            path = Path(directory) / "pilot.jsonl"
            with (
                patch.object(route1_pilot.time, "monotonic", side_effect=[0, 0, 0, 0, 60, 60, 60, 75]),
                patch.object(route1_pilot.time, "sleep") as sleep,
                patch.object(route1_pilot, "fetch", side_effect=responses),
                redirect_stdout(StringIO()),
            ):
                route1_pilot.collect(1.25, path)
            summary = json.loads(path.read_text().splitlines()[-1])
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [60, 15])
        self.assertEqual(summary["counts"], {"poll_errors": 1, "polls": 1})
