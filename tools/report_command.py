"""CLI for generating recording-quality reports; no browser or UI side effects."""

import argparse
import csv
from pathlib import Path
import sys

from tools.report_files import select_recordings, write_recording_report
from tools.report_settings import DEFAULT_SETTINGS_PATH, load_settings


ROOT = Path(__file__).resolve().parent.parent


def _recording_number(text: str) -> int:
    """Parse a positive recording number for argparse."""
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Recording number must be a positive integer") from exc
    if value < 1:
        raise argparse.ArgumentTypeError("Recording number must be a positive integer")
    return value


def main(argv=None) -> int:
    """Generate selected reports and return a nonzero status on the first failure."""
    parser = argparse.ArgumentParser(
        prog="f report", description="Generate HTML and JSON recording-quality reports.")
    parser.add_argument("recording", nargs="?", type=_recording_number,
                        help="Vuelo recording number; omit to process all top-level CSVs")
    parser.add_argument("--data", type=Path, default=ROOT / "data" / "real-flights-data",
                        help="source directory")
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "reports",
                        help="directory for generated HTML and JSON")
    parser.add_argument("--settings", type=Path, default=DEFAULT_SETTINGS_PATH,
                        help="JSON settings file; defaults to the project's settings.json")
    args = parser.parse_args(argv)
    try:
        settings = load_settings(args.settings)
        sources = select_recordings(args.data, args.recording)
        for source in sources:
            print(f"Processing: {source}", flush=True)
            for path in write_recording_report(source, args.output, settings):
                print(f"Saved: {path.resolve()}", flush=True)
    except (OSError, ValueError, csv.Error, KeyError) as exc:
        print(f"Report generation stopped: {exc}\nAny completed output files remain on disk.",
              file=sys.stderr)
        return 1
    print(f"Generated {len(sources)} recording report(s).")
    return 0
