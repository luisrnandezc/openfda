"""HTML presentation acceptance tests using synthetic recordings."""

from copy import deepcopy
import csv
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
import tempfile
import unittest

from tools.inspect_fr24_csv import HEADER
from tools.recording_report import build_recording_report
from tools.report_html import render_recording_html
from tools.report_settings import ReportSettings


class Structure(HTMLParser):
    def __init__(self, document):
        super().__init__()
        self.ids, self.links, self.external, self.scripts = set(), [], [], []
        self.feed(document)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if tag == "script":
            self.scripts.append(attrs)
        for name in ("href", "src"):
            if name in attrs:
                self.links.append(attrs[name])
                if not attrs[name].startswith("#"):
                    self.external.append(attrs[name])


class HtmlReportTests(unittest.TestCase):
    def report(self, offsets=(0, 180), altitude="0", utc=None):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "synthetic.csv"
            with path.open("w", newline="", encoding="utf-8") as output:
                writer = csv.writer(output)
                writer.writerow(HEADER)
                for offset in offsets:
                    timestamp = 1735689600+offset
                    time = datetime.fromtimestamp(timestamp, timezone.utc).isoformat()
                    writer.writerow([timestamp, time if utc is None else utc, "SYNTHETIC",
                                     "10,-67", altitude, "0", "360"])
            return build_recording_report(path, ReportSettings(1, (30, 60)))

    def test_required_sections_metrics_and_traceability(self):
        report = self.report()
        document = render_recording_html(report)
        structure = Structure(document)
        self.assertTrue({"overview", "fields", "gaps", "findings", "source-rows", "provenance"}
                        <= structure.ids)
        self.assertTrue(all(link[1:] in structure.ids for link in structure.links))
        self.assertIn("100.00%", document)
        self.assertIn("altitude zero unverified", document)
        self.assertIn("CSV lines 2–2", document)
        self.assertIn(report["source"]["sha256"], document)
        self.assertIn("gap_thresholds_seconds", document)
        self.assertFalse(structure.scripts)
        self.assertFalse(structure.external)

    def test_untrusted_text_cannot_create_markup(self):
        report = self.report()
        payload = '<script src="https://invalid.example/"></script><img src=x onerror=alert(1)>'
        report["source"]["file"] = payload
        report["findings"][0]["explanation"] = payload
        report["findings"][0]["evidence"] = payload
        report["samples"][0]["raw_values"][2] = payload
        document = render_recording_html(report)
        self.assertNotIn("<script", document)
        self.assertNotIn("<img", document)
        self.assertIn("&lt;script", document)
        self.assertFalse(Structure(document).external)

    def test_unavailable_percentages_are_not_rendered_as_zero(self):
        document = render_recording_html(self.report(utc=""))
        self.assertIn("Recording-level percentages are unavailable", document)
        self.assertIn("missing or invalid timestamps", document)
        gap_section = document.split('<section id="gaps">')[1].split('</section>')[0]
        self.assertNotIn("100.00%", gap_section)
        self.assertNotIn("0.00%", gap_section)

    def test_empty_and_no_findings_reports_are_readable(self):
        empty = render_recording_html(self.report(offsets=()))
        self.assertIn("fewer than two samples", empty)
        self.assertIn("Unavailable", empty)
        report = self.report(offsets=(0,), altitude="1000")
        report["findings"] = []
        document = render_recording_html(report)
        self.assertIn("No findings under the currently implemented checks", document)
        self.assertIn("No source rows are referenced", document)

    def test_missing_invalid_and_zero_present_as_distinct_columns(self):
        document = render_recording_html(self.report())
        for heading in ["Missing", "Invalid", "Valid", "Zero (subset of valid)"]:
            self.assertIn(f'<th scope="col">{heading}</th>', document)
        self.assertIn("Not applicable", document)
        self.assertIn("not the percentage of missing reports", document)

    def test_renderer_is_deterministic_and_does_not_mutate_data(self):
        report = self.report()
        before = deepcopy(report)
        first = render_recording_html(report)
        self.assertEqual(report, before)
        self.assertEqual(first, render_recording_html(report))

    def test_unsupported_schema_is_rejected(self):
        with self.assertRaises(ValueError):
            render_recording_html({"report_schema_version": 2})


if __name__ == "__main__":
    unittest.main()
