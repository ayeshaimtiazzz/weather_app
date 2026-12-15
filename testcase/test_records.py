"""Offline CRUD tests. Uses a temporary database and fake APIs."""

from datetime import date, timedelta

import pytest
import requests
from fastapi.testclient import TestClient

import database
import server
import weather_core

client = TestClient(server.app)
TODAY = date.today()


def day(offset):
    return (TODAY + timedelta(days=offset)).isoformat()


class Fake:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


def fake_get(url, params=None, **kwargs):
    if "nominatim" in url:
        if params.get("q") == "Lahore":
            return Fake([{"name": "Lahore", "display_name": "Lahore, Pakistan",
                          "lat": "31.5", "lon": "74.3",
                          "address": {"country": "Pakistan"}}])
        return Fake([])
    if "geocoding-api" in url:
        return Fake({})
    start = date.fromisoformat(params["start_date"])
    count = (date.fromisoformat(params["end_date"]) - start).days + 1
    return Fake({"daily": {
        "time": [(start + timedelta(i)).isoformat() for i in range(count)],
        "temperature_2m_min": [10] * count,
        "temperature_2m_max": [20] * count,
        "temperature_2m_mean": [15] * count,
    }})


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(database, "DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setattr(requests, "get", fake_get)
    weather_core.LOCATION_CACHE._data.clear()


def make(**changes):
    body = {"location": "Lahore", "start_date": day(-2), "end_date": day(0)}
    return client.post("/records", json={**body, **changes})


def test_create_read_update_delete():
    created = make()
    assert created.status_code == 201
    url = f"/records/{created.json()['id']}"
    assert len(created.json()["temperatures"]) == 3

    assert client.get(url).json()["location_name"] == "Lahore"
    assert client.get("/records").json()["total"] == 1

    updated = client.patch(url, json={"end_date": day(1)})
    assert updated.status_code == 200
    assert len(updated.json()["temperatures"]) == 4

    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404
    assert client.delete(url).status_code == 404


@pytest.mark.parametrize("changes, status", [
    ({"end_date": day(-5)}, 400),
    ({"end_date": day(16)}, 400),
    ({"start_date": "1939-12-31", "end_date": "1940-01-02"}, 400),
    ({"start_date": day(-400)}, 400),
    ({"start_date": "2026-02-30"}, 422),
    ({"location": "   "}, 422),
    ({"location": "qzxqzx"}, 404),
    ({"location": "200,50"}, 400),
    ({"units": "kelvin"}, 422),
    ({"extra": 1}, 422),
])
def test_create_validation(changes, status):
    assert make(**changes).status_code == status
    assert client.get("/records").json()["total"] == 0


def test_range_across_archive_and_forecast():
    response = make(start_date=day(-100), end_date=day(-80))
    dates = [t["date"] for t in response.json()["temperatures"]]
    assert len(dates) == len(set(dates)) == 21


def test_bad_update_keeps_old_record(monkeypatch):
    url = f"/records/{make().json()['id']}"
    before = client.get(url).json()

    assert client.patch(url, json={}).status_code == 400
    assert client.patch(url, json={"end_date": day(-9)}).status_code == 400
    assert client.patch(url, json={"location": "qzxqzx"}).status_code == 404

    def down(*args, **kwargs):
        raise requests.exceptions.ConnectionError("down")

    monkeypatch.setattr(requests, "get", down)
    assert client.patch(url, json={"units": "imperial"}).status_code == 502
    assert client.get(url).json() == before


def test_update_missing_record():
    assert client.patch("/records/99", json={"units": "metric"}).status_code == 404

def test_search_is_saved_once_per_place_and_day():
    first = client.post("/records/from-search", json={"location": "Lahore"})
    assert first.status_code == 201 and first.json()["created"] is True
    record = first.json()["record"]
    assert len(record["temperatures"]) == 5
    assert record["start_date"] == day(0) and record["end_date"] == day(4)

    again = client.post("/records/from-search", json={"location": "Lahore", "units": "imperial"})
    assert again.status_code == 200 and again.json()["created"] is False
    assert again.json()["record"]["id"] == record["id"]
    assert again.json()["record"]["units"] == "imperial"          # refreshed in place
    assert client.get("/records").json()["total"] == 1


@pytest.mark.parametrize("body, status", [
    ({"location": "qzxqzx"}, 404),
    ({"location": "Lahore", "days": 0}, 422),
    ({"location": "Lahore", "days": 17}, 422),
    ({"location": "   "}, 422),
])
def test_bad_search_save(body, status):
    assert client.post("/records/from-search", json=body).status_code == status
    assert client.get("/records").json()["total"] == 0


def test_search_save_does_not_touch_other_records():
    manual = make(start_date=day(-3), end_date=day(-1)).json()       # different dates
    saved = client.post("/records/from-search", json={"location": "Lahore"}).json()
    assert saved["created"] is True and saved["record"]["id"] != manual["id"]
    assert client.get("/records").json()["total"] == 2