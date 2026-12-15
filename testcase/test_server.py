"""
Offline tests for server.py. All external APIs are faked, so no internet is needed.

Put this file next to server.py and weather_core.py, then run:
    python -m pip install fastapi uvicorn requests httpx pytest
    python -m pytest test_server.py -v

Tests marked "xfail" describe known problems. Once you fix one, it shows as
XPASS, and you can delete its marker.
"""

import pytest
import requests
from fastapi.testclient import TestClient

import extras_core
import server
import weather_core
from test_extras_core import fake_get as fake_extras_get

client = TestClient(server.app, raise_server_exceptions=False)

LAHORE = {
    "name": "Lahore", "display_name": "Lahore, Pakistan",
    "lat": "31.5", "lon": "74.3", "address": {"country": "Pakistan"},
}

DAILY = {
    "time": ["2026-12-04"], "weather_code": [0],
    "temperature_2m_max": [22], "temperature_2m_min": [10],
    "precipitation_sum": [0], "precipitation_probability_max": [5],
    "wind_speed_10m_max": [8], "sunrise": ["2026-12-04T06:50"],
    "sunset": ["2026-12-04T17:00"],
}

HOURLY = {
    "time": ["2026-12-04T00:00"], "temperature_2m": [12],
    "apparent_temperature": [11], "relative_humidity_2m": [60],
    "precipitation_probability": [0], "precipitation": [0],
    "weather_code": [0], "wind_speed_10m": [4],
}


class FakeResponse:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


AIR = {"time": "2026-12-04T22:00", "us_aqi": 42, "pm2_5": 9.5,
       "pm10": 20.1, "ozone": 50, "nitrogen_dioxide": 12}


def fake_get(url, params=None, **kwargs):
    if "nominatim" in url:
        return FakeResponse([LAHORE])
    if "themealdb" in url:
        return fake_extras_get(url, params, **kwargs)
    if "air-quality" in url:
        return FakeResponse({"current": AIR, "current_units": {"pm2_5": "μg/m³"}})
    if "daily" in params:
        return FakeResponse({"daily": DAILY, "hourly": HOURLY})
    return FakeResponse({"current": {"temperature_2m": 18, "weather_code": 0}})


def broken_get(*args, **kwargs):
    raise requests.exceptions.ConnectionError("network down")


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    """Fake the network and empty the caches before every test."""
    monkeypatch.setattr(weather_core.requests, "get", fake_get)
    for cache in (weather_core.LOCATION_CACHE,
                  weather_core.WEATHER_CACHE,
                  weather_core.FORECAST_CACHE,
                  weather_core.AIR_CACHE,
                  extras_core.MEAL_CACHE):
        cache._data.clear()


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_current_weather():
    r = client.get("/weather/current", params={"location": "Lahore"})
    assert r.status_code == 200
    assert r.json()["current"]["temperature"] == 18
    assert r.json()["current"]["conditions"] == "Clear sky"


def test_forecast():
    r = client.get("/weather/forecast", params={"location": "Lahore"})
    assert r.status_code == 200
    assert r.json()["hourly_date"] == "2026-12-04"
    assert len(r.json()["daily"]) == 1
    assert len(r.json()["hourly"]) == 1


@pytest.mark.parametrize("params, status", [
    ({}, 422),
    ({"location": "   "}, 400),
    ({"location": "200,50"}, 400),
    ({"location": "Lahore", "units": "kelvin"}, 422),
])
def test_bad_input(params, status):
    assert client.get("/weather/current", params=params).status_code == status


def test_too_many_days():
    r = client.get("/weather/forecast", params={"location": "Lahore", "days": 17})
    assert r.status_code == 422


def test_unknown_place(monkeypatch):
    monkeypatch.setattr(
        weather_core.requests, "get",
        lambda url, **kw: FakeResponse([] if "nominatim" in url else {}),
    )
    r = client.get("/weather/current", params={"location": "qzxqzx"})
    assert r.status_code == 404


@pytest.mark.parametrize("url", ["/weather/current?location=Lahore",
                                 "/location/detect"])
def test_service_down(monkeypatch, url):
    monkeypatch.setattr(weather_core.requests, "get", broken_get)
    assert client.get(url).status_code == 502


def test_date_outside_forecast():
    r = client.get("/weather/forecast",
                   params={"location": "Lahore", "hourly_date": "2030-01-01"})
    assert r.status_code == 400


def test_search_service_down(monkeypatch):
    monkeypatch.setattr(weather_core.requests, "get", broken_get)
    assert client.get("/locations/search?q=Lahore").status_code == 502

def test_forecast_unit_labels_and_uv_are_optional():
    r = client.get("/weather/forecast", params={"location": "Lahore", "units": "imperial"})
    assert r.status_code == 200
    assert r.json()["daily"][0]["uv_index_max"] is None   # missing from the fake API


def test_air_quality():
    r = client.get("/weather/air-quality", params={"location": "Lahore"})
    assert r.status_code == 200
    air = r.json()["air_quality"]
    assert air["us_aqi"] == 42 and air["category"] == "Good"


@pytest.mark.parametrize("aqi, category", [
    (None, "Unknown"), (0, "Good"), (51, "Moderate"),
    (101, "Unhealthy for sensitive groups"), (350, "Hazardous"),
])
def test_aqi_category(aqi, category):
    assert weather_core.aqi_category(aqi)[0] == category


def test_air_quality_service_down(monkeypatch):
    def down(url, **kwargs):
        if "air-quality" in url:
            raise requests.exceptions.ConnectionError("down")
        return fake_get(url, **kwargs)

    monkeypatch.setattr(weather_core.requests, "get", down)
    r = client.get("/weather/air-quality", params={"location": "Lahore"})
    assert r.status_code == 502


def test_food_for_forecast():
    r = client.get("/food", params={"location": "Lahore", "limit": 3})
    assert r.status_code == 200
    food = r.json()
    assert food["days"] == 1                                # the fake forecast has 1 day
    assert food["weather"]["band"] == "mild"                # (10 + 22) / 2 = 16 °C
    assert food["cuisine"] == "India" and "nearest cuisine" in food["note"]
    assert len(food["dishes"]) == 3


@pytest.mark.parametrize("params", [{"location": "Lahore", "days": 11},
                                    {"location": "Lahore", "limit": 0},
                                    {"location": "Lahore", "units": "kelvin"}])
def test_food_bad_input(params):
    assert client.get("/food", params=params).status_code == 422


def test_food_recipe_service_down(monkeypatch):
    def down(url, params=None, **kwargs):
        if "themealdb" in url:
            raise requests.exceptions.ConnectionError("down")
        return fake_get(url, params, **kwargs)

    monkeypatch.setattr(weather_core.requests, "get", down)
    assert client.get("/food", params={"location": "Lahore"}).status_code == 502
