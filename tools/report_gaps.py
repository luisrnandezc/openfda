"""Gap metrics for one recording in original sample order; no interpolation."""

from datetime import datetime, timezone

from tools.report_settings import ReportSettings


def analyze_gaps(timestamps, settings: ReportSettings):
    """Accept aware datetimes or None, one entry per original source data row.

    Missing/invalid timestamps never get bridged. Reversals or unknown times
    withhold recording-level percentages, rather than reporting partial coverage
    as complete. Duplicate times are counted; they add zero elapsed time.
    """
    times = []
    invalid_rows = []
    for row, value in enumerate(timestamps, start=1):
        if not isinstance(value, datetime) or value.utcoffset() is None:
            invalid_rows.append(row)
            times.append(None)
        else:
            times.append(value.astimezone(timezone.utc))

    intervals = []
    reversed_rows = []
    duplicate_rows = []
    for row, (start, end) in enumerate(zip(times, times[1:]), start=1):
        if start is None or end is None:
            continue
        seconds = (end-start).total_seconds()
        if seconds < 0:
            reversed_rows.append([row, row+1])
        elif seconds == 0:
            duplicate_rows.append([row, row+1])
        else:
            intervals.append({"start_data_row": row, "end_data_row": row+1,
                              "start_utc": start.isoformat(), "end_utc": end.isoformat(),
                              "duration_seconds": seconds})

    reason = None
    if len(times) < 2:
        reason = "fewer_than_two_samples"
    elif invalid_rows:
        reason = "missing_or_invalid_timestamps"
    elif reversed_rows:
        reason = "timestamps_out_of_order"
    elif times[-1] == times[0]:
        reason = "zero_recording_span"
    span = (times[-1]-times[0]).total_seconds() if reason is None else None
    metrics = []
    for threshold in settings.gap_thresholds_seconds:
        selected = [item for item in intervals if item["duration_seconds"] > threshold]
        duration = sum(item["duration_seconds"] for item in selected)
        metrics.append({
            "threshold_seconds": threshold,
            "interval_count": len(selected),
            "long_interval_seconds": duration,
            "long_interval_time_percentage": 100 * duration / span if span else None,
            "intervals": selected,
        })
    return {
        "sample_count": len(times), 
        "recording_span_seconds": span,
        "invalid_timestamp_data_rows": invalid_rows,
        "reversed_interval_data_rows": reversed_rows,
        "duplicate_interval_data_rows": duplicate_rows,
        "percentage_unavailable_reason": reason,
        "threshold_metrics": metrics,
    }
