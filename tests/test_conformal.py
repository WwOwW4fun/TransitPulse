from dataclasses import asdict
import json
import unittest

from transitpulse.conformal import SplitConformal


class SplitConformalTest(unittest.TestCase):
    def test_uses_order_statistic_with_ties(self):
        calibrator = SplitConformal.fit((0, actual) for actual in [9, 3, 1, 0, 5, 2, 5, 4, 5])
        self.assertEqual(calibrator.radius_seconds, 5)

    def test_rejects_out_of_range_rank(self):
        for count in range(4):
            with self.subTest(count=count), self.assertRaises(ValueError):
                SplitConformal.fit([(0, 0)] * count)
        self.assertEqual(SplitConformal.fit([(0, 0)] * 3 + [(2, 5)]).radius_seconds, 3)

    def test_clips_point_before_scoring_and_orders_bounds(self):
        calibrator = SplitConformal.fit([(-10, 3)] * 4)
        self.assertEqual(calibrator.interval(-4), (0, 0, 3))
        self.assertEqual(calibrator.interval(2), (2, 0, 5))
        self.assertEqual(calibrator.interval(7), (7, 4, 10))

    def test_rejects_missing_and_nonfinite_inputs(self):
        for value in (None, float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    SplitConformal.fit([(value, 1)] * 4)
                with self.assertRaises(ValueError):
                    SplitConformal.fit([(1, value)] * 4)
                with self.assertRaises(ValueError):
                    SplitConformal(1).interval(value)

    def test_rejects_negative_arrival_and_invalid_serialized_radius(self):
        with self.assertRaises(ValueError):
            SplitConformal.fit([(0, -1)] * 4)
        for radius in (-1, float("inf"), None):
            with self.subTest(radius=radius), self.assertRaises(ValueError):
                SplitConformal(radius_seconds=radius)

    def test_round_trips_json(self):
        calibrator = SplitConformal.fit([(2, 3.5)] * 4)
        restored = SplitConformal(**json.loads(json.dumps(asdict(calibrator), allow_nan=False)))
        self.assertEqual(restored.interval(3), calibrator.interval(3))
