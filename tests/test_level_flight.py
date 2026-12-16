"""Acceptance cases for median-based level-flight segmentation."""

from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
import unittest

from segmentation import Sample, detect_level_segments


class LevelFlightTests(unittest.TestCase):
    origin = datetime(2026, 12, 15, tzinfo=timezone.utc)

    def samples(self, offsets, altitudes, breaks=()):
        """Return samples from elapsed seconds, altitudes and break indices."""
        return [
            Sample(
                source_row=index + 1,
                timestamp=self.origin + timedelta(seconds=offset),
                altitude_ft=altitude,
                break_before=index in breaks,
            )
            for index, (offset, altitude) in enumerate(zip(offsets, altitudes))
        ]

    def test_empty_single_sample_and_short_recording(self):
        for samples in [[], self.samples([0], [3300]),
                        self.samples([0, 29.999], [3300, 3300])]:
            with self.subTest(samples=samples):
                self.assertEqual(detect_level_segments(samples), [])

    def test_exact_duration_and_altitude_boundaries_are_inclusive(self):
        samples = self.samples([0, 10, 20, 30], [3200, 3300, 3300, 3400])
        segment, = detect_level_segments(samples)
        self.assertIs(segment.start, samples[0])
        self.assertIs(segment.end, samples[-1])
        self.assertEqual(segment.sample_count, 4)
        self.assertEqual(segment.duration_seconds, 30)
        self.assertEqual(segment.median_altitude_ft, 3300)
        self.assertEqual(segment.min_altitude_ft, 3200)
        self.assertEqual(segment.max_altitude_ft, 3400)

    def test_altitude_just_outside_band_fails(self):
        for altitudes in [[3199.999, 3300, 3300, 3400],
                          [3200, 3300, 3300, 3400.001]]:
            with self.subTest(altitudes=altitudes):
                self.assertEqual(detect_level_segments(
                    self.samples([0, 10, 20, 30], altitudes)), [])

    def test_entire_interval_must_fit_even_when_endpoints_match(self):
        samples = self.samples([0, 10, 20, 30], [3300, 3501, 3300, 3300])
        self.assertEqual(detect_level_segments(samples), [])

    def test_median_not_start_altitude_or_range_alone(self):
        # The range is 150 ft, but the median is 3300: the high sample fails.
        samples = self.samples([0, 10, 20, 30], [3450, 3300, 3300, 3300])
        self.assertEqual(detect_level_segments(samples), [])

    def test_failed_median_check_can_qualify_at_later_endpoint(self):
        samples = self.samples(
            [0, 10, 20, 30, 40, 50, 60],
            [3300, 3300, 3300, 3450, 3375, 3375, 3375],
        )
        segment, = detect_level_segments(samples)
        self.assertEqual(segment.start.source_row, 1)
        self.assertEqual(segment.end.source_row, 7)
        self.assertEqual(segment.median_altitude_ft, 3375)

    def test_earliest_start_and_longest_end_override_later_overlapping_choice(self):
        samples = self.samples([0, 10, 20, 30, 40, 50, 60],
                               [3300, 3300, 3300, 3300, 3450, 3450, 3450])
        segment, = detect_level_segments(samples)
        self.assertEqual(segment.start.source_row, 1)
        self.assertEqual(segment.end.source_row, 4)

    def test_advance_start_and_find_multiple_non_overlapping_segments(self):
        samples = self.samples([0, 10, 20, 30, 40, 50, 60, 70, 80],
                               [4000, 3300, 3300, 3300, 3300, 3600, 3600, 3600, 3600])
        segments = detect_level_segments(samples)
        self.assertEqual([(s.start.source_row, s.end.source_row) for s in segments],
                         [(2, 5), (6, 9)])

    def test_elapsed_time_not_sample_count_and_slow_climb_is_allowed(self):
        samples = self.samples([0, 3, 17, 31], [3200, 3250, 3350, 3400])
        segment, = detect_level_segments(samples)
        self.assertEqual(segment.duration_seconds, 31)
        self.assertEqual(segment.median_altitude_ft, 3300)

    def test_known_break_is_not_bridged_and_break_sample_starts_new_block(self):
        samples = self.samples([0, 10, 20, 100, 110, 120, 130],
                               [3300] * 7, breaks=[3])
        segment, = detect_level_segments(samples)
        self.assertEqual(segment.start.source_row, 4)
        self.assertEqual(segment.end.source_row, 7)

    def test_missing_and_nonfinite_altitudes_split_blocks(self):
        for invalid in [None, float('nan'), float('inf'), -float('inf')]:
            with self.subTest(invalid=invalid):
                samples = self.samples([0, 10, 20, 30, 40, 50, 60],
                                       [3300, 3300, invalid, 3300, 3300, 3300, 3300])
                segment, = detect_level_segments(samples)
                self.assertEqual(segment.start.source_row, 4)

    def test_missing_or_naive_time_is_not_bridged(self):
        for invalid in [None, datetime(2026, 12, 15)]:
            with self.subTest(invalid=invalid):
                samples = self.samples([0, 10, 20, 30, 40], [3300] * 5)
                samples[2] = Sample(3, invalid, 3300)
                self.assertEqual(detect_level_segments(samples), [])

    def test_duplicate_or_reversed_time_starts_new_block(self):
        for offsets in [[0, 10, 10, 20, 30, 40], [0, 10, 5, 15, 25, 35]]:
            with self.subTest(offsets=offsets):
                segment, = detect_level_segments(self.samples(offsets, [3300] * 6))
                self.assertEqual(segment.start.source_row, 3)
                self.assertEqual(segment.duration_seconds, 30)

    def test_timezone_offsets_are_compared_as_instants(self):
        samples = [Sample(1, self.origin, 3300),
                   Sample(2, (self.origin + timedelta(seconds=30)).astimezone(
                       timezone(timedelta(hours=-4))), 3300)]
        segment, = detect_level_segments(samples)
        self.assertEqual(segment.duration_seconds, 30)

    def test_inputs_and_results_are_immutable_and_input_iterables_work(self):
        samples = self.samples([0, 15, 30], [3300] * 3)
        before = list(samples)
        segment, = detect_level_segments(iter(samples))
        self.assertEqual(samples, before)
        with self.assertRaises(FrozenInstanceError):
            samples[0].altitude_ft = 3400
        with self.assertRaises(FrozenInstanceError):
            segment.duration_seconds = 99


if __name__ == '__main__':
    unittest.main()
