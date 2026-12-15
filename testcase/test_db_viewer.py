"""Offline tests for the read-only database viewer (/db)."""

import pytest
import requests
from fastapi.testclient import TestClient

import database
import server
import weather_core
from test_records import day, fake_get

client = TestClient(server.app)


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(database, "DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setattr(requests, "get", fake_get)
    monkeypatch.delenv("DB_VIEWER", raising=False)
    weather_core.LOCATION_CACHE._data.clear()


def make(**changes):
    body = {"location": "Lahore", "start_date": day(-2), "end_date": day(0), **changes}
    response = client.post("/records", json=body)
    assert response.status_code == 201
    return response.json()["id"]


def tables():
    return {t["name"]: t for t in client.get("/db/tables").json()["tables"]}


def test_schema_and_counts_follow_crud():
    assert tables()["weather_records"]["row_count"] == 0

    first = make()
    second = make(start_date=day(-1))
    info = tables()
    assert info["weather_records"]["row_count"] == 2
    assert info["daily_temperatures"]["row_count"] == 5       # 3 days + 2 days

    columns = {c["name"]: c for c in info["weather_records"]["columns"]}
    assert columns["id"]["primary_key"] == 1 and columns["latitude"]["type"] == "REAL"
    fk = info["daily_temperatures"]["foreign_keys"][0]
    assert fk["references_table"] == "weather_records" and fk["on_delete"] == "CASCADE"
    assert info["weather_records"]["sql"].startswith("CREATE TABLE")

    client.delete(f"/records/{first}")                        # cascade removes its days
    info = tables()
    assert info["weather_records"]["row_count"] == 1
    assert info["daily_temperatures"]["row_count"] == 2
    rows = client.get("/db/tables/weather_records").json()
    assert [r[0] for r in rows["rows"]] == [second]


def test_rows_newest_first_with_days_in_order():
    old = make()
    new = make(start_date=day(-1))
    data = client.get("/db/tables/daily_temperatures").json()
    assert data["primary_key"] == ["record_id", "date"]
    record_ids = [r[0] for r in data["rows"]]
    assert record_ids == [new, new, old, old, old]
    assert [r[1] for r in data["rows"][2:]] == [day(-2), day(-1), day(0)]


def test_update_shows_in_rows():
    record_id = make()
    client.patch(f"/records/{record_id}", json={"units": "imperial"})
    data = client.get("/db/tables/weather_records").json()
    row = dict(zip(data["columns"], data["rows"][0]))
    assert row["units"] == "imperial"


def test_filter_and_paging():
    first = make()
    make(start_date=day(-1))
    data = client.get("/db/tables/daily_temperatures",
                      params={"column": "record_id", "value": first}).json()
    assert data["total"] == 3 and all(r[0] == first for r in data["rows"])

    page = client.get("/db/tables/daily_temperatures", params={"limit": 2, "offset": 2}).json()
    assert page["total"] == 5 and len(page["rows"]) == 2


@pytest.mark.parametrize("path, params, status", [
    ("/db/tables/nope", {}, 404),
    ("/db/tables/weather_records; DROP TABLE weather_records", {}, 404),
    ("/db/tables/weather_records", {"column": "nope", "value": "1"}, 400),
    ("/db/tables/weather_records", {"column": "id\" OR 1=1 --", "value": "1"}, 400),
    ("/db/tables/weather_records", {"column": "id"}, 400),
    ("/db/tables/weather_records", {"limit": 0}, 422),
    ("/db/tables/weather_records", {"limit": 201}, 422),
])
def test_bad_requests_are_refused(path, params, status):
    make()
    assert client.get(path, params=params).status_code == status
    assert tables()["weather_records"]["row_count"] == 1        # nothing was changed


def test_can_be_turned_off(monkeypatch):
    monkeypatch.setenv("DB_VIEWER", "0")
    assert client.get("/db/tables").status_code == 404
    assert client.get("/db/tables/weather_records").status_code == 404