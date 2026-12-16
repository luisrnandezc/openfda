"""Flight segmentation using normalized samples, independent of file formats."""

from segmentation.level_flight import detect_level_segments
from segmentation.models import Sample, Segment

__all__ = ["Sample", "Segment", "detect_level_segments"]
