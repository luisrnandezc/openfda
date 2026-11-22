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

On other operating systems, use `python tools/check_flights.py` with the same
arguments.

## Reporting tool: first implementation chunk

The reporting foundation is separate from the existing inspection commands.
HTML generation and `f report` are not implemented in this chunk.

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

Next chunk: connect these calculations and field-quality findings to a recording
report model, before adding the HTML renderer. Existing `f` command behavior is
unchanged; it does not consume `settings.json` yet.
