"""Build JSON-serializable quality findings for the inspected FR24 CSV profile.

No KML, rendering, file writes, flight exclusion, or operational judgments.
"""

import csv
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import io
import math
from pathlib import Path

from tools.inspect_fr24_csv import HEADER
from tools.report_gaps import analyze_gaps
from tools.report_settings import load_settings


NUMERIC_FIELDS = {"Timestamp", "Altitude", "Speed", "Direction"}


def _parse(field, text):
    if field == "Callsign":
        return text
    if field == "Timestamp":
        return datetime.fromtimestamp(int(text), timezone.utc)
    if field == "UTC":
        value = datetime.fromisoformat(text)
        if value.utcoffset() is None:
            raise ValueError("Timestamp must include a UTC offset")
        return value.astimezone(timezone.utc)
    if field == "Position":
        lat, lon = map(float, text.split(","))
        if not (math.isfinite(lat) and math.isfinite(lon)
                and -90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("Expected finite latitude/longitude within geographic ranges")
        return lat, lon
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("Value must be finite")
    if field == "Speed" and value < 0:
        raise ValueError("Ground speed cannot be negative")
    if field == "Direction" and not 0 <= value <= 360:
        raise ValueError("True-north ground track must be within [0, 360]")
    return value


def build_recording_report(path, settings=None):
    """Read one CSV, retaining every data record and raw value in source order.

    Field counts describe present, syntactically valid values, not measurement
    accuracy. Zeros are a subset of valid numeric values, never missing values.
    """
    path = Path(path)
    settings = load_settings() if settings is None else settings
    raw = path.read_bytes()
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    if next(reader, None) != HEADER:
        raise ValueError(f"Unsupported CSV header: {path.name}")
    quality = {field: {"missing_count": 0, "invalid_count": 0, "valid_count": 0,
                       "zero_count": 0 if field in NUMERIC_FIELDS else None}
               for field in HEADER}
    samples, findings, timestamps = [], [], []

    def finding(code, rows, explanation, effect, field=None, evidence=None, level="review"):
        findings.append({"code": code, "level": level, "data_rows": rows,
                         "field": field, "explanation": explanation,
                         "analytical_effect": effect, "evidence": evidence})

    previous_line = reader.line_num
    for row, values in enumerate(reader, start=1):
        source = {"data_row": row, "csv_line_start": previous_line+1,
                  "csv_line_end": reader.line_num}
        previous_line = reader.line_num
        fields = dict(zip(HEADER, values))
        shape_ok = len(values) == len(HEADER)
        if not shape_ok:
            finding("column_count", [row], "Record has an unexpected number of columns.",
                    "Normalized sample values and timing are withheld.",
                    evidence={"expected": len(HEADER), "actual": len(values)})
        parsed = {}
        for field in HEADER:
            text = fields.get(field)
            if text is None or not text.strip():
                quality[field]["missing_count"] += 1
                finding("missing_value", [row], "Source field is empty or absent.",
                        "This field is unavailable for analysis.", field, text)
                continue
            try:
                parsed[field] = _parse(field, text)
            except (ValueError, OverflowError, OSError) as exc:
                quality[field]["invalid_count"] += 1
                finding("invalid_value", [row], str(exc),
                        "This field is unavailable for analysis.", field, text)
                continue
            quality[field]["valid_count"] += 1
            if field in NUMERIC_FIELDS:
                is_zero = int(text) == 0 if field == "Timestamp" else parsed[field] == 0
                quality[field]["zero_count"] += int(is_zero)

        agreed_time = None
        if "Timestamp" in parsed and "UTC" in parsed:
            if parsed["Timestamp"] != parsed["UTC"]:
                finding("timestamp_disagreement", [row], "Timestamp and UTC disagree.",
                        "Timing is withheld; neither field silently takes precedence.",
                        evidence={key: fields[key] for key in ("Timestamp", "UTC")})
            elif shape_ok:
                agreed_time = parsed["UTC"]
        timestamps.append(agreed_time)
        normalized = {}
        if shape_ok:
            if "Position" in parsed:
                normalized.update(zip(("latitude_deg", "longitude_deg"), parsed["Position"]))
            if "Altitude" in parsed:
                normalized["altitude_m"] = parsed["Altitude"] * .3048
                normalized["altitude_usable"] = parsed["Altitude"] != 0
                if parsed["Altitude"] == 0:
                    finding("altitude_zero_unverified", [row],
                            "Barometric altitude is explicitly zero; its meaning is unresolved.",
                            "Retained but excluded from altitude-derived analysis pending review.",
                            "Altitude", fields["Altitude"])
            if "Speed" in parsed:
                normalized["ground_speed_mps"] = parsed["Speed"] * (1852 / 3600)
                if parsed["Speed"] == 0:
                    finding("zero_ground_speed", [row], "Ground speed is explicitly zero.",
                            "Retained; may represent ground movement or a stop. Context not assessed.",
                            "Speed", fields["Speed"], level="info")
            if "Direction" in parsed:
                normalized["ground_track_deg"] = parsed["Direction"] % 360
                if parsed["Direction"] == 360:
                    finding("direction_wrapped", [row], "Source direction 360 is represented as 0 degrees.",
                            "Equivalent direction representation; original is retained.",
                            "Direction", fields["Direction"], level="info")
            if "Callsign" in parsed:
                normalized["source_callsign"] = parsed["Callsign"]
        normalized["timestamp_utc"] = agreed_time.isoformat() if agreed_time else None
        samples.append({"source": source, "raw_values": values,
                        "raw_fields": {key: fields.get(key) for key in HEADER},
                        "column_count_valid": shape_ok, "normalized": normalized})

    gaps = analyze_gaps(timestamps, settings)
    for code, key, explanation in [
        ("reversed_timestamp", "reversed_interval_data_rows", "Consecutive timestamps reverse source order."),
        ("duplicate_timestamp", "duplicate_interval_data_rows", "Consecutive samples have the same timestamp."),
    ]:
        for rows in gaps[key]:
            finding(code, rows, explanation, "Do not derive rates across this interval.")
    # One finding per interval, with every exceeded threshold attached.
    intervals = {}
    for metric in gaps["threshold_metrics"]:
        for interval in metric["intervals"]:
            key = (interval["start_data_row"], interval["end_data_row"])
            evidence = intervals.setdefault(key, {**interval, "exceeded_thresholds_seconds": []})
            evidence["exceeded_thresholds_seconds"].append(metric["threshold_seconds"])
    for rows, evidence in intervals.items():
        finding("long_sampling_interval", list(rows),
                "Elapsed time exceeds one or more configured exploratory thresholds.",
                "Intermediate aircraft behavior is unobserved; no interpolation is performed.",
                evidence=evidence)

    count = len(samples)
    for metrics in quality.values():
        for key in ("missing", "invalid", "valid", "zero"):
            value = metrics[f"{key}_count"]
            metrics[f"{key}_percentage"] = 100 * value / count if count and value is not None else None
    if path.read_bytes() != raw:
        raise ValueError(f"Source changed during inspection: {path.name}")
    modules = [Path(__file__), Path(__file__).with_name("report_gaps.py"),
               Path(__file__).with_name("report_settings.py"),
               Path(__file__).with_name("inspect_fr24_csv.py")]
    return {
        "report_schema_version": 1,
        "source": {"file": path.name, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)},
        "effective_settings": asdict(settings),
        "implementation_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in modules},
        "interpretation": {"profile": "inspected_fr24_csv", "altitude_unit": "ft",
                           "altitude_kind": "barometric", "altitude_reference": "unknown",
                           "speed_unit": "kt", "speed_kind": "ground_speed",
                           "direction_kind": "ground_track_true_north",
                           "evidence": "User-confirmed meanings; units cross-checked against paired KML.",
                           "airport_context_assessed": False, "automatic_exclusion_applied": False},
        "sample_count": count, "field_quality": quality, "gaps": gaps,
        "findings": findings, "samples": samples,
    }
