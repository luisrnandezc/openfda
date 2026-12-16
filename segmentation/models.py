"""Immutable input samples and detected level-flight segments."""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Sample:
    """A normalized observation with a reference to its original data row.

    Attributes:
        source_row: One-based data-row number, excluding the CSV header.
        timestamp: Timezone-aware observation time, or None when unavailable.
        altitude_ft: Altitude in feet in a consistent reference, or None.
        break_before: Whether a known recording break precedes this sample.
            The sample itself may start a new continuous block.
    """

    source_row: int
    timestamp: datetime | None
    altitude_ft: float | None
    break_before: bool = False


@dataclass(frozen=True)
class Segment:
    """A detected level interval, including both endpoint samples.

    Attributes:
        start: First included sample, preserving its source reference.
        end: Last included sample, preserving its source reference.
        sample_count: Number of included observations.
        median_altitude_ft: Sample median altitude; samples have equal weight.
        min_altitude_ft: Minimum included altitude.
        max_altitude_ft: Maximum included altitude.
        duration_seconds: Elapsed time between the endpoint observations.

    This initial structure describes level segments only. It does not assert
    operational safety or describe the aircraft's behavior between observations.
    """

    start: Sample
    end: Sample
    sample_count: int
    median_altitude_ft: float
    min_altitude_ft: float
    max_altitude_ft: float
    duration_seconds: float
