"""
Live tests: these call the REAL APIs (Nominatim, Open-Meteo, TheMealDB,
and YouTube if YOUTUBE_API_KEY is set). They need internet and are
skipped unless you switch them on:

    $env:RUN_LIVE="1"; python -m pytest test_live.py -v     # PowerShell
    RUN_LIVE=1 python -m pytest test_live.py -v             # Mac / Linux
"""

import os
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

import database
import server

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_LIVE") != "1", reason="set RUN_LIVE=1 to call the real APIs"
)

client = TestClient(server.app)


@pytest.fixture(scope="module", autouse=True)
def temporary_database(tmp_path_factory):
    """Use a throwaway database, so your real weather.db is not touched."""
    old = database.DB_PATH
    database.DB_PATH = str(tmp_path_factory.mktemp("live") / "live.db")
    yield
    database.DB_PATH = old


@pytest.fixture(scope="module")
def record():
    today = date.today()
    response = client.post("/records", json={
        "location": "Lahore",
        "start_date": (today - timedelta(days=6)).isoformat(),
        "end_date": today.isoformat(),
    })
    assert response.status_code == 201, response.text
    return response.json()


def test_current_weather():
    response = client.get("/weather/current", params={"location": "Lahore"})
    assert response.status_code == 200, response.text
    assert response.json()["current"]["temperature"] is not None


def test_saved_record_has_real_temperatures(record):
    assert record["country"] == "Pakistan"
    assert len(record["temperatures"]) == 7
    assert all(t["temp_max"] is not None for t in record["temperatures"])


def test_food(record):
    response = client.get(f"/records/{record['id']}/food")
    assert response.status_code == 200, response.text
    food = response.json()
    assert food["dishes"], "TheMealDB returned no dishes"
    print("\n", food["weather"]["summary"], "|", food["note"])
    for dish in food["dishes"]:
        print(f"  {dish['name']}: {dish['why']}")


def test_map(record):
    response = client.get(f"/records/{record['id']}/map")
    assert response.status_code == 200
    assert "google.com/maps" in response.json()["google_maps_url"]


def test_videos(record):
    response = client.get(f"/records/{record['id']}/videos", params={"limit": 3})
    assert response.status_code == 200, response.text
    videos = response.json()
    if os.getenv("YOUTUBE_API_KEY"):
        assert videos["source"] == "youtube" and videos["videos"]
    else:
        assert videos["source"] == "link"