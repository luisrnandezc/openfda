"""Detect level intervals using duration and a whole-segment altitude median."""

from collections.abc import Iterable, Iterator, Sequence
import math
from statistics import median

from segmentation.models import Sample, Segment


MIN_DURATION_SECONDS = 30.0
ALTITUDE_TOLERANCE_FT = 100.0


def _is_usable(sample: Sample) -> bool:
    """Return whether a sample has an aware timestamp and finite altitude."""
    return (
        sample.timestamp is not None
        and sample.timestamp.utcoffset() is not None
        and sample.altitude_ft is not None
        and math.isfinite(sample.altitude_ft)
    )


def _continuous_blocks(samples: Iterable[Sample]) -> Iterator[list[Sample]]:
    """Yield usable blocks, splitting at invalid samples or timing/break markers.

    Args:
        samples: Observations in original source order.

    Yields:
        Blocks with strictly increasing times. Invalid samples are excluded.
        A usable sample with a break marker or non-increasing time starts a
        new block; observations are never sorted or interpolated.
    """
    block = []
    for sample in samples:
        if not _is_usable(sample):
            if block:
                yield block
            block = []
            continue

        if block and (
            sample.break_before or sample.timestamp <= block[-1].timestamp
        ):
            yield block
            block = []
        block.append(sample)

    if block:
        yield block


def _longest_segment(block: Sequence[Sample], start: int) -> Segment | None:
    """Find the longest qualifying interval beginning at a fixed sample.

    Args:
        block: Usable observations with strictly increasing timestamps.
        start: Index of the required first sample within the block.

    Returns:
        The longest qualifying level segment, or None if no endpoint qualifies.
    """
    altitudes = []
    lowest = highest = block[start].altitude_ft
    longest = None

    for end in range(start, len(block)):
        sample = block[end]
        altitudes.append(sample.altitude_ft)
        lowest = min(lowest, sample.altitude_ft)
        highest = max(highest, sample.altitude_ft)

        # This range can only grow. No median can fit a wider range in the band.
        if highest - lowest > 2 * ALTITUDE_TOLERANCE_FT:
            break

        duration = (sample.timestamp - block[start].timestamp).total_seconds()
        if duration < MIN_DURATION_SECONDS:
            continue

        middle = median(altitudes)
        if (
            lowest >= middle - ALTITUDE_TOLERANCE_FT
            and highest <= middle + ALTITUDE_TOLERANCE_FT
        ):
            longest = Segment(
                start=block[start],
                end=sample,
                sample_count=len(altitudes),
                median_altitude_ft=middle,
                min_altitude_ft=lowest,
                max_altitude_ft=highest,
                duration_seconds=duration,
            )
        # A failed median check may pass later as the median changes.

    return longest


def detect_level_segments(samples: Iterable[Sample]) -> list[Segment]:
    """Find non-overlapping level intervals in source order.

    A segment lasts at least 30 seconds and every included altitude is within
    +/-100 feet of its sample median, including the exact boundaries. Select
    the earliest qualifying start and then the longest interval for that start.
    Resume after its final sample. Samples outside detected segments remain
    unclassified; no vertical-trend condition is applied.

    Args:
        samples: Normalized airborne observations in source order. The caller
            must mark known gaps/repositionings with break_before or supply
            each continuous block separately. No maximum sampling interval or
            ground-state inference is applied here. Missing/non-finite altitude,
            missing/naive time, and non-increasing time split the input.

    Returns:
        Detected segments with endpoint references and altitude statistics.
        Empty or insufficient input returns an empty list. Input is unchanged.
    """
    segments = []
    for block in _continuous_blocks(samples):
        start = 0
        while start < len(block):
            remaining_duration = (
                block[-1].timestamp - block[start].timestamp
            ).total_seconds()
            if remaining_duration < MIN_DURATION_SECONDS:
                break

            segment = _longest_segment(block, start)
            if segment is None:
                start += 1
            else:
                segments.append(segment)
                start += segment.sample_count

    return segments
