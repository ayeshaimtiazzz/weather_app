"""Offline endpoint tests for /records/{id}/map, /videos and /food."""

from datetime import date, timedelta

import pytest
import requests
from fastapi.testclient import TestClient

import database
import extras_core
import server
import weather_core
from testcase.test_extras_core import Fake, fake_get as fake_extras_get

client = TestClient(server.app)
TODAY = date.today()


def day(offset):
    return (TODAY + timedelta(days=offset)).isoformat()


def fake_get(url, params=None, **kwargs):
    if "themealdb" in url or "googleapis" in url:
        return fake_extras_get(url, params, **kwargs)
    if "nominatim" in url:
        return Fake([{"name": "Lahore", "display_name": "Lahore, Pakistan",
                      "lat": "31.5", "lon": "74.3",
                      "address": {"country": "Pakistan"}}])
    if "geocoding-api" in url:
        return Fake({})
    # Weather: a cold week (average 10 °C)
    start = date.fromisoformat(params["start_date"])
    count = (date.fromisoformat(params["end_date"]) - start).days + 1
    return Fake({"daily": {
        "time": [(start + timedelta(i)).isoformat() for i in range(count)],
        "temperature_2m_min": [5] * count,
        "temperature_2m_max": [15] * count,
        "temperature_2m_mean": [10] * count,
    }})


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(database, "DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setattr(requests, "get", fake_get)
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_MAPS_EMBED_KEY", raising=False)
    for cache in (weather_core.LOCATION_CACHE, extras_core.MEAL_CACHE,
                  extras_core.VIDEO_CACHE):
        cache._data.clear()


@pytest.fixture
def record_url():
    response = client.post("/records", json={
        "location": "Lahore", "start_date": day(-2), "end_date": day(0),
    })
    assert response.status_code == 201
    return f"/records/{response.json()['id']}"


def test_food_for_a_cold_week(record_url):
    response = client.get(f"{record_url}/food")
    assert response.status_code == 200
    food = response.json()
    assert food["weather"]["band"] == "cold"
    assert food["cuisine"] == "India"            # nearest cuisine with recipes
    assert food["dishes"][0]["why"].startswith("Warming")
    assert all(d["video_url"] for d in food["dishes"])


def test_map(record_url):
    response = client.get(f"{record_url}/map")
    assert response.status_code == 200
    assert "31.5" in response.json()["google_maps_url"]


def test_videos_without_key(record_url):
    response = client.get(f"{record_url}/videos")
    assert response.status_code == 200
    assert response.json()["source"] == "link"


def test_videos_with_key(record_url, monkeypatch):
    monkeypatch.setenv("YOUTUBE_API_KEY", "SECRET")
    response = client.get(f"{record_url}/videos", params={"limit": 3})
    assert response.status_code == 200
    assert response.json()["videos"][0]["video_id"] == "v1"


@pytest.mark.parametrize("extra", ["map", "videos", "food"])
def test_missing_record(extra):
    assert client.get(f"/records/99/{extra}").status_code == 404


@pytest.mark.parametrize("limit", [0, 11])
def test_bad_limit(record_url, limit):
    assert client.get(f"{record_url}/food",
                      params={"limit": limit}).status_code == 422


def test_recipe_service_down(record_url, monkeypatch):
    def down(url, params=None, **kwargs):
        if "themealdb" in url:
            raise requests.exceptions.ConnectionError("down")
        return fake_get(url, params, **kwargs)

    monkeypatch.setattr(requests, "get", down)
    assert client.get(f"{record_url}/food").status_code == 502


def test_youtube_error_hides_key(record_url, monkeypatch):
    monkeypatch.setenv("YOUTUBE_API_KEY", "SECRET")
    monkeypatch.setattr(requests, "get", lambda *a, **k: Fake({}, status=403))
    response = client.get(f"{record_url}/videos")
    assert response.status_code == 502
    assert "SECRET" not in response.text