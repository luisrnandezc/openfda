"""Render recording-report data as a self-contained, script-free HTML document."""

from collections import Counter
from html import escape
import hashlib
import json
from pathlib import Path
from string import Template


STYLESHEET_PATH = Path(__file__).resolve().parent.parent / "static" / "css" / "recording-report.css"
TEMPLATE_PATH = Path(__file__).resolve().parent.parent / "templates" / "recording-report.html"


def _text(value):
    return escape(str(value), quote=True)


def _json(value):
    return _text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False))


def _number(value):
    if value is None:
        return "Unavailable"
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def _percentage(value):
    if value is None:
        return "Unavailable"
    return "&lt;0.01%" if 0 < value < .01 else f"{value:.2f}%"


def _table(headers, rows, caption):
    head = "".join(f'<th scope="col">{_text(item)}</th>' for item in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return f'<div class="table-wrap"><table><caption>{_text(caption)}</caption><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def render_recording_html(report):
    """Return HTML without modifying the report, recalculating metrics, or writing files."""
    if report.get("report_schema_version") != 1:
        raise ValueError("Unsupported recording report schema version")
    stylesheet_bytes = STYLESHEET_PATH.read_bytes()
    css = stylesheet_bytes.decode("utf-8")
    template_bytes = TEMPLATE_PATH.read_bytes()
    template = Template(template_bytes.decode("utf-8"))
    samples = report["samples"]
    by_row = {sample["source"]["data_row"]: sample for sample in samples}
    findings = report["findings"]
    levels = Counter(item["level"] for item in findings)
    gaps = report["gaps"]
    source = report["source"]
    times = [sample["normalized"]["timestamp_utc"] for sample in samples]
    start = times[0] if times and times[0] else "Unavailable"
    end = times[-1] if times and times[-1] else "Unavailable"
    cards = "".join(f'<div class="card"><span>{label}</span><strong>{count:,}</strong></div>' for label, count in [
        ("Recorded samples", report["sample_count"]), ("Findings for review", levels["review"]),
        ("Informational findings", levels["info"])])
    quality_rows = []
    for field, metrics in report["field_quality"].items():
        cells = [_text(field)]
        for kind in ("missing", "invalid", "valid", "zero"):
            count = metrics[f"{kind}_count"]
            cells.append("Not applicable" if count is None else
                         f'{count:,} <span class="muted">({_percentage(metrics[f"{kind}_percentage"])})</span>')
        quality_rows.append(cells)
    quality = _table(["Source field", "Missing", "Invalid", "Valid", "Zero (subset of valid)"],
                     quality_rows, "Counts and percentages use all recorded data rows as the denominator.")
    gap_rows = [[_number(item["threshold_seconds"]), str(item["interval_count"]),
                 _number(item["long_interval_seconds"]), _percentage(item["long_interval_time_percentage"])]
                for item in gaps["threshold_metrics"]]
    gap_table = _table(["Threshold (s), strictly greater", "Interval count", "Time in long intervals (s)",
                        "Time within long intervals (%)"], gap_rows,
                       "Each threshold is evaluated independently; rows overlap and must not be added together.")
    reason = gaps["percentage_unavailable_reason"]
    gap_note = (f'<p class="notice">Recording-level percentages are unavailable: '
                f'{_text(reason.replace("_", " "))}. Listed intervals cover only known adjacent timestamps.</p>'
                if reason else "")
    finding_rows = []
    referenced = set()
    for item in findings:
        rows = item["data_rows"]
        referenced.update(rows)
        links = ", ".join(f'<a href="#row-{int(row)}">{int(row)}</a>' for row in rows)
        badge = "review" if item["level"] == "review" else ""
        label = f'<span class="badge {badge}">{_text(item["level"])}</span>'
        label += f'<span class="finding-name">{_text(item["code"].replace("_", " "))}</span>'
        if item["field"]:
            label += f'<span class="muted">{_text(item["field"])}</span>'
        evidence = f'<details><summary>Supporting values</summary><pre>{_json(item["evidence"])}</pre></details>'
        finding_rows.append([label, links, _text(item["explanation"]) + evidence,
                             _text(item["analytical_effect"])])
    finding_table = (_table(["Finding", "Data rows", "Observation and evidence", "Analytical consequence"],
                            finding_rows, "Review and information labels describe data findings, not operational severity.")
                     if findings else '<p>No findings under the currently implemented checks. This is not a safety assessment.</p>')
    records = []
    for row in sorted(referenced):
        sample = by_row[row]
        loc = sample["source"]
        records.append(f'<div class="source-record" id="row-{int(row)}"><strong>Data row {int(row)}</strong>'
                       f' · CSV lines {int(loc["csv_line_start"])}–{int(loc["csv_line_end"])}'
                       f'<details><summary>Raw fields and original record values</summary>'
                       f'<pre>{_json({"fields": sample["raw_fields"], "values": sample["raw_values"]})}</pre></details></div>')
    renderer_hash = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    # Scalars are escaped; HTML fragments above contain escaped source values.
    # substitute() fails on missing placeholders instead of silently omitting them.
    return template.substitute(
        source_name=_text(source["file"]), stylesheet=f"<style>{css}</style>", cards=cards,
        start_utc=_text(start), end_utc=_text(end),
        span_seconds=_number(gaps["recording_span_seconds"]),
        source_bytes=f"{source['bytes']:,}", quality_table=quality,
        gap_note=gap_note, gap_table=gap_table, finding_table=finding_table,
        source_records="".join(records) if records else '<p>No source rows are referenced by findings.</p>',
        effective_settings=_json(report["effective_settings"]),
        interpretation=_json(report["interpretation"]),
        provenance=_json({
            "report_schema_version": report["report_schema_version"],
            "source": source, "implementation_sha256": report["implementation_sha256"],
            "renderer_sha256": renderer_hash,
            "stylesheet_sha256": hashlib.sha256(stylesheet_bytes).hexdigest(),
            "template_sha256": hashlib.sha256(template_bytes).hexdigest(),
        }),
    )
