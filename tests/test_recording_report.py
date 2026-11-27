"""Synthetic acceptance tests; no real flight data is required."""

import csv
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from tools.inspect_fr24_csv import HEADER
from tools.recording_report import build_recording_report
from tools.report_settings import ReportSettings


class RecordingReportTests(unittest.TestCase):
    settings = ReportSettings(1, (30, 60))

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "synthetic.csv"

    def row(self, seconds=0, **overrides):
        epoch = 1735689600+seconds
        values = dict(zip(HEADER, [str(epoch), datetime.fromtimestamp(epoch, timezone.utc).isoformat(),
                                  "SYNTHETIC", "10,-67", "1000", "90", "180"]))
        values.update(overrides)
        return [values[field] for field in HEADER]

    def report(self, rows):
        with self.path.open("w", encoding="utf-8", newline="") as output:
            writer = csv.writer(output)
            writer.writerow(HEADER)
            writer.writerows(rows)
        return build_recording_report(self.path, self.settings)

    def codes(self, report):
        return [finding["code"] for finding in report["findings"]]

    def test_normalization_preserves_raw_values_and_provenance(self):
        row = self.row(Direction="360", Callsign="SYNTHETIC\nLABEL")
        report = self.report([row])
        sample = report["samples"][0]
        self.assertEqual(sample["raw_values"], row)
        self.assertEqual(sample["source"], {"data_row": 1, "csv_line_start": 2, "csv_line_end": 3})
        self.assertEqual(sample["normalized"]["altitude_m"], 304.8)
        self.assertEqual(sample["normalized"]["ground_track_deg"], 0)
        self.assertEqual(sample["normalized"]["latitude_deg"], 10)
        self.assertAlmostEqual(sample["normalized"]["ground_speed_mps"], 46.3)
        self.assertIn("direction_wrapped", self.codes(report))
        self.assertEqual(report["source"]["sha256"], hashlib.sha256(self.path.read_bytes()).hexdigest())
        self.assertEqual(report["effective_settings"]["gap_thresholds_seconds"], (30, 60))

    def test_missing_invalid_and_zero_are_separate(self):
        report = self.report([self.row(Altitude=""), self.row(1, Altitude="nan"),
                              self.row(2, Altitude="0", Speed="0", Direction="0")])
        altitude = report["field_quality"]["Altitude"]
        self.assertEqual([altitude[f"{name}_count"] for name in ("missing", "invalid", "valid", "zero")],
                         [1, 1, 1, 1])
        self.assertAlmostEqual(altitude["zero_percentage"], 100/3)
        sample = report["samples"][2]["normalized"]
        self.assertEqual(sample["altitude_m"], 0)
        self.assertFalse(sample["altitude_usable"])
        self.assertEqual(sample["ground_speed_mps"], 0)
        speed = next(f for f in report["findings"] if f["code"] == "zero_ground_speed")
        self.assertEqual(speed["level"], "info")
        self.assertFalse(report["interpretation"]["airport_context_assessed"])

    def test_one_invalid_field_does_not_discard_other_measurements(self):
        report = self.report([self.row(Position="91,-67", Speed="-1", Direction="361")])
        sample = report["samples"][0]["normalized"]
        self.assertNotIn("latitude_deg", sample)
        self.assertNotIn("ground_speed_mps", sample)
        self.assertNotIn("ground_track_deg", sample)
        self.assertEqual(sample["altitude_m"], 304.8)
        self.assertIsNotNone(sample["timestamp_utc"])

    def test_time_conflict_withholds_percentage_without_discarding_position(self):
        report = self.report([self.row(), self.row(60, Timestamp="1735689661"), self.row(120)])
        self.assertIn("timestamp_disagreement", self.codes(report))
        self.assertIsNone(report["samples"][1]["normalized"]["timestamp_utc"])
        self.assertEqual(report["samples"][1]["normalized"]["longitude_deg"], -67)
        self.assertIsNone(report["gaps"]["threshold_metrics"][0]["long_interval_time_percentage"])
        self.assertEqual(report["gaps"]["threshold_metrics"][0]["interval_count"], 0)

    def test_missing_or_naive_time_is_not_inferred_from_epoch(self):
        for text in ["", "2025-01-01T00:00:00"]:
            with self.subTest(utc=text):
                report = self.report([self.row(), self.row(60, UTC=text)])
                self.assertIsNone(report["samples"][1]["normalized"]["timestamp_utc"])
                self.assertEqual(report["gaps"]["invalid_timestamp_data_rows"], [2])

    def test_gap_finding_is_not_duplicated_for_multiple_thresholds(self):
        report = self.report([self.row(), self.row(180), self.row(210)])
        findings = [f for f in report["findings"] if f["code"] == "long_sampling_interval"]
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["data_rows"], [1, 2])
        self.assertEqual(findings[0]["evidence"]["exceeded_thresholds_seconds"], [30, 60])
        self.assertAlmostEqual(report["gaps"]["threshold_metrics"][0]["long_interval_time_percentage"],
                               100*180/210)

    def test_column_count_and_blank_records_are_retained(self):
        report = self.report([self.row()+["EXTRA"], [], self.row(120)[:-1]])
        self.assertEqual(report["sample_count"], 3)
        self.assertEqual(self.codes(report).count("column_count"), 3)
        self.assertEqual(report["samples"][0]["raw_values"][-1], "EXTRA")
        self.assertEqual(report["gaps"]["invalid_timestamp_data_rows"], [1, 2, 3])
        self.assertNotIn("altitude_m", report["samples"][0]["normalized"])

    def test_empty_report_has_no_misleading_percentages(self):
        report = self.report([])
        self.assertEqual(report["sample_count"], 0)
        self.assertIsNone(report["field_quality"]["Altitude"]["missing_percentage"])
        self.assertIsNone(report["gaps"]["recording_span_seconds"])

    def test_reversed_and_duplicate_times_become_findings(self):
        report = self.report([self.row(), self.row(60), self.row(60), self.row(30)])
        self.assertIn("duplicate_timestamp", self.codes(report))
        self.assertIn("reversed_timestamp", self.codes(report))
        self.assertIsNone(report["gaps"]["threshold_metrics"][0]["long_interval_time_percentage"])

    def test_read_only_repeatable_and_json_serializable(self):
        report = self.report([self.row(Altitude="-100"), self.row(60)])
        original = self.path.read_bytes()
        repeated = build_recording_report(self.path, self.settings)
        self.assertEqual(report, repeated)
        self.assertEqual(original, self.path.read_bytes())
        json.dumps(report, allow_nan=False)

    def test_unsupported_header_and_malformed_csv_fail(self):
        for text in ['Other,Header\n', ','.join(HEADER)+'\n"unclosed']:
            self.path.write_text(text, encoding="utf-8")
            with self.subTest(text=text), self.assertRaises((ValueError, csv.Error)):
                build_recording_report(self.path, self.settings)


if __name__ == "__main__":
    unittest.main()
