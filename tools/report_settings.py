"""Validated settings for recording-quality reports (standard library only)."""

from dataclasses import dataclass
import json
import math
from pathlib import Path


DEFAULT_SETTINGS_PATH = Path(__file__).resolve().parent.parent / "settings.json"


@dataclass(frozen=True)
class ReportSettings:
    schema_version: int
    gap_thresholds_seconds: tuple[float, ...]


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate setting: {key}")
        result[key] = value
    return result


def load_settings(path=DEFAULT_SETTINGS_PATH):
    """Read explicit settings; reject typos and invalid values rather than defaulting."""
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"),
                      object_pairs_hook=_unique_object)
    expected = {"schema_version", "gap_thresholds_seconds"}
    if not isinstance(data, dict) or set(data) != expected:
        raise ValueError("Settings must contain only schema_version and gap_thresholds_seconds")
    if type(data["schema_version"]) is not int or data["schema_version"] != 1:
        raise ValueError("schema_version must be the integer 1")
    thresholds = data["gap_thresholds_seconds"]
    if not isinstance(thresholds, list) or not thresholds:
        raise ValueError("gap_thresholds_seconds must be a non-empty list")
    if any(type(value) not in (int, float) or not math.isfinite(value) or value <= 0
           for value in thresholds):
        raise ValueError("Gap thresholds must be finite positive numbers in seconds")
    if any(a >= b for a, b in zip(thresholds, thresholds[1:])):
        raise ValueError("Gap thresholds must be strictly increasing without duplicates")
    return ReportSettings(1, tuple(float(value) for value in thresholds))
