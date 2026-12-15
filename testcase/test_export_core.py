"""Offline tests for export_core.py. No FastAPI or internet needed."""

import csv
import io
import json
import xml.etree.ElementTree as ET

import pytest

import export_core as ex

EXPORTED_AT = "2026-12-04T18:00:00+00:00"


def record(record_id=1, **changes):
    base = {
        "id": record_id,
        # User-typed text: a spreadsheet formula and Markdown/XML symbols
        "location_input": "=HYPERLINK(\"http://evil\")",
        "location_name": "Zürich",
        "country": "Switzerland",
        "display_name": "Zürich | <Kanton> & *Schweiz*",
        "latitude": 47.37, "longitude": 8.54,
        "start_date": "2026-12-01", "end_date": "2026-12-02",
        "units": "metric",
        "created_at": "2026-12-04T10:00:00+00:00",
        "updated_at": "2026-12-04T10:00:00+00:00",
        "temperatures": [
            {"date": "2026-12-01", "temp_min": -3.5, "temp_max": 4.0, "temp_mean": 0.2},
            {"date": "2026-12-02", "temp_min": -1.0, "temp_max": 6.0, "temp_mean": None},
        ],
    }
    return {**base, **changes}


RECORDS = [record(1), record(2, units="imperial", location_input="Lahore")]


def test_summary():
    s = ex.summarize(record())
    assert s == {"days": 2, "lowest": -3.5, "highest": 6.0, "average": 0.2}


def test_json():
    data = json.loads(ex.to_json(RECORDS, EXPORTED_AT))
    assert data["count"] == 2
    assert data["records"][0]["location_name"] == "Zürich"
    assert data["records"][0]["temperatures"][1]["temp_mean"] is None
    assert data["records"][0]["summary"]["lowest"] == -3.5


def test_csv_one_row_per_day_and_formula_safe():
    text = ex.to_csv(RECORDS, EXPORTED_AT).decode("utf-8")
    assert text.startswith("﻿")                      # Excel reads UTF-8
    rows = list(csv.DictReader(io.StringIO(text.lstrip("﻿"))))
    assert len(rows) == 4                                 # 2 records x 2 days
    assert rows[0]["location_input"].startswith("'=")     # formula disabled
    assert rows[0]["temp_min"] == "-3.5"                  # numbers untouched
    assert rows[1]["temp_mean"] == ""
    assert rows[2]["record_id"] == "2"


def test_xml_is_valid_and_escaped():
    root = ET.fromstring(ex.to_xml(RECORDS, EXPORTED_AT))
    assert root.get("count") == "2"
    first = root.find("record")
    assert first.findtext("display_name") == "Zürich | <Kanton> & *Schweiz*"
    days = first.find("temperatures").findall("day")
    assert days[0].get("temp_min") == "-3.5"
    assert days[1].get("temp_mean") is None               # missing, not "None"


def test_markdown_escapes_user_text():
    text = ex.to_markdown(RECORDS, EXPORTED_AT).decode("utf-8")
    assert "## 1. Zürich, Switzerland" in text
    assert r"Zürich \| \<Kanton\> & \*Schweiz\*" in text  # cannot break the page
    assert "| 2026-12-01 | -3.5 | 4.0 | 0.2 |" in text
    assert "| 2026-12-02 | -1.0 | 6.0 | - |" in text
    assert "(°F)" in text                                 # imperial record


def test_pdf():
    content = ex.to_pdf(RECORDS, EXPORTED_AT)
    assert content.startswith(b"%PDF")
    pypdf = pytest.importorskip("pypdf")                  # optional text check
    text = "".join(page.extract_text() for page in pypdf.PdfReader(io.BytesIO(content)).pages)
    assert "Weather records export" in text
    assert "Zürich" in text and "-3.5" in text


def test_pdf_with_many_days_spans_pages():
    days = [{"date": f"2026-{m:02d}-{d:02d}", "temp_min": 1.0,
             "temp_max": 2.0, "temp_mean": 1.5}
            for m in range(1, 13) for d in range(1, 29)]
    content = ex.to_pdf([record(temperatures=days)], EXPORTED_AT)
    pypdf = pytest.importorskip("pypdf")
    assert len(pypdf.PdfReader(io.BytesIO(content)).pages) > 1


@pytest.mark.parametrize("fmt", ["json", "csv", "xml", "md", "pdf"])
def test_every_format_handles_no_records(fmt):
    content, media_type, extension = ex.export_records([], fmt)
    assert content and extension in ("json", "csv", "xml", "md", "pdf")