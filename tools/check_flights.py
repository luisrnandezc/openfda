"""Dispatch short inspection and recording-report commands."""

import argparse
import hashlib
import json
from pathlib import Path
import platform
import sys

from tools import inspect_fr24_csv, inspect_fr24_kml
from tools.report_command import main as report_main


ROOT = Path(__file__).resolve().parent.parent


def summary(files):
    columns = ["File", "Rows", "Blanks", "Zero alt", "Max gap(s)", "Mismatches", "Issues"]
    rows = []
    for item in files:
        # Include unpaired rows in mismatch totals, not just compared pairs.
        mismatches = sum(item["csv_kml_mismatches_in_source_order"].values())
        mismatches += abs(item["rows"] - item["kml_route_points"])
        rows.append([item["file"], item["rows"], sum(item["missing_values"].values()),
                     item["zero_altitude_rows"], item["positive_interval_s"]["max"],
                     mismatches, sum(item["issues"].values())])
    formatted = [[str(value) for value in row] for row in [columns, *rows]]
    widths = [max(len(row[i]) for row in formatted) for i in range(len(columns))]
    for row in formatted:
        print("  ".join(value.ljust(width) for value, width in zip(row, widths)))
    print(f"\n{len(files)} recording(s), {sum(item['rows'] for item in files):,} samples.")
    print("Blanks = empty cells; mismatches = field differences plus unpaired rows.")
    print("Issues = audit findings, including raw direction 360; counts may overlap.")
    print("Max gap = longest observed sample interval, not proven missing-data duration.")


def inspection_main(argv=None):
    """Run the original CSV/KML inspection commands."""
    parser = argparse.ArgumentParser(
        description="Inspect FR24 recordings. Defaults to a CSV/KML comparison summary.",
        epilog=r"Examples: .\f | .\f 3 | .\f csv | .\f kml | .\f --save | .\f report [3]")
    parser.add_argument("target", nargs="?", default="summary",
                        help="summary, csv, kml, or recording number (e.g. 3)")
    parser.add_argument("--save", action="store_true", help="also save JSON under data/reports")
    parser.add_argument("--data", type=Path, default=ROOT / "data" / "real-flights-data",
                        help="alternative source directory")
    args = parser.parse_args(argv)
    mode = "kml" if args.target == "kml" else "csv"
    if args.target not in {"summary", "csv", "kml"} and not args.target.isdecimal():
        parser.error("Use summary, csv, kml, or a recording number")
    paths = ([args.data / f"Vuelo{int(args.target)}.csv"] if args.target.isdecimal()
             else sorted(args.data.glob(f"*.{mode}")))
    if not paths:
        parser.error(f"No .{mode} files found in {args.data}")
    inspector = inspect_fr24_kml if mode == "kml" else inspect_fr24_csv
    try:
        files = [inspector.inspect(path) for path in paths]
    except (OSError, ValueError, inspect_fr24_kml.ET.ParseError) as exc:
        parser.exit(1, f"Inspection failed: {exc}\n")
    report = {
        "command_report_version": 1, "mode": mode,
        "python_version": platform.python_version(),
        "source_directory": str(args.data.resolve()),
        "selection": args.target,
        "script_sha256": {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in [Path(__file__), Path(inspector.__file__)]
        },
        "unpaired_kml": sorted(path.name for path in args.data.glob("*.kml")
                               if not path.with_suffix(".csv").exists()) if mode == "csv" else [],
        "files": files,
    }
    output = json.dumps(report, indent=2)
    if args.target in {"csv", "kml"}:
        print(output)
    else:
        summary(files)
        if report["unpaired_kml"]:
            print("KML files without matching CSV: " + ", ".join(report["unpaired_kml"]))
    if args.save:
        suffix = f"-Vuelo{int(args.target)}" if args.target.isdecimal() else ""
        destination = ROOT / "data" / "reports" / f"{mode}-inspection{suffix}.json"
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(output + "\n", encoding="utf-8")
        except OSError as exc:
            parser.exit(1, f"Could not save report: {exc}\n")
        print(f"Saved: {destination}", file=sys.stderr)


def main(argv=None):
    """Route report commands separately while preserving inspection arguments."""
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv and argv[0] == "report":
        return report_main(argv[1:])
    return inspection_main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
