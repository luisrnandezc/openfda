"""Read-only audit of the observed FR24 Route/Trail KML profile.

Run: python tools/inspect_fr24_kml.py data/real-flights-data
Outputs JSON to stdout; does not normalize or modify flight recordings.
This inspection utility deliberately fails on unsupported/malformed input.
"""

import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import platform
import re
import statistics
import xml.etree.ElementTree as ET


NS = {"k": "http://www.opengis.net/kml/2.2"}


def inspect(path):
    raw = path.read_bytes()
    root = ET.fromstring(raw)
    if root.tag != "{" + NS["k"] + "}kml":
        raise ValueError(f"Unsupported namespace: {path.name}")
    folders = root.findall(".//k:Folder", NS)
    routes = [f for f in folders if f.findtext("k:name", namespaces=NS) == "Route"]
    trails = [f for f in folders if f.findtext("k:name", namespaces=NS) == "Trail"]
    if len(routes) != 1 or len(trails) != 1:
        raise ValueError(f"Expected one Route and one Trail: {path.name}")
    points = routes[0].findall("k:Placemark", NS)
    coords, times, altitudes = [], [], []
    counters = Counter()
    modes = Counter()
    for pm in points:
        point = pm.find("k:Point", NS)
        if point is None:
            raise ValueError(f"Non-point Route placemark: {path.name}")
        coord = tuple(float(v) for v in point.findtext("k:coordinates", "", NS).split(","))
        if len(coord) != 3:
            raise ValueError(f"Expected coordinate triples: {path.name}")
        coords.append(coord)
        counters["invalid_coordinates"] += int(
            not all(math.isfinite(v) for v in coord)
            or not -180 <= coord[0] <= 180 or not -90 <= coord[1] <= 90
        )
        modes[point.findtext("k:altitudeMode", "missing", NS)] += 1
        text = pm.findtext("k:TimeStamp/k:when", namespaces=NS)
        dt = datetime.fromisoformat(text) if text else None
        if dt is None or dt.tzinfo is None:
            raise ValueError(f"Missing or naive Route timestamp: {path.name}")
        times.append(dt)
        description = pm.findtext("k:description", "", NS)
        altitude = re.findall(r"<span>([\d,]+) ft</span>", description)
        speed = re.findall(r"<span>([\d.]+) kt</span>", description)
        heading = re.findall(r"<span>([\d.]+)&deg;</span>", description)
        counters["altitude_labels"] += len(altitude)
        counters["speed_labels"] += len(speed)
        counters["heading_labels"] += len(heading)
        if altitude:
            altitudes.append(float(altitude[0].replace(",", "")))
            counters["altitude_conversion_mismatches"] += int(
                abs(altitudes[-1] * 0.3048 - coord[2]) > 1e-6
            )
    intervals = [(b-a).total_seconds() for a, b in zip(times, times[1:])]
    positive = sorted(v for v in intervals if v > 0)
    segments = trails[0].findall("k:Placemark", NS)
    mismatches = 0
    for index, pm in enumerate(segments):
        lines = pm.findall(".//k:LineString", NS)
        if len(lines) != 1:
            raise ValueError(f"Expected one line per Trail placemark: {path.name}")
        endpoints = [tuple(map(float, token.split(","))) for token in
                     lines[0].findtext("k:coordinates", "", NS).split()]
        mismatches += int(endpoints != coords[index:index+2])
    if path.read_bytes() != raw:
        raise ValueError(f"Source changed during inspection: {path.name}")
    return {
        "file": path.name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
        "folders": [f.findtext("k:name", namespaces=NS) for f in folders],
        "route_points": len(points), "trail_segments": len(segments),
        "trail_expected_count_matches": len(segments) == max(0, len(points)-1),
        "trail_endpoint_mismatches": mismatches, "altitude_modes": dict(modes),
        "first_timestamp": times[0].isoformat() if times else None,
        "last_timestamp": times[-1].isoformat() if times else None,
        "duplicate_timestamps": len(times)-len(set(times)),
        "reversed_intervals": sum(v < 0 for v in intervals),
        "zero_intervals": sum(v == 0 for v in intervals),
        "repeated_coordinate_triples": len(coords)-len(set(coords)),
        "positive_interval_s": {
            "min": min(positive) if positive else None,
            "median": statistics.median(positive) if positive else None,
            "p95_nearest_rank": positive[math.ceil(.95*len(positive))-1] if positive else None,
            "max": max(positive) if positive else None,
            "over_60_s": sum(v > 60 for v in positive),
        },
        "source_altitude_ft_range": [min(altitudes), max(altitudes)] if altitudes else None,
        "field_checks": dict(counters),
        "xml_element_counts": dict(sorted(Counter(e.tag for e in root.iter()).items())),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    files = sorted(args.directory.glob("*.kml"))
    if not files:
        parser.error("No top-level .kml files found")
    script_hash = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    print(json.dumps({"inspection_version": 1, "script_sha256": script_hash,
                      "python_version": platform.python_version(),
                      "selection": "top-level *.kml only; no recursive discovery",
                      "files": [inspect(path) for path in files]}, indent=2))


if __name__ == "__main__":
    main()
