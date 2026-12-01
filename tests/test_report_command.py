"""End-to-end command tests with temporary synthetic recordings and outputs."""

import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools.inspect_fr24_csv import HEADER


ENTRY_POINT = Path(__file__).resolve().parent.parent / "f.py"


class ReportCommandTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.data = self.root / "sources"
        self.data.mkdir()
        self.output = self.root / "results"
        self.settings = self.root / "settings.json"
        self.settings.write_text('{"schema_version":1,"gap_thresholds_seconds":[45]}', encoding="utf-8")

    def recording(self, number):
        """Write two synthetic samples one minute apart; no paired KML is needed."""
        path = self.data / f"Vuelo{number}.csv"
        with path.open("w", newline="", encoding="utf-8") as output:
            writer = csv.writer(output)
            writer.writerow(HEADER)
            writer.writerow([1735689600, "2025-01-01T00:00:00Z", "SYNTHETIC", "10,-67", 1000, 90, 180])
            writer.writerow([1735689660, "2025-01-01T00:01:00Z", "SYNTHETIC", "10.01,-67", 1100, 90, 180])
        return path

    def run_report(self, *args):
        """Run from outside the repository to check location-independent defaults/imports."""
        return subprocess.run(
            [sys.executable, str(ENTRY_POINT), "report", *args,
             "--data", str(self.data), "--output", str(self.output), "--settings", str(self.settings)],
            cwd=self.root, capture_output=True, text=True, encoding="utf-8", check=False)

    def test_single_recording_saves_matching_html_and_json_without_changing_source(self):
        source = self.recording(3)
        self.recording(1)
        before = source.read_bytes()
        result = self.run_report("3")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual({path.name for path in self.output.iterdir()}, {"Vuelo3.html", "Vuelo3.json"})
        report = json.loads((self.output / "Vuelo3.json").read_text(encoding="utf-8"))
        html = (self.output / "Vuelo3.html").read_text(encoding="utf-8")
        self.assertEqual(report["effective_settings"]["gap_thresholds_seconds"], [45.0])
        self.assertEqual(report["source"]["sha256"], hashlib.sha256(before).hexdigest())
        self.assertIn(report["source"]["sha256"], html)
        self.assertIn("100.00%", html)
        self.assertEqual(source.read_bytes(), before)
        self.assertIn(str((self.output / "Vuelo3.html").resolve()), result.stdout)

    def test_batch_generates_only_top_level_csv_reports(self):
        self.recording(1)
        self.recording(3)
        nested = self.data / "nested"
        nested.mkdir()
        (nested / "ignored.csv").write_text("unsupported", encoding="utf-8")
        result = self.run_report()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(list(self.output.iterdir())), 4)
        self.assertIn("Generated 2 recording report(s).", result.stdout)

    def test_repeat_run_replaces_reports_using_updated_settings(self):
        self.recording(1)
        self.assertEqual(self.run_report("1").returncode, 0)
        self.settings.write_text('{"schema_version":1,"gap_thresholds_seconds":[120]}', encoding="utf-8")
        result = self.run_report("1")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads((self.output / "Vuelo1.json").read_text(encoding="utf-8"))
        self.assertEqual(report["gaps"]["threshold_metrics"][0]["interval_count"], 0)
        self.assertEqual(len(list(self.output.iterdir())), 2)

    def test_missing_recording_and_empty_directory_fail_without_outputs(self):
        for args in [(), ("3",)]:
            with self.subTest(args=args):
                result = self.run_report(*args)
                self.assertEqual(result.returncode, 1)
                self.assertIn("Report generation stopped", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertFalse(self.output.exists())

    def test_bad_settings_fail_before_writing(self):
        self.recording(1)
        self.settings.write_text('{"schema_version":1,"gap_thresholds_seconds":[0]}', encoding="utf-8")
        result = self.run_report()
        self.assertEqual(result.returncode, 1)
        self.assertIn("finite positive numbers", result.stderr)
        self.assertFalse(self.output.exists())

    def test_malformed_source_stops_batch_and_keeps_completed_outputs(self):
        self.recording(1)
        (self.data / "Vuelo2.csv").write_text("unsupported header\n", encoding="utf-8")
        self.recording(3)
        result = self.run_report()
        self.assertEqual(result.returncode, 1)
        self.assertIn("Unsupported CSV header", result.stderr)
        self.assertEqual({path.name for path in self.output.iterdir()}, {"Vuelo1.html", "Vuelo1.json"})

    def test_invalid_recording_number_is_an_argument_error(self):
        for number in ["0", "-1", "abc"]:
            with self.subTest(number=number):
                result = self.run_report(number)
                self.assertEqual(result.returncode, 2)
                self.assertIn("positive integer", result.stderr)


if __name__ == "__main__":
    unittest.main()
