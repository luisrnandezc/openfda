"""Read-only CSV audit and comparison with same-stem FR24 KML Route points.

Run: python tools/inspect_fr24_csv.py data/real-flights-data
This utility inspects the observed export profile; it is not an ingestion API.
"""

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import math
from pathlib import Path
import platform
import re
import statistics
import xml.etree.ElementTree as ET


HEADER = ["Timestamp", "UTC", "Callsign", "Position", "Altitude", "Speed", "Direction"]
NS = {"k": "http://www.opengis.net/kml/2.2"}


def number(text):
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("Non-finite value")
    return value


def inspect(path):
    raw = path.read_bytes()
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    if reader.fieldnames != HEADER:
        raise ValueError(f"Unexpected CSV header: {path.name}")
    rows = list(reader)
    paired = path.with_suffix(".kml")
    kml_raw = paired.read_bytes()
    root = ET.fromstring(kml_raw)
    routes = [f for f in root.findall(".//k:Folder", NS)
              if f.findtext("k:name", namespaces=NS) == "Route"]
    if len(routes) != 1:
        raise ValueError(f"Expected one KML Route: {paired.name}")
    points = routes[0].findall("k:Placemark", NS)
    missing = Counter({key: 0 for key in HEADER})
    issues = Counter()
    mismatches = Counter({key: 0 for key in [
        "timestamp", "position", "altitude", "speed", "direction"]})
    examples = []
    times, positions, altitudes, speeds, directions = [], [], [], [], []
    previous = None
    intervals = []
    zero_altitude_rows, direction_360_rows = [], []
    for index, row in enumerate(rows):
        for key in HEADER:
            missing[key] += int(row[key] is None or not row[key].strip())
        try:
            if None in row or any(value is None for value in row.values()):
                raise ValueError("Wrong number of columns")
            epoch = int(row["Timestamp"])
            timestamp = datetime.fromisoformat(row["UTC"])
            if timestamp.tzinfo is None:
                raise ValueError("Naive timestamp")
            if datetime.fromtimestamp(epoch, timezone.utc) != timestamp:
                issues["timestamp_utc_disagreement"] += 1
            lat, lon = (number(v) for v in row["Position"].split(","))
            altitude, speed, direction = (number(row[k]) for k in ["Altitude", "Speed", "Direction"])
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                issues["coordinate_range"] += 1
            if speed < 0:
                issues["negative_speed"] += 1
            if not 0 <= direction < 360:
                issues["direction_range"] += 1
            if direction == 360:
                direction_360_rows.append(index+1)
            if altitude == 0:
                zero_altitude_rows.append(index+1)
            positions.append((lat, lon))
            altitudes.append(altitude)
            speeds.append(speed)
            directions.append(direction)
            times.append(timestamp)
            if previous is not None:
                intervals.append((timestamp-previous).total_seconds())
            previous = timestamp
            if index < len(points):
                pm = points[index]
                coord = tuple(map(number, pm.findtext("k:Point/k:coordinates", "", NS).split(",")))
                description = pm.findtext("k:description", "", NS)
                kml_speed = re.findall(r"<span>([\d.]+) kt</span>", description)
                kml_heading = re.findall(r"<span>([\d.]+)&deg;</span>", description)
                checks = {
                    "timestamp": timestamp == datetime.fromisoformat(pm.findtext("k:TimeStamp/k:when", "", NS)),
                    "position": (lon, lat) == coord[:2],
                    "altitude": abs(altitude * .3048 - coord[2]) <= 1e-6,
                    "speed": len(kml_speed) == 1 and speed == float(kml_speed[0]),
                    "direction": len(kml_heading) == 1 and direction == float(kml_heading[0]),
                }
                for key, matches in checks.items():
                    mismatches[key] += int(not matches)
        except (ValueError, TypeError, OverflowError, OSError) as exc:
            issues["unparseable_rows_or_paired_points"] += 1
            if len(examples) < 10:
                examples.append({"data_row_1_based": index+1, "error": str(exc)})
            previous = None
    positive = sorted(v for v in intervals if v > 0)
    if path.read_bytes() != raw or paired.read_bytes() != kml_raw:
        raise ValueError("Source changed during inspection")
    return {
        "file": path.name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
        "paired_kml": paired.name, "paired_kml_sha256": hashlib.sha256(kml_raw).hexdigest(),
        "header": reader.fieldnames, "rows": len(rows), "kml_route_points": len(points),
        "row_count_matches": len(rows) == len(points),
        "missing_values": dict(missing), "issues": dict(issues), "error_examples": examples,
        "callsigns": sorted({row["Callsign"] for row in rows if row["Callsign"]}),
        "csv_kml_mismatches_in_source_order": dict(mismatches),
        "duplicate_timestamps": len(times)-len(set(times)),
        "reversed_intervals": sum(v < 0 for v in intervals),
        "zero_intervals": sum(v == 0 for v in intervals),
        "repeated_positions": len(positions)-len(set(positions)),
        "zero_altitude_rows": sum(v == 0 for v in altitudes),
        "zero_altitude_data_rows_1_based": zero_altitude_rows,
        "direction_360_data_rows_1_based": direction_360_rows,
        "source_ranges": {key: [min(vals), max(vals)] if vals else None for key, vals in
                          [("altitude", altitudes), ("speed", speeds), ("direction", directions)]},
        "positive_interval_s": {
            "min": min(positive) if positive else None,
            "median": statistics.median(positive) if positive else None,
            "p95_nearest_rank": positive[math.ceil(.95*len(positive))-1] if positive else None,
            "max": max(positive) if positive else None,
            "over_60_s": sum(v > 60 for v in positive),
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    files = sorted(args.directory.glob("*.csv"))
    if not files:
        parser.error("No top-level .csv files found")
    print(json.dumps({"inspection_version": 1,
                      "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                      "python_version": platform.python_version(),
                      "selection": "top-level *.csv, same-stem .kml; source order comparison",
                      "unpaired_kml": sorted(p.name for p in args.directory.glob("*.kml")
                                             if not p.with_suffix(".csv").exists()),
                      "files": [inspect(path) for path in files]}, indent=2))


if __name__ == "__main__":
    main()
