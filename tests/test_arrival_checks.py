from datetime import UTC, datetime, timedelta
import unittest
from unittest.mock import patch

from scripts import route1_arrival_checks as checks


class ArrivalCheckTest(unittest.TestCase):
    key = ["2026-12-22", "trip", 0, 2, "stop", "bus"]
    scheduled = datetime(2026, 12, 22, 12, tzinfo=UTC)

    def test_exact_key_filter_preserves_partial_evidence(self):
        observed = self.scheduled + timedelta(minutes=5)
        attrs = dict(start_date=self.key[0], direction_id=0, stop_sequence=2,
                     arrived=self.scheduled.isoformat(), revenue="REVENUE")

        def event(vehicle):
            ids = dict(trip="trip", stop="stop", vehicle=vehicle)
            return dict(attributes=attrs, relationships={
                k: {"data": {"id": v}} for k, v in ids.items()})

        with patch.object(checks, "now", return_value=observed), patch.object(
            checks, "fetch", return_value=(
                {"links": {"next": "/next"}, "data": [event("bus"), event("other")]},
                observed, None),
        ) as fetch:
            result = checks.check(self.key, self.scheduled.isoformat(), self.scheduled, 5)
        fetch.assert_called_once()
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["arrivals"], [self.scheduled.isoformat()])

    def test_missed_checkpoint_is_recorded(self):
        with patch.object(checks, "now", return_value=self.scheduled + timedelta(minutes=11)), patch.object(
            checks, "fetch"
        ) as fetch:
            result = checks.check(self.key, self.scheduled.isoformat(), self.scheduled, 10)
        fetch.assert_not_called()
        self.assertEqual(result["status"], "missed_window")
