"""Synthetic source pairs; contains no real flight recordings."""

import csv
from pathlib import Path
import tempfile
import unittest

from tools.inspect_fr24_csv import HEADER, inspect


class CsvInspectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "synthetic.csv"
        self.row = ["1735689600", "2025-01-01T00:00:00Z", "SYNTHETIC",
                    "10,-67", "1000", "90", "360"]
        self.path.with_suffix(".kml").write_text('''
<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Folder>
<name>Route</name><Placemark><TimeStamp><when>2025-01-01T00:00:00Z</when></TimeStamp>
<Point><coordinates>-67,10,304.8</coordinates></Point><description><![CDATA[
<span>90 kt</span><span>360&deg;</span>]]></description>
</Placemark></Folder></Document></kml>''', encoding="utf-8")

    def write(self, rows=None, header=None):
        with self.path.open("w", encoding="utf-8", newline="") as output:
            writer = csv.writer(output)
            writer.writerow(HEADER if header is None else header)
            writer.writerows([self.row] if rows is None else rows)

    def test_matching_pair_preserves_sources_and_reports_wrap(self):
        self.write()
        before = self.path.read_bytes()
        result = inspect(self.path)
        self.assertTrue(result["row_count_matches"])
        self.assertEqual(sum(result["csv_kml_mismatches_in_source_order"].values()), 0)
        self.assertEqual(result["direction_360_data_rows_1_based"], [1])
        self.assertEqual(self.path.read_bytes(), before)

    def test_timestamp_redundancy_conflict(self):
        self.row[0] = "1735689601"
        self.write()
        self.assertEqual(inspect(self.path)["issues"]["timestamp_utc_disagreement"], 1)

    def test_comparison_detects_changed_position_and_altitude(self):
        self.row[3], self.row[4] = "11,-67", "0"
        self.write()
        result = inspect(self.path)
        self.assertEqual(result["csv_kml_mismatches_in_source_order"]["position"], 1)
        self.assertEqual(result["csv_kml_mismatches_in_source_order"]["altitude"], 1)
        self.assertEqual(result["zero_altitude_data_rows_1_based"], [1])

    def test_nonfinite_or_missing_values_are_reported(self):
        for altitude in ["nan", ""]:
            with self.subTest(altitude=altitude):
                self.row[4] = altitude
                self.write()
                self.assertEqual(inspect(self.path)["issues"]["unparseable_rows_or_paired_points"], 1)

    def test_extra_rows_are_not_hidden_by_pairwise_comparison(self):
        self.write([self.row, self.row])
        result = inspect(self.path)
        self.assertFalse(result["row_count_matches"])
        self.assertEqual(result["duplicate_timestamps"], 1)

    def test_unexpected_header_fails(self):
        self.write(header=HEADER[:-1])
        with self.assertRaises(ValueError):
            inspect(self.path)


if __name__ == "__main__":
    unittest.main()
