from datetime import UTC, datetime, timedelta
import unittest

from transitpulse.timetable import timetable_features


class TimetableFeaturesTest(unittest.TestCase):
    decision = datetime(2026, 12, 7, 4, 30, tzinfo=UTC)
    published = decision - timedelta(days=1)

    def test_local_time_and_inclusive_horizon(self):
        for seconds in (60, 360):
            with self.subTest(seconds=seconds):
                result = timetable_features(
                    self.decision, self.decision + timedelta(seconds=seconds),
                    self.published, 15, 1,
                )
                self.assertEqual(result, (seconds, 15, 1, 23 * 60 + 30, 1))

    def test_future_timetable_and_out_of_band_horizon(self):
        with self.assertRaisesRegex(ValueError, "published after"):
            timetable_features(
                self.decision, self.decision + timedelta(minutes=2),
                self.decision + timedelta(seconds=1), 15, 1,
            )
        for seconds in (59, 361):
            with self.subTest(seconds=seconds), self.assertRaisesRegex(ValueError, "outside"):
                timetable_features(
                    self.decision, self.decision + timedelta(seconds=seconds),
                    self.published, 15, 1,
                )
