# openFDA

Python tools for retrospective flight-data analysis. Current implementation:
read-only inspection of FR24 CSV/KML exports. See `docs/` for the project briefs,
input contract, and source findings.

## Short commands in the VS Code terminal

Open the project folder and use its PowerShell terminal. Python must be available
as `python`; no extra packages or installation are needed for these inspections.
Place matching files such as `Vuelo1.csv` and `Vuelo1.kml` in
`data/real-flights-data/`.

| Command | Result |
| --- | --- |
| `.\f` | Show a summary for all CSV/KML pairs. |
| `.\f 3` | Show a summary for `Vuelo3.csv` and its matching KML. |
| `.\f csv` | Show the full CSV/KML comparison as JSON. |
| `.\f kml` | Show the full KML audit as JSON. |
| `.\f --save` | Show the summary and save `data/reports/csv-inspection.json`. |
| `.\f 3 --save` | Check recording 3 and save `data/reports/csv-inspection-Vuelo3.json`. |
| `.\f kml --save` | Show and save the KML audit as `data/reports/kml-inspection.json`. |
| `.\f report 3` | Generate `data/reports/Vuelo3.html` and `Vuelo3.json`. |
| `.\f report` | Generate one HTML/JSON pair for every top-level CSV. |
| `.\f report --help` | Show quality-report options. |
| `.\f --help` | Show command options. |

Saved reports are replaced when the same command is saved again. Original
recordings are read without modification. Recordings and generated reports stay
outside Git history. Each report records source and script hashes. The wrapper
uses a `command_report_version` envelope; per-file findings come from the existing
inspectors. Existing reports in `docs/` are historical snapshots, and are not
overwritten by these commands.

Summary columns include empty cells, zero altitudes, longest sampling interval,
CSV/KML field mismatches plus unpaired rows, and audit issue counts. Multiple
findings may affect one row. Zero values are not blanks. A raw direction of 360
currently counts as an audit issue. These tools do not yet implement airport
context, configurable gap percentages, or automatic flight exclusion.

The launcher works from any PowerShell terminal when called with its path. Its
default data directory is relative to the project, not the terminal's directory.
For another data directory, use `.\f --data "C:\path\to\recordings"`.

On other operating systems, use `python f.py` or `python -m tools.check_flights`
from the project root with the same arguments. `f.cmd` calls the root `f.py`
entry point so package imports work even when the launcher is called from another
directory. Relative option paths are resolved from the terminal's current directory.

## Reporting tool: first implementation chunk

The reporting foundation is separate from the original inspection commands.
Quality-report generation uses it through `f report` (see below).

Edit the central `settings.json` to configure `gap_thresholds_seconds`.
The initial values `[15, 30, 60]` are exploratory comparisons, not flight-exclusion
or operational safety thresholds. Values must be finite positive numbers, in
strictly increasing order. `schema_version` must stay at `1`. Unknown/missing
keys, duplicate keys, and invalid values produce errors instead of silent defaults.
Additional settings will be introduced as their features are implemented.

`tools/report_settings.py` loads and validates the settings.
`tools/report_gaps.py` computes each threshold's interval count, total long-interval
time, percentage, and source-row locations. The calculation is:

```text
100 * sum(intervals strictly longer than threshold) / (last time - first time)
```

The whole qualifying interval is counted. This describes time within long sampling
intervals, not the percentage of missing reports. Data rows are numbered from 1
after the header. Missing/invalid timestamps are not bridged. Reversed timestamps
or unknown times withhold the recording-level percentage; known adjacent intervals
are still listed. Duplicate timestamps add zero elapsed time and are reported.
Insufficient samples or a zero recording span have no percentage.

Acceptance tests cover the agreed 180-second interval in a 600-second recording
(30%), exact threshold boundaries, multiple thresholds, missing/reversed/duplicate
timestamps, timezone offsets, and invalid settings. Run:

```powershell
python -m unittest discover -s tests -v
```

## Reporting tool: recording-quality data

`tools/recording_report.py` provides `build_recording_report(path, settings=None)`.
It reads one CSV independently of KML, using the inspected FR24 header/profile.
When settings are omitted, it loads the central `settings.json`. It returns a
JSON-serializable dictionary without writing files:

- Source file identity, effective settings, implementation hashes, and explicit
  field interpretations: barometric altitude, ground speed, and true-north track.
- Every original record, raw fields, physical CSV line locations, and parsed
  values in metres, metres/second, degrees, and UTC. Data-row numbers start at 1
  after the header; multiline records retain their physical line range.
- Per-field missing, invalid, valid, and zero counts and percentages. The
  denominator is all data records. Missing/invalid/valid are disjoint; zeros are
  a subset of valid numeric values. Non-numeric fields have no zero metric.
  Syntactic validity does not establish measurement accuracy or analytical fitness.
- Gap metrics and structured findings with codes, source rows, explanations,
  supporting values, and analytical consequences. A long interval is listed once
  as a finding even if it exceeds several configured thresholds.

Each field is checked independently. Bad position data does not discard valid
altitude or time. Records with the wrong column count are preserved, but their
normalized values are withheld. Empty records are retained and diagnosed; malformed
CSV quoting or an unsupported header raises an error instead of guessing.

Both `Timestamp` and `UTC` must be valid and agree before a sample supplies timing.
There is no fallback or bridging over missing/conflicting times. Zero altitude
is retained with `altitude_usable=false` and a review finding; this is the proposed
conservative policy, not a confirmed explanation of the value. Zero ground speed
is informational. Track 360 normalizes to 0 with a traceable informational finding.
Negative barometric altitudes are not rejected solely for being negative.

This builder supports only the inspected CSV profile; its field meanings and units
must not be assumed for unrelated CSVs. Airport context, interpolation, flight
exclusion, and safety judgments are not applied.

## Reporting tool: HTML renderer

`tools/report_html.py` provides `render_recording_html(report)`. It accepts the
dictionary produced by the recording report builder and returns a complete HTML
string. It does not read flight data, change metrics, mutate the report, or write
files. Edit the page layout in `templates/recording-report.html` and styles in
`static/css/recording-report.css`. The renderer reads both at generation time,
substitutes formatted/escaped content using Python's standard-library
`string.Template`, and embeds the CSS to keep each report self-contained.
Repeated table rows and finding fragments are formatted by the renderer.
Template placeholders use `${name}`; missing placeholders raise errors. Source
text is escaped by the renderer before substitution. Both asset hashes are
included in provenance. Regenerate a report to apply layout or style changes.
There are no scripts, external fonts, or network resources.

The page includes an overview, field-quality table, per-threshold gap metrics,
detailed findings, referenced raw source records, effective settings, assumptions,
and source/implementation hashes. Finding row links lead to original values and
physical CSV line locations. Supporting evidence can be expanded using native
HTML details controls. Source-derived text is escaped before insertion into HTML.

Unavailable gap percentages show their reason instead of zero. Threshold rows
are independent and must not be summed. Labels distinguish informational findings
from findings requiring review; neither is an operational safety classification.
No overall score or automatic acceptance/rejection is presented.

For a manual preview from the project root (developer-level API, before CLI integration):

```python
from pathlib import Path
from tools.recording_report import build_recording_report
from tools.report_html import render_recording_html

report = build_recording_report("data/real-flights-data/Vuelo2.csv")
output = Path("data/reports/preview/Vuelo2.html")
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text(render_recording_html(report), encoding="utf-8")
```

Run this in a Python session, then open the resulting HTML in a browser. Preview
files remain in the ignored results directory. Synthetic tests cover escaping,
source links, metrics, absent timing, empty reports, and deterministic rendering.

## Generating recording-quality reports

```powershell
.\f report 3
.\f report
```

Reports are saved automatically; `--save` is only needed by the older inspection
commands. Quality reports use CSV alone and do not require a matching KML. Output
files use the source filename stem, for example `Vuelo3.html` and `Vuelo3.json`.
Open the HTML in a browser. Re-running a command replaces its matching output
files; it does not clear other reports or change recordings. The JSON and HTML
are generated from the same report data. JSON includes original sample values;
all default outputs remain under the ignored `data/reports/` directory.

`settings.json` at the project root is the default configuration. Optional paths:

```powershell
.\f report 3 --settings settings.json
.\f report --data "C:\path\to\recordings" --output data/reports
```

Configuration is validated once per run. A batch selects only top-level `.csv`
files, in filename order. The command prints each completed output path and stops
with a nonzero exit status on the first error, keeping completed reports. A pair
of output writes is not transactional: an output-directory/write failure can
leave one file written. Invalid input or rendering errors are detected before
either output is written for that recording.

The CLI is in `tools/report_command.py`; selection and file writing are in
`tools/report_files.py`. These delegate analysis and rendering to the existing
modules. Original inspection commands retain their previous behavior and do not
use the quality-report settings. Batch index pages and charts remain future chunks.

## Level-flight segmentation: first implementation

The `segmentation` package works with immutable `Sample` dataclasses, independently
of CSV readers and report generation. Each sample retains its one-based original
data-row number, timezone-aware timestamp, altitude in feet, and optional
`break_before` marker. Altitudes must use a consistent vertical reference.

`detect_level_segments(samples)` returns immutable `Segment` objects with endpoint
samples, sample count, elapsed duration, median altitude, and altitude extrema.
The accepted criterion is at least 30 elapsed seconds with every altitude within
plus or minus 100 feet of the segment's median. Both boundaries are inclusive.
The median weights observations equally, not by the time between them.

Selection follows source order: choose the earliest qualifying start, then the
longest qualifying interval beginning there. Resume at the next sample after its
endpoint. This deterministic policy does not maximize total level-flight time.
A failed median check does not end the search because later samples can change
the median. A range greater than 200 feet safely ends extension of that start:
the range cannot shrink and no median could satisfy the criterion.

Missing/non-finite altitudes and missing/timezone-naive timestamps end a block
and are excluded. Duplicate or reversed times and explicit break markers start
a new block at the affected usable sample. Data is never sorted or interpolated.
The caller must supply airborne observations and mark known gaps/repositionings;
the detector does not infer ground state or impose a sampling-gap threshold.
Removing ground samples must not silently join separate airborne runs.

For example, after preparing one continuous airborne block:

```python
from segmentation import Sample, detect_level_segments

samples = [
    Sample(source_row=row_number, timestamp=timestamp, altitude_ft=altitude)
    for row_number, timestamp, altitude in prepared_observations
]
segments = detect_level_segments(samples)
```

Samples outside selected intervals remain unclassified. Slow climbs/descents can
qualify under this initial rule; no trend condition is applied. Original CSVs
remain unchanged. There is no segmentation CLI or CSV adapter yet.

Acceptance tests cover exact duration/altitude boundaries, median shifts,
overlapping candidates, multiple segments, invalid data, continuity breaks,
irregular sampling, timezone offsets, and input immutability. Run them with the
same `python -m unittest discover -s tests -v` command used above.
