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
