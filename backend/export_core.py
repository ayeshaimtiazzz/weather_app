"""
export_core.py

Turn saved records into JSON, CSV, XML, Markdown or PDF (bytes).
NO FastAPI code here; export.py serves these as file downloads.
"""

import csv
import io
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

APP_NAME = "Weather App by Ayesha Imtiaz"
# Open-Meteo data is CC BY 4.0, which asks for attribution
DATA_SOURCE = "Weather data by Open-Meteo.com (CC BY 4.0)"

RECORD_FIELDS = (
    "id", "location_input", "location_name", "country", "display_name",
    "latitude", "longitude", "start_date", "end_date", "units",
    "created_at", "updated_at",
)
DAY_FIELDS = ("date", "temp_min", "temp_max", "temp_mean")

# format -> (media type, file extension)
FORMATS = {
    "json": ("application/json", "json"),
    "csv": ("text/csv; charset=utf-8", "csv"),
    "xml": ("application/xml", "xml"),
    "md": ("text/markdown; charset=utf-8", "md"),
    "pdf": ("application/pdf", "pdf"),
}


# --------------------------------------------------
# HELPERS
# --------------------------------------------------

def now_utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def unit_symbol(units):
    return "°F" if units == "imperial" else "°C"


def summarize(record):
    """Lowest, highest and average temperature of one record."""
    temps = record.get("temperatures") or []
    lows = [t["temp_min"] for t in temps if t.get("temp_min") is not None]
    highs = [t["temp_max"] for t in temps if t.get("temp_max") is not None]
    means = [t["temp_mean"] for t in temps if t.get("temp_mean") is not None]
    return {
        "days": len(temps),
        "lowest": min(lows) if lows else None,
        "highest": max(highs) if highs else None,
        "average": round(sum(means) / len(means), 1) if means else None,
    }


def number(value):
    """Temperatures for text formats: one decimal, '-' when missing."""
    return "-" if value is None else f"{value:.1f}"


def days_text(count):
    return f"{count} day" if count == 1 else f"{count} days"


def title_of(record):
    parts = [record.get("location_name"), record.get("country")]
    return ", ".join(p for p in parts if p and p != "Unknown") or "Saved location"


# --------------------------------------------------
# JSON
# --------------------------------------------------

def to_json(records, exported_at):
    payload = {
        "exported_at": exported_at,
        "source": DATA_SOURCE,
        "count": len(records),
        "records": [
            {**{f: r.get(f) for f in RECORD_FIELDS},
             "summary": summarize(r),
             "temperatures": [{f: t.get(f) for f in DAY_FIELDS}
                              for t in r.get("temperatures") or []]}
            for r in records
        ],
    }
    return json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")


# --------------------------------------------------
# CSV (one row per day, so it opens as a flat table in Excel)
# --------------------------------------------------

def safe_cell(value):
    """
    Stop spreadsheet formula injection: user text such as
    '=HYPERLINK(...)' would run as a formula in Excel. Numbers are left as
    they are, so negative temperatures stay numbers.
    """
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def to_csv(records, exported_at):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(("record_id",) + RECORD_FIELDS[1:] + DAY_FIELDS)
    for r in records:
        base = [safe_cell(r.get(f)) for f in RECORD_FIELDS]
        for t in r.get("temperatures") or [{}]:
            writer.writerow(base + [t.get(f) for f in DAY_FIELDS])
    # The BOM tells Excel the file is UTF-8 (for °, ü, and non-Latin names)
    return ("﻿" + out.getvalue()).encode("utf-8")


# --------------------------------------------------
# XML
# --------------------------------------------------

def to_xml(records, exported_at):
    root = ET.Element("weather_records", {
        "exported_at": exported_at, "count": str(len(records)),
        "source": DATA_SOURCE,
    })
    for r in records:
        record = ET.SubElement(root, "record", {"id": str(r.get("id"))})
        for field in RECORD_FIELDS[1:]:
            value = r.get(field)
            ET.SubElement(record, field).text = "" if value is None else str(value)

        summary = {k: str(v) for k, v in summarize(r).items() if v is not None}
        ET.SubElement(record, "summary", summary)

        days = ET.SubElement(record, "temperatures")
        for t in r.get("temperatures") or []:
            ET.SubElement(days, "day", {
                f: str(t[f]) for f in DAY_FIELDS if t.get(f) is not None
            })

    ET.indent(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


# --------------------------------------------------
# MARKDOWN
# --------------------------------------------------

def md(text):
    """Escape Markdown symbols in user text, and keep it on one line."""
    text = re.sub(r"\s+", " ", str(text if text is not None else "-"))
    return re.sub(r"([\\`*_{}\[\]<>#|!])", r"\\\1", text)


def to_markdown(records, exported_at):
    lines = [
        "# Weather records export",
        "",
        f"Exported {exported_at} · {len(records)} record(s)",
        "",
    ]
    if not records:
        lines += ["No records saved yet.", ""]

    for r in records:
        symbol = unit_symbol(r.get("units"))
        s = summarize(r)
        lines += [
            f"## {r.get('id')}. {md(title_of(r))}",
            "",
            f"- **Searched for:** {md(r.get('location_input'))}",
            f"- **Full address:** {md(r.get('display_name'))}",
            f"- **Coordinates:** {r.get('latitude')}, {r.get('longitude')}",
            f"- **Dates:** {r.get('start_date')} to {r.get('end_date')} ({days_text(s['days'])})",
            f"- **Units:** {r.get('units')} ({symbol})",
            f"- **Lowest / highest / average:** {number(s['lowest'])} / "
            f"{number(s['highest'])} / {number(s['average'])} {symbol}",
            f"- **Saved:** {r.get('created_at')} (updated {r.get('updated_at')})",
            "",
            f"| Date | Min ({symbol}) | Max ({symbol}) | Mean ({symbol}) |",
            "|---|---:|---:|---:|",
        ]
        for t in r.get("temperatures") or []:
            lines.append(f"| {t.get('date')} | {number(t.get('temp_min'))} | "
                         f"{number(t.get('temp_max'))} | {number(t.get('temp_mean'))} |")
        lines.append("")

    lines += ["---", f"*{APP_NAME}. {DATA_SOURCE}.*", ""]
    return "\n".join(lines).encode("utf-8")


# --------------------------------------------------
# PDF
# --------------------------------------------------

def to_pdf(records, exported_at):
    buffer = io.BytesIO()
    margin = 18 * mm
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, title="Weather records export", author=APP_NAME,
        leftMargin=margin, rightMargin=margin, topMargin=margin, bottomMargin=20 * mm,
    )
    styles = getSampleStyleSheet()
    small = styles["BodyText"].clone("small", fontSize=9, leading=11)
    width = A4[0] - 2 * margin

    def p(text, style=small):
        # Paragraph reads simple markup, so user text must be escaped
        return Paragraph(escape("-" if text is None else str(text)), style)

    story = [
        Paragraph("Weather records export", styles["Title"]),
        p(f"Exported {exported_at} · {len(records)} record(s)", styles["Normal"]),
        Spacer(1, 6 * mm),
    ]
    if not records:
        story.append(p("No records saved yet.", styles["Normal"]))

    for r in records:
        symbol = unit_symbol(r.get("units"))
        s = summarize(r)
        story.append(p(f"{r.get('id')}. {title_of(r)}", styles["Heading2"]))

        info = [
            ("Searched for", r.get("location_input")),
            ("Full address", r.get("display_name")),
            ("Coordinates", f"{r.get('latitude')}, {r.get('longitude')}"),
            ("Dates", f"{r.get('start_date')} to {r.get('end_date')} ({days_text(s['days'])})"),
            ("Units", f"{r.get('units')} ({symbol})"),
            ("Lowest / highest / average",
             f"{number(s['lowest'])} / {number(s['highest'])} / "
             f"{number(s['average'])} {symbol}"),
            ("Saved", f"{r.get('created_at')} (updated {r.get('updated_at')})"),
        ]
        info_table = Table([[p(k), p(v)] for k, v in info],
                           colWidths=[42 * mm, width - 42 * mm], hAlign="LEFT")
        info_table.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TEXTCOLOR", (0, 0), (0, -1), colors.grey),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
            ("TOPPADDING", (0, 0), (-1, -1), 1),
        ]))
        story += [info_table, Spacer(1, 3 * mm)]

        rows = [["Date", f"Min ({symbol})", f"Max ({symbol})", f"Mean ({symbol})"]]
        rows += [[t.get("date"), number(t.get("temp_min")),
                  number(t.get("temp_max")), number(t.get("temp_mean"))]
                 for t in r.get("temperatures") or []]
        days = Table(rows, colWidths=[40 * mm, 30 * mm, 30 * mm, 30 * mm],
                     repeatRows=1, hAlign="LEFT")
        days.setStyle(TableStyle([
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f4e79")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1),
             [colors.white, colors.HexColor("#eef3f8")]),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c8d3df")),
        ]))
        story += [days, Spacer(1, 8 * mm)]

    def footer(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.grey)
        canvas.drawString(margin, 10 * mm, f"{APP_NAME}. {DATA_SOURCE}.")
        canvas.drawRightString(A4[0] - margin, 10 * mm, f"Page {document.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


# --------------------------------------------------
# ENTRY POINT
# --------------------------------------------------

WRITERS = {"json": to_json, "csv": to_csv, "xml": to_xml,
           "md": to_markdown, "pdf": to_pdf}


def export_records(records, fmt):
    """Returns (bytes, media type, file extension)."""
    media_type, extension = FORMATS[fmt]
    return WRITERS[fmt](records, now_utc()), media_type, extension