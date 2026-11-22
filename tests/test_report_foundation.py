"""Synthetic acceptance cases for settings and the agreed gap calculation."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest

from tools.report_gaps import analyze_gaps
from tools.report_settings import ReportSettings, load_settings


class SettingsTests(unittest.TestCase):
    def load(self, text):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text(text, encoding="utf-8")
            return load_settings(path)

    def test_valid_settings(self):
        result = self.load('{"schema_version":1,"gap_thresholds_seconds":[15,30.5,60]}')
        self.assertEqual(result.gap_thresholds_seconds, (15, 30.5, 60))

    def test_invalid_thresholds(self):
        for thresholds in [[], [0], [-1], [True], ["30"], [30, 30], [60, 30],
                           [float("nan")], [float("inf")]]:
            with self.subTest(thresholds=thresholds), self.assertRaises(ValueError):
                self.load(json.dumps({"schema_version": 1, "gap_thresholds_seconds": thresholds}))

    def test_invalid_schema_or_keys(self):
        for text in ['[]', '{}', '{"schema_version":true,"gap_thresholds_seconds":[30]}',
                     '{"schema_version":2,"gap_thresholds_seconds":[30]}',
                     '{"schema_version":1,"gap_threshold_seconds":[30]}',
                     '{"schema_version":1,"schema_version":1,"gap_thresholds_seconds":[30]}']:
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.load(text)


class GapTests(unittest.TestCase):
    settings = ReportSettings(1, (30,))
    origin = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def times(self, offsets):
        return [self.origin+timedelta(seconds=value) if value is not None else None
                for value in offsets]

    def test_agreed_ten_minute_example_counts_entire_long_interval(self):
        # One 180-second interval, followed by fourteen intervals of 30 seconds.
        offsets = [0, *range(180, 601, 30)]
        result = analyze_gaps(self.times(offsets), self.settings)
        metric = result["threshold_metrics"][0]
        self.assertEqual(result["recording_span_seconds"], 600)
        self.assertEqual(metric["interval_count"], 1)
        self.assertEqual(metric["long_interval_seconds"], 180)
        self.assertEqual(metric["long_interval_time_percentage"], 30)
        self.assertEqual(metric["intervals"][0]["end_data_row"], 2)

    def test_multiple_thresholds_and_strict_boundary(self):
        result = analyze_gaps(self.times([0, 30, 90]), ReportSettings(1, (30, 60)))
        self.assertEqual(result["threshold_metrics"][0]["long_interval_seconds"], 60)
        self.assertEqual(result["threshold_metrics"][1]["long_interval_time_percentage"], 0)

    def test_missing_timestamp_is_not_bridged_and_withholds_percentage(self):
        result = analyze_gaps(self.times([0, None, 120, 180]), self.settings)
        metric = result["threshold_metrics"][0]
        self.assertEqual(metric["long_interval_seconds"], 60)
        self.assertEqual(result["invalid_timestamp_data_rows"], [2])
        self.assertIsNone(metric["long_interval_time_percentage"])

    def test_reversal_withholds_percentage_and_preserves_row_locations(self):
        result = analyze_gaps(self.times([0, 60, 30, 120]), self.settings)
        self.assertEqual(result["reversed_interval_data_rows"], [[2, 3]])
        self.assertIsNone(result["threshold_metrics"][0]["long_interval_time_percentage"])

    def test_duplicate_timestamp_does_not_add_elapsed_time(self):
        result = analyze_gaps(self.times([0, 0, 60]), self.settings)
        self.assertEqual(result["duplicate_interval_data_rows"], [[1, 2]])
        self.assertEqual(result["threshold_metrics"][0]["long_interval_time_percentage"], 100)

    def test_insufficient_or_naive_times_have_no_percentage(self):
        for times in [[], self.times([0]), self.times([0, 0]),
                      [self.origin, self.origin.replace(tzinfo=None)]]:
            with self.subTest(times=times):
                self.assertIsNone(analyze_gaps(times, self.settings)["threshold_metrics"][0]
                                  ["long_interval_time_percentage"])

    def test_offsets_are_normalized(self):
        end = (self.origin+timedelta(seconds=60)).astimezone(timezone(timedelta(hours=-4)))
        result = analyze_gaps([self.origin, end], self.settings)
        self.assertEqual(result["recording_span_seconds"], 60)


if __name__ == "__main__":
    unittest.main()
