"""Offline endpoint tests for /export. Uses a temporary database and fake APIs."""

import csv
import io
import json
import xml.etree.ElementTree as ET

import pytest
import requests
from fastapi.testclient import TestClient

import database
import server
import weather_core
from testcase.test_records import day, fake_get

client = TestClient(server.app)


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(database, "DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setattr(requests, "get", fake_get)
    weather_core.LOCATION_CACHE._data.clear()


@pytest.fixture
def ids():
    """Two saved records: 3 days and 2 days."""
    made = [
        client.post("/records", json={"location": "Lahore",
                                      "start_date": day(-2), "end_date": day(0)}),
        client.post("/records", json={"location": "Lahore", "units": "imperial",
                                      "start_date": day(-1), "end_date": day(0)}),
    ]
    assert all(r.status_code == 201 for r in made)
    return [r.json()["id"] for r in made]


@pytest.mark.parametrize("fmt, media_type", [
    ("json", "application/json"),
    ("csv", "text/csv"),
    ("xml", "application/xml"),
    ("md", "text/markdown"),
    ("pdf", "application/pdf"),
])
def test_every_format_downloads(ids, fmt, media_type):
    response = client.get("/export/records", params={"format": fmt})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith(media_type)
    disposition = response.headers["content-disposition"]
    assert disposition.startswith("attachment;") and f'.{fmt}"' in disposition
    assert response.content


def test_json_contents(ids):
    data = client.get("/export/records").json()            # json is the default
    assert data["count"] == 2
    assert [len(r["temperatures"]) for r in data["records"]] == [3, 2]


def test_csv_has_one_row_per_day(ids):
    text = client.get("/export/records", params={"format": "csv"}).content.decode("utf-8-sig")
    assert len(list(csv.DictReader(io.StringIO(text)))) == 5


def test_xml_parses(ids):
    content = client.get("/export/records", params={"format": "xml"}).content
    assert len(ET.fromstring(content).findall("record")) == 2


def test_only_chosen_ids(ids):
    response = client.get("/export/records", params={"ids": [ids[1], ids[1]]})
    data = response.json()
    assert data["count"] == 1 and data["records"][0]["units"] == "imperial"


def test_missing_ids(ids):
    response = client.get("/export/records", params={"ids": [ids[0], 99]})
    assert response.status_code == 404
    assert "99" in response.json()["detail"]


def test_one_record(ids):
    response = client.get(f"/export/records/{ids[0]}", params={"format": "md"})
    assert response.status_code == 200
    assert f'weather_record_{ids[0]}.md' in response.headers["content-disposition"]
    date_rows = [line for line in response.text.splitlines()
                 if line.startswith("| 20")]                # "| 2026-12-02 | ..."
    assert len(date_rows) == 3


def test_one_missing_record():
    response = client.get("/export/records/99", params={"format": "pdf"})
    assert response.status_code == 404
    assert response.json()["detail"] == "Record 99 not found."


def test_empty_database_still_exports():
    data = client.get("/export/records").json()
    assert data["count"] == 0 and data["records"] == []


@pytest.mark.parametrize("params, status", [
    ({"format": "docx"}, 422),
    ({"ids": "abc"}, 422),
    ({"ids": 0}, 400),
])
def test_bad_input(params, status):
    assert client.get("/export/records", params=params).status_code == status


def test_export_matches_read(ids):
    """The export holds exactly what GET /records/{id} returns."""
    saved = client.get(f"/records/{ids[0]}").json()
    exported = json.loads(client.get(f"/export/records/{ids[0]}").content)
    record = exported["records"][0]
    assert record["temperatures"] == saved["temperatures"]
    assert record["display_name"] == saved["display_name"]