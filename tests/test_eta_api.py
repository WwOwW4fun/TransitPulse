import unittest
from unittest.mock import patch

from scripts.eta_api import respond


class ReplayEtaTest(unittest.TestCase):
    params = {"route_id": "1", "trip_id": "trip", "stop_id": "stop"}

    @patch("scripts.eta_api.query", return_value=[{}, {}])
    def test_ambiguous_target_has_no_eta(self, _query):
        self.assertEqual(respond("/eta", self.params), (409, {"status": "ambiguous_target"}))

    @patch("scripts.eta_api.query", return_value=[{"input_freshness_seconds": 46}])
    def test_stale_at_decision_has_no_eta(self, _query):
        self.assertEqual(respond("/eta", self.params), (200, {"status": "unavailable"}))

    def test_invalid_recorded_evidence_suppresses_eta(self):
        stamp = "2026-12-14T12:00:00+00:00"
        record = dict(target=["2026-12-14", "trip", 0, 1, "stop", "bus"], predicted_at=stamp,
                      scheduled_arrival="2026-12-14T12:02:00+00:00", schedule_received_at=stamp,
                      vehicle_observed_at=stamp, vehicle_received_at=stamp,
                      input_freshness_seconds=0, predicted_eta_seconds=120)
        for change in ({"schedule_received_at": None}, {"schedule_received_at": record["scheduled_arrival"]},
                       {"vehicle_received_at": record["scheduled_arrival"]}, {"predicted_eta_seconds": 130}):
            with self.subTest(change=change), patch("scripts.eta_api.query", return_value=[record | change]):
                self.assertEqual(respond("/eta", self.params), (200, {"status": "unavailable"}))
