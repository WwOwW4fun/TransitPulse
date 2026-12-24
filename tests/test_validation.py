import unittest
from scripts.validation_api import alert


class AlertTest(unittest.TestCase):
    def test_minimum_trips_and_threshold(self):
        self.assertEqual(alert(0, None), "insufficient_trips")
        self.assertEqual(alert(9, 211), "insufficient_trips")
        self.assertEqual(alert(10, 210), "ok")
        self.assertEqual(alert(10, 210.01), "high_mae")
