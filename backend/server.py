"""
FastAPI server for the weather application.

This API reuses weather_core.py for geocoding, weather retrieval,
forecast processing, caching, and error handling.

Run:
    python -m pip install fastapi uvicorn requests
    python -m uvicorn server:app --reload

API documentation:
    http://127.0.0.1:8000/docs
"""

from datetime import date
from typing import Optional

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware

from weather_core import (
    GeocodingError,
    InvalidLocationError,
    InvalidRequestError,
    LocationNotFoundError,
    WeatherError,
    build_current,
    build_daily,
    build_hourly,
    detect_location_by_ip,
    find_location,
    get_forecast,
    get_air_quality,
    get_weather,
    search_locations,
    simplify_units,
)

from extras_core import ExtrasError, recommend_food
from export import router as export_router
from extras import router as extras_router
from records import router as records_router
from db_viewer import router as db_router            # ← new line 1

app = FastAPI(
    title="Weather App",
    description=(
        "A weather API powered by Open-Meteo. "
        "It supports location search, current weather, forecasts, "
        "GPS coordinates, and approximate IP-based location detection."
    ),
    version="1.0.0",
)

# Allows a separate frontend to call this API during development.
# For production, replace "*" with your frontend's actual origin.

app.include_router(records_router)
app.include_router(extras_router)
app.include_router(export_router)
app.include_router(db_router)  
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def raise_api_error(error: Exception) -> None:
    """Translate weather_core exceptions into appropriate HTTP responses."""
    if isinstance(error, InvalidLocationError):
        raise HTTPException(status_code=400, detail=str(error))
    if isinstance(error, InvalidRequestError):
        raise HTTPException(status_code=400, detail=str(error))
    if isinstance(error, LocationNotFoundError):
        raise HTTPException(status_code=404, detail=str(error))
    if isinstance(error, GeocodingError):
        raise HTTPException(status_code=502, detail=str(error))
    if isinstance(error, WeatherError):
        raise HTTPException(status_code=502, detail=str(error))
    raise HTTPException(status_code=500, detail="An unexpected server error occurred.")


@app.get("/")
def home():
    """Basic API welcome route."""
    return {
        "name": "Weather App",
        "status": "running",
        "documentation": "/docs",
        "endpoints": [
            "/health",
            "/locations/search",
            "/weather/current",
            "/weather/forecast",
            "/location/detect",
            "/weather/air-quality",
            "/food",
            "/records",
            "/records/{record_id}/map",
            "/records/{record_id}/videos",
            "/records/{record_id}/food",
            "/export/records?format=json|csv|xml|md|pdf",
            "/export/records/{record_id}?format=json|csv|xml|md|pdf",
        ],
    }


@app.get("/health")
def health():
    """Check whether the API process is running."""
    return {"status": "ok"}


@app.get("/locations/search")
def location_search(
    q: str = Query(..., min_length=1, description="City, landmark, or place name"),
    limit: int = Query(5, ge=1, le=10),
):
    """Return location suggestions for autocomplete/search interfaces."""
    try:
        locations = search_locations(q, limit=limit)
        return {"query": q, "count": len(locations), "locations": locations}
    except (
        InvalidLocationError,
        LocationNotFoundError,
        GeocodingError,
    ) as error:
        raise_api_error(error)


@app.get("/weather/current")
def current_weather(
    location: str = Query(..., min_length=1, description="City, postal code, or 'latitude,longitude'"),
    units: str = Query("metric", pattern="^(metric|imperial)$"),
):
    """
    Resolve a location and return its current weather.

    If the location is ambiguous, return candidate locations instead of
    silently choosing one and showing potentially incorrect weather.
    """
    try:
        location_result = find_location(location)

        if location_result["status"] == "ambiguous":
            return {
                "status": "ambiguous",
                "original": location,
                "message": "Several locations may match. Choose one of the candidates.",
                "candidates": location_result["candidates"],
            }

        place = location_result["location"]
        raw_weather = get_weather(
            place["latitude"],
            place["longitude"],
            units=units,
        )

        return {
            "status": location_result["status"],
            "original": location_result["original"],
            "location": place,
            "units": units,
            "unit_labels": simplify_units(raw_weather.get("current_units") or {}),
            "current": build_current(raw_weather),
        }

    except (
        InvalidLocationError,
        InvalidRequestError,
        LocationNotFoundError,
        GeocodingError,
        WeatherError,
    ) as error:
        raise_api_error(error)


@app.get("/weather/forecast")
def weather_forecast(
    location: str = Query(..., min_length=1, description="City, postal code, or 'latitude,longitude'"),
    days: int = Query(5, ge=1, le=16),
    units: str = Query("metric", pattern="^(metric|imperial)$"),
    hourly_date: Optional[date] = Query(
        None,
        description="Date for hourly forecast, in YYYY-MM-DD format",
    ),
):
    """Return daily forecast and hourly forecast for the requested date."""
    try:
        location_result = find_location(location)

        if location_result["status"] == "ambiguous":
            return {
                "status": "ambiguous",
                "original": location,
                "message": "Several locations may match. Choose one of the candidates.",
                "candidates": location_result["candidates"],
            }

        place = location_result["location"]
        raw_forecast = get_forecast(
            place["latitude"],
            place["longitude"],
            days=days,
            units=units,
        )

        daily = build_daily(raw_forecast)

        # If no date is supplied, use the first day in the returned forecast.
        selected_date = (
            hourly_date.isoformat()
            if hourly_date is not None
            else daily[0]["date"]
        )
        hourly = build_hourly(raw_forecast, selected_date)
        if not hourly:
            raise HTTPException(
                status_code=400,
                detail=f"No hourly data for {selected_date}. Pick a date within the {days}-day forecast.",
            )
        return {
            "status": location_result["status"],
            "original": location_result["original"],
            "location": place,
            "units": units,
            "unit_labels": simplify_units({
                **(raw_forecast.get("hourly_units") or {}),
                **(raw_forecast.get("daily_units") or {}),
            }),
            "forecast_days": days,
            "hourly_date": selected_date,
            "daily": daily,
            "hourly": hourly,
        }

    except (
        InvalidLocationError,
        InvalidRequestError,
        LocationNotFoundError,
        GeocodingError,
        WeatherError,
    ) as error:
        raise_api_error(error)


@app.get("/weather/air-quality")
def air_quality(
    location: str = Query(..., min_length=1, description="City, postal code, or 'latitude,longitude'"),
):
    """Current air quality (US AQI with a plain-language category and advice)."""
    try:
        location_result = find_location(location)

        if location_result["status"] == "ambiguous":
            return {
                "status": "ambiguous",
                "original": location,
                "message": "Several locations may match. Choose one of the candidates.",
                "candidates": location_result["candidates"],
            }

        place = location_result["location"]
        return {
            "status": location_result["status"],
            "location": place,
            "air_quality": get_air_quality(place["latitude"], place["longitude"]),
        }

    except (
        InvalidLocationError,
        LocationNotFoundError,
        GeocodingError,
        WeatherError,
    ) as error:
        raise_api_error(error)


FOOD_FORECAST_DAYS = 10   # same request as the app's 10-day forecast, so it is cached


@app.get("/food")
def food_for_location(
    location: str = Query(..., min_length=1, description="City, postal code, or 'latitude,longitude'"),
    units: str = Query("metric", pattern="^(metric|imperial)$"),
    days: int = Query(5, ge=1, le=FOOD_FORECAST_DAYS, description="Forecast days to plan for"),
    limit: int = Query(6, ge=1, le=10),
):
    """
    Local dishes for a place, ranked for its forecast over the next `days`:
    warming dishes first when it will be cold, light ones when it will be hot.
    """
    try:
        location_result = find_location(location)

        if location_result["status"] == "ambiguous":
            return {
                "status": "ambiguous",
                "original": location,
                "message": "Several locations may match. Choose one of the candidates.",
                "candidates": location_result["candidates"],
            }

        place = location_result["location"]
        raw = get_forecast(place["latitude"], place["longitude"],
                           days=FOOD_FORECAST_DAYS, units=units)
        temperatures = [
            {"date": d["date"], "temp_min": d["temp_min"],
             "temp_max": d["temp_max"], "temp_mean": None}
            for d in build_daily(raw)[:days]
        ]
        # recommend_food() works on anything shaped like a saved record
        forecast_record = {
            "location_name": place["name"],
            "country": place["country"],
            "display_name": place["display_name"],
            "units": units,
            "temperatures": temperatures,
        }
        return {
            "status": location_result["status"],
            "location": place,
            "days": len(temperatures),
            **recommend_food(forecast_record, limit),
        }

    except (
        InvalidLocationError,
        LocationNotFoundError,
        GeocodingError,
        WeatherError,
    ) as error:
        raise_api_error(error)
    except ExtrasError as error:
        raise HTTPException(status_code=502, detail=str(error))


@app.get("/location/detect")
def location_detect(request: Request):
    """
    Estimate a location from the request's public IP address.

    IP geolocation is approximate, not GPS. When running locally,
    the request IP is usually private, so the lookup service may estimate
    the location of the server's public IP instead.
    """
    client_ip = request.client.host if request.client else None

    try:
        result = detect_location_by_ip(client_ip)
        return {
            "status": result["status"],
            "method": "IP geolocation (approximate)",
            "warning": (
                "IP-based location is an estimate and may not represent "
                "your exact physical location."
            ),
            "location": result["location"],
        }
    except GeocodingError as error:
        raise_api_error(error)
