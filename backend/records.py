"""CRUD endpoints for saved temperature records (/records)."""

import threading
from datetime import date, timedelta
from typing import Literal, Optional

import requests
from fastapi import APIRouter, HTTPException, Path, Query, Response
from pydantic import BaseModel, ConfigDict, Field

import database
from weather_core import (
    TIMEOUT,
    WEATHER_URL,
    GeocodingError,
    InvalidLocationError,
    LocationNotFoundError,
    WeatherError,
    find_location,
    unit_params,
)

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
EARLIEST_DATE = date(1940, 1, 1)
FORECAST_DAYS_AHEAD = 15    # 16 forecast days, counting today
FORECAST_DAYS_BACK = 90     # the forecast API keeps about 92 past days
MAX_RANGE_DAYS = 366

router = APIRouter(prefix="/records", tags=["records"])

Units = Literal["metric", "imperial"]


class RecordCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    location: str = Field(..., min_length=1, max_length=200)
    start_date: date
    end_date: date
    units: Units = "metric"


class RecordUpdate(BaseModel):
    """Send only the fields you want to change."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    location: Optional[str] = Field(None, min_length=1, max_length=200)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    units: Optional[Units] = None


class SearchSave(BaseModel):
    """A weather search to keep: the place and its forecast days."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    location: str = Field(..., min_length=1, max_length=200)
    units: Units = "metric"
    days: int = Field(5, ge=1, le=FORECAST_DAYS_AHEAD + 1)


# ---------- validation ----------

def validate_dates(start, end):
    latest = date.today() + timedelta(days=FORECAST_DAYS_AHEAD)
    if end < start:
        raise HTTPException(400, "end_date cannot be before start_date.")
    if start < EARLIEST_DATE:
        raise HTTPException(400, f"start_date cannot be before {EARLIEST_DATE}.")
    if end > latest:
        raise HTTPException(400, f"end_date cannot be after {latest}.")
    if (end - start).days + 1 > MAX_RANGE_DAYS:
        raise HTTPException(400, f"Date range cannot exceed {MAX_RANGE_DAYS} days.")


def resolve_location(text):
    """The location must exist, and must point to exactly one place."""
    try:
        result = find_location(text)
    except InvalidLocationError as error:
        raise HTTPException(400, str(error))
    except LocationNotFoundError as error:
        raise HTTPException(404, str(error))
    except GeocodingError as error:
        raise HTTPException(502, str(error))

    if result["status"] == "ambiguous":
        raise HTTPException(409, {
            "message": "Several locations match. Resend 'location' as "
                       "'latitude,longitude' of one candidate.",
            "candidates": result["candidates"],
        })
    return result["location"]


# ---------- temperature retrieval ----------

def _fetch(url, latitude, longitude, start, end, units):
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "daily": "temperature_2m_min,temperature_2m_max,temperature_2m_mean",
        "timezone": "auto",
        **unit_params(units),
    }
    try:
        response = requests.get(url, params=params, timeout=TIMEOUT)
        response.raise_for_status()
        daily = response.json()["daily"]
        return [
            {"date": day, "temp_min": low, "temp_max": high, "temp_mean": mean}
            for day, low, high, mean in zip(
                daily["time"],
                daily["temperature_2m_min"],
                daily["temperature_2m_max"],
                daily["temperature_2m_mean"],
            )
        ]
    except (requests.exceptions.RequestException,
            ValueError, KeyError, TypeError) as error:
        raise WeatherError(f"Could not get temperatures: {error}")


def fetch_temperatures(latitude, longitude, start, end, units):
    """Older dates come from the archive API, the rest from the forecast API."""
    cutoff = date.today() - timedelta(days=FORECAST_DAYS_BACK)
    rows = []
    try:
        if start < cutoff:
            rows += _fetch(ARCHIVE_URL, latitude, longitude, start,
                           min(end, cutoff - timedelta(days=1)), units)
        if end >= cutoff:
            rows += _fetch(WEATHER_URL, latitude, longitude,
                           max(start, cutoff), end, units)
    except WeatherError as error:
        raise HTTPException(502, str(error))

    # Never save a partial or empty result
    expected = (end - start).days + 1
    if len(rows) != expected or any(
        r["temp_min"] is None or r["temp_max"] is None for r in rows
    ):
        raise HTTPException(502, "Temperature data is incomplete for this range.")
    return rows


def build_record(location_text, start, end, units):
    """Validate everything, then fetch. Returns (record data, temperatures)."""
    validate_dates(start, end)
    place = resolve_location(location_text)
    temperatures = fetch_temperatures(
        place["latitude"], place["longitude"], start, end, units
    )
    data = {
        "location_input": location_text,
        "location_name": place["name"],
        "country": place["country"],
        "display_name": place["display_name"],
        "latitude": place["latitude"],
        "longitude": place["longitude"],
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "units": units,
    }
    return data, temperatures


def require_record(record_id):
    record = database.get_record(record_id)
    if record is None:
        raise HTTPException(404, f"Record {record_id} not found.")
    return record


RecordId = Path(..., ge=1, le=2**63 - 1)


# ---------- CRUD ----------

@router.post("", status_code=201)
def create(body: RecordCreate):
    data, temperatures = build_record(
        body.location, body.start_date, body.end_date, body.units
    )
    return database.create_record(data, temperatures)


# Two quick identical searches must not both create a record
_save_lock = threading.Lock()


@router.post("/from-search", status_code=201)
def save_search(body: SearchSave, response: Response):
    """
    Save a weather search automatically: the place with daily temperatures
    for today and the next days. Searching the same place again on the same
    day refreshes that record (new forecast, new units) instead of adding a
    copy. Returns 201 when a record was created, 200 when one was refreshed.
    """
    start = date.today()
    end = start + timedelta(days=body.days - 1)
    data, temperatures = build_record(body.location, start, end, body.units)

    with _save_lock:
        existing = database.find_record(
            data["latitude"], data["longitude"], data["start_date"], data["end_date"]
        )
        if existing is not None:
            record = database.update_record(existing, data, temperatures)
            if record is not None:
                response.status_code = 200
                return {"created": False, "record": record}
        return {"created": True, "record": database.create_record(data, temperatures)}


@router.get("")
def read_all(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
    total, records = database.list_records(limit, offset)
    return {"total": total, "records": records}


@router.get("/{record_id}")
def read_one(record_id: int = RecordId):
    return require_record(record_id)


@router.patch("/{record_id}")
def update(body: RecordUpdate, record_id: int = RecordId):
    old = require_record(record_id)
    changes = body.model_dump(exclude_none=True)
    if not changes:
        raise HTTPException(400, "Provide at least one field to update.")

    start = changes.get("start_date") or date.fromisoformat(old["start_date"])
    end = changes.get("end_date") or date.fromisoformat(old["end_date"])
    units = changes.get("units", old["units"])
    if "location" in changes:
        data, temperatures = build_record(changes["location"], start, end, units)
    else:
        # Keep the saved place, so it is not looked up again
        validate_dates(start, end)
        temperatures = fetch_temperatures(
            old["latitude"], old["longitude"], start, end, units
        )
        data = {**old, "start_date": start.isoformat(),
                "end_date": end.isoformat(), "units": units}

    record = database.update_record(record_id, data, temperatures)
    if record is None:
        raise HTTPException(404, f"Record {record_id} not found.")
    return record


@router.delete("/{record_id}", status_code=204)
def delete(record_id: int = RecordId):
    if not database.delete_record(record_id):
        raise HTTPException(404, f"Record {record_id} not found.")
    return Response(status_code=204)