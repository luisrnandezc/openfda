"""Select recording inputs and write quality-report files."""

import json
from pathlib import Path

from tools.recording_report import build_recording_report
from tools.report_html import render_recording_html
from tools.report_settings import ReportSettings


def select_recordings(directory: Path, recording: int | None = None) -> list[Path]:
    """Select top-level CSVs, or one Vuelo-numbered CSV; never recurse."""
    directory = Path(directory)
    if recording is not None:
        if recording < 1:
            raise ValueError("Recording number must be positive")
        path = directory / f"Vuelo{recording}.csv"
        if not path.is_file():
            raise FileNotFoundError(f"Recording not found: {path}")
        return [path]
    paths = sorted(directory.glob("*.csv"))
    if not paths:
        raise FileNotFoundError(f"No top-level CSV files found in {directory}")
    return paths


def write_recording_report(source: Path, output: Path, settings: ReportSettings) -> tuple[Path, Path]:
    """Generate HTML and JSON from the same report data; replace prior outputs.

    Build and serialize both documents before writing. Original recordings are
    never changed. Filesystem write failures propagate to the caller; this pair
    of output files is not a transaction.
    """
    source, output = Path(source), Path(output)
    report = build_recording_report(source, settings)
    html = render_recording_html(report)
    data = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    html_path = output / f"{source.stem}.html"
    json_path = output / f"{source.stem}.json"
    output.mkdir(parents=True, exist_ok=True)
    html_path.write_text(html, encoding="utf-8")
    json_path.write_text(data, encoding="utf-8")
    return html_path, json_path
