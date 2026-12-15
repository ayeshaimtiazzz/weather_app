"""
weather_core.py

All weather / location logic, with NO input() and NO print().
It is used by both the command-line app (main.py) and the REST API (server.py).
"""

import copy
import difflib
import ipaddress
import math
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from math import isfinite

import requests


# --------------------------------------------------
# CONSTANTS
# --------------------------------------------------

GEOCODING_URL = "https://nominatim.openstreetmap.org/search"
REVERSE_URL = "https://nominatim.openstreetmap.org/reverse"
OPEN_METEO_GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
IP_LOOKUP_URL = "https://ipwho.is/"

# Identify the application to the geocoding service
HEADERS = {
    "User-Agent": "Weather App (PM Accelerator Assessment)"
}

TIMEOUT = 10

VALID_UNITS = ("metric", "imperial")

# Neighbouring keys on a QWERTY keyboard (used to guess typos)
KEYBOARD_NEIGHBOURS = {
    "q": "wa", "w": "qesa", "e": "wrds", "r": "etfd", "t": "ryfg",
    "y": "tuhg", "u": "yijh", "i": "uokj", "o": "iplk", "p": "ol",
    "a": "qwsz", "s": "awedxz", "d": "serfcx", "f": "drtgvc",
    "g": "ftyhbv", "h": "gyujnb", "j": "huikmn", "k": "jiolm",
    "l": "kop", "z": "asx", "x": "zsdc", "c": "xdfv", "v": "cfgb",
    "b": "vghn", "n": "bhjm", "m": "njk",
}
VOWELS = "aeiou"

# Standard WMO weather codes used by Open-Meteo
WEATHER_CODES = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Rime fog",
    51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle",
    56: "Freezing drizzle", 57: "Heavy freezing drizzle",
    61: "Light rain", 63: "Rain", 65: "Heavy rain",
    66: "Freezing rain", 67: "Heavy freezing rain",
    71: "Light snow", 73: "Snow", 75: "Heavy snow", 77: "Snow grains",
    80: "Light showers", 81: "Showers", 82: "Heavy showers",
    85: "Light snow showers", 86: "Heavy snow showers",
    95: "Thunderstorm", 96: "Thunderstorm, hail", 99: "Thunderstorm, heavy hail",
}


# --------------------------------------------------
# EXCEPTIONS
# --------------------------------------------------

class InvalidLocationError(Exception):
    """The input is malformed (bad coordinates, empty text, ...)."""


class InvalidRequestError(Exception):
    """A parameter other than the location is invalid (e.g. units)."""


class LocationNotFoundError(Exception):
    """No matching place exists."""


class GeocodingError(Exception):
    """A geocoding / IP-lookup service failed."""


class WeatherError(Exception):
    """The weather service failed."""


# --------------------------------------------------
# SMALL IN-MEMORY CACHE
# (keeps us polite to free services, e.g. Nominatim allows ~1 request/second)
# --------------------------------------------------

class TTLCache:
    def __init__(self, ttl_seconds, max_items=500):
        self.ttl = ttl_seconds
        self.max_items = max_items
        self._data = {}
        self._lock = threading.Lock()

    def get(self, key):
        with self._lock:
            entry = self._data.get(key)
            if entry is None:
                return None
            expires, value = entry
            if expires < time.time():
                del self._data[key]
                return None
            return copy.deepcopy(value)

    def set(self, key, value):
        with self._lock:
            if len(self._data) >= self.max_items:
                oldest = min(self._data, key=lambda k: self._data[k][0])
                del self._data[oldest]
            self._data[key] = (time.time() + self.ttl, copy.deepcopy(value))


LOCATION_CACHE = TTLCache(ttl_seconds=3600)    # place lookups: 1 hour
WEATHER_CACHE = TTLCache(ttl_seconds=300)      # current weather: 5 minutes
FORECAST_CACHE = TTLCache(ttl_seconds=900)     # forecasts: 15 minutes
AIR_CACHE = TTLCache(ttl_seconds=900)          # air quality: 15 minutes


# --------------------------------------------------
# HELPERS
# --------------------------------------------------

def make_location(name, country, display_name, latitude, longitude):
    """The one shape every location uses, everywhere."""
    return {
        "name": name,
        "country": country,
        "display_name": display_name or name,
        "latitude": latitude,
        "longitude": longitude,
    }


def make_result(status, location, original, candidates=None):
    """
    What find_location() returns.

    status:
      "found"        exact match
      "corrected"    spelling was auto-corrected
      "ambiguous"    several plausible places; location is the best guess
      "coordinates"  input was GPS coordinates
      "detected"     location was detected from an IP address
    candidates: every plausible place (best first, includes `location`)
    """
    return {
        "status": status,
        "original": original,
        "location": location,
        "candidates": candidates or [location],
    }


def is_gps_coordinates(location):
    """Check whether the input looks like latitude,longitude."""
    pattern = r"^[+-]?\d+(?:\.\d+)?\s*,\s*[+-]?\d+(?:\.\d+)?$"
    return bool(re.match(pattern, location))


def validate_coordinates(latitude, longitude):
    """Validate latitude and longitude ranges."""
    if not isfinite(latitude) or not isfinite(longitude):
        raise InvalidLocationError("Coordinates must be finite numbers.")

    if not -90 <= latitude <= 90:
        raise InvalidLocationError("Latitude must be between -90 and 90.")

    if not -180 <= longitude <= 180:
        raise InvalidLocationError("Longitude must be between -180 and 180.")


def check_units(units):
    if units not in VALID_UNITS:
        raise InvalidRequestError(
            f"units must be one of: {', '.join(VALID_UNITS)}."
        )


def unit_params(units):
    """Extra Open-Meteo parameters for imperial units."""
    check_units(units)
    if units == "imperial":
        return {
            "temperature_unit": "fahrenheit",
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
        }
    return {}


# --------------------------------------------------
# SPELLING CORRECTION (no hard-coded place list)
# --------------------------------------------------

def similarity(a, b):
    return difflib.SequenceMatcher(
        None, a.lower().strip(), b.lower().strip()
    ).ratio()


def search_open_meteo(query, original, count=3, raise_errors=False):
    """Search Open-Meteo geocoding (fuzzy, English names)."""
    params = {
        "name": query,
        "count": count,
        "language": "en",
        "format": "json"
    } 

    try:
        response = requests.get(
            OPEN_METEO_GEO_URL, params=params, timeout=TIMEOUT
        )
        response.raise_for_status()
        results = response.json().get("results") or []
    except (requests.exceptions.RequestException, ValueError) as error:
        if raise_errors:
            raise GeocodingError(f"Geocoding service unavailable: {error}")
        return []

    suggestions = []
    for item in results:
        label = ", ".join(
            part for part in
            [item.get("name"), item.get("admin1"), item.get("country")]
            if part
        )
        suggestions.append({
            "name": item["name"],
            "label": label,
            "country": item.get("country", "Unknown"),
            "latitude": item["latitude"],
            "longitude": item["longitude"],
            "population": item.get("population") or 0,
            "score": similarity(original, item["name"]),
        })
    return suggestions


def clean_variants(original, variants):
    """Remove duplicates, the original text, and very short strings."""
    seen = {original}
    unique = []
    for v in variants:
        if len(v) >= 3 and v not in seen:
            seen.add(v)
            unique.append(v)
    return unique


def basic_variants(text):
    """
    Cheap guesses, tried first:
    - cut the ending      (islamabd -> islamab)
    - remove one letter   (karaachi -> karachi)
    - swap two neighbours (lahroe   -> lahore)
    """
    text = text.lower().strip()
    variants = []

    for cut in range(1, 4):
        variants.append(text[:-cut])

    for i in range(len(text)):
        variants.append(text[:i] + text[i + 1:])

    for i in range(len(text) - 1):
        variants.append(text[:i] + text[i + 1] + text[i] + text[i + 2:])

    return clean_variants(text, variants)


def extended_variants(text):
    """
    More expensive guesses, only tried if the cheap ones found nothing good:
    - replace a letter with a keyboard neighbour or a vowel
    - insert a missing vowel
    """
    text = text.lower().strip()
    variants = []

    for i, ch in enumerate(text):
        for repl in set(KEYBOARD_NEIGHBOURS.get(ch, "")) | set(VOWELS):
            if repl != ch:
                variants.append(text[:i] + repl + text[i + 1:])

    for i in range(len(text) + 1):
        for v in VOWELS:
            variants.append(text[:i] + v + text[i:])

    return clean_variants(text, variants)


def collect(queries, original, count=3):
    """Run many Open-Meteo searches in parallel."""
    if not queries:
        return []
    with ThreadPoolExecutor(max_workers=8) as pool:
        batches = pool.map(
            lambda q: search_open_meteo(q, original, count=count),
            queries
        )
    return [s for batch in batches for s in batch]


def rank_and_dedupe(found):
    """Best spelling match first; population breaks near-ties."""
    unique = {}
    for s in found:
        key = (round(s["latitude"], 1), round(s["longitude"], 1))
        if key not in unique or s["score"] > unique[key]["score"]:
            unique[key] = s

    def rank(s):
        return s["score"] + 0.05 * math.log10(s["population"] + 1)

    return sorted(
        [s for s in unique.values() if s["score"] >= 0.6],
        key=rank,
        reverse=True,
    )


def get_location_suggestions(text):
    """Find likely intended places for a (possibly misspelled) name."""
    text = text.strip()
    lowered = text.lower()

    # Stage 1: the text itself + cheap variants + prefixes
    found = collect([text] + basic_variants(text), text)

    prefixes = [lowered[:n] for n in (3, 4, 5) if len(lowered) > n]
    found += collect(prefixes, text, count=10)

    # Stage 2: only if nothing close was found yet
    if not any(s["score"] >= 0.85 for s in found):
        found += collect(extended_variants(text), text)

    return rank_and_dedupe(found)


def suggestion_to_location(s):
    return make_location(
        s["name"], s["country"], s["label"], s["latitude"], s["longitude"]
    )


def search_locations(query, limit=5):
    """Autocomplete-style search used by the /locations/search endpoint."""
    query = (query or "").strip()
    if not query:
        raise InvalidLocationError("Search text cannot be empty.")

    found = search_open_meteo(query, query, count=limit, raise_errors=True)
    if not found:
        found = get_location_suggestions(query)

    return [suggestion_to_location(s) for s in found[:limit]]


# --------------------------------------------------
# GEOCODING
# --------------------------------------------------

def is_relevant_location(user_input, result):
    """Check whether a geocoding result relates to the user's input."""
    user_input = user_input.lower().strip()

    name = result.get("name", "").lower()
    display_name = result.get("display_name", "").lower()

    if user_input in name or user_input in display_name:
        return True

    if similarity(user_input, name) >= 0.65:
        return True

    # The result's own name can be in another script, so also compare
    # the input with the city / state / country parts of its address
    for value in result.get("address", {}).values():
        if isinstance(value, str) and similarity(user_input, value) >= 0.85:
            return True

    return False


def search_nominatim(extra_params, limit=1):
    """Call Nominatim and return the list of results."""
    params = {
        "format": "jsonv2",
        "limit": limit,
        "addressdetails": 1,
        "accept-language": "en",
    }
    params.update(extra_params)

    try:
        response = requests.get(
            GEOCODING_URL, params=params, headers=HEADERS, timeout=TIMEOUT
        )
        response.raise_for_status()
        return response.json()
    except (requests.exceptions.RequestException, ValueError) as error:
        raise GeocodingError(f"Geocoding service unavailable: {error}")


def nominatim_to_location(result, fallback_name, short_label=False):
    address = result.get("address", {})
    name = result.get("name") or fallback_name

    if short_label:
        parts = [
            result.get("name"),
            address.get("state") or address.get("county"),
            address.get("country"),
        ]
        display = ", ".join(p for p in parts if p)
    else:
        display = result.get("display_name", fallback_name)

    return make_location(
        name,
        address.get("country", "Unknown"),
        display,
        float(result["lat"]),
        float(result["lon"]),
    )


def reverse_geocode(latitude, longitude):
    """Turn coordinates into a place name (best effort, never raises)."""
    fallback = make_location(
        "GPS Location", "Unknown",
        f"{latitude:.4f}, {longitude:.4f}", latitude, longitude
    )

    key = f"rev:{latitude:.3f},{longitude:.3f}"
    cached = LOCATION_CACHE.get(key)
    if cached is not None:
        return {**cached, "latitude": latitude, "longitude": longitude}

    params = {
        "lat": latitude,
        "lon": longitude,
        "format": "jsonv2",
        "zoom": 10,
        "accept-language": "en",
    }

    try:
        response = requests.get(
            REVERSE_URL, params=params, headers=HEADERS, timeout=TIMEOUT
        )
        response.raise_for_status()
        data = response.json()
    except (requests.exceptions.RequestException, ValueError):
        return fallback

    address = data.get("address") or {}
    name = (
        address.get("city") or address.get("town")
        or address.get("village") or address.get("municipality")
        or address.get("county") or address.get("state")
    )
    if not name:
        return fallback

    location = make_location(
        name,
        address.get("country", "Unknown"),
        data.get("display_name", name),
        latitude,
        longitude,
    )
    LOCATION_CACHE.set(key, location)
    return location


def location_from_coordinates(latitude, longitude):
    """Build a find_location()-style result from coordinates."""
    validate_coordinates(latitude, longitude)
    location = reverse_geocode(latitude, longitude)
    return make_result("coordinates", location, f"{latitude},{longitude}")


def is_public_ip(ip):
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return not (
        address.is_private or address.is_loopback
        or address.is_link_local or address.is_reserved
    )


def detect_location_by_ip(ip=None):
    """
    Guess a location from an IP address (city-level accuracy at best).
    If ip is missing or private (e.g. 127.0.0.1 during local development),
    the lookup service uses the server's own public IP instead.
    """
    url = IP_LOOKUP_URL + (ip if ip and is_public_ip(ip) else "")

    try:
        response = requests.get(url, timeout=TIMEOUT)
        response.raise_for_status()
        data = response.json()
    except (requests.exceptions.RequestException, ValueError) as error:
        raise GeocodingError(f"IP location service unavailable: {error}")

    if (
        not data.get("success", False)
        or data.get("latitude") is None
        or data.get("longitude") is None
    ):
        raise GeocodingError("Could not determine location from IP address.")

    name = (
        data.get("city") or data.get("region")
        or data.get("country") or "Your location"
    )
    display = ", ".join(
        p for p in [data.get("city"), data.get("region"), data.get("country")]
        if p
    )

    location = make_location(
        name,
        data.get("country", "Unknown"),
        display or name,
        float(data["latitude"]),
        float(data["longitude"]),
    )
    return make_result("detected", location, "ip")


def find_location(text):
    """
    Turn user text into a location, with NO user interaction.
    Returns a dict from make_result() or raises one of the exceptions above.
    """
    text = (text or "").strip()
    if not text:
        raise InvalidLocationError("Location cannot be empty.")

    key = f"find:{text.lower()}"
    cached = LOCATION_CACHE.get(key)
    if cached is not None:
        return cached

    result = _find_location(text)
    LOCATION_CACHE.set(key, result)
    return result


def _find_location(text):

    # 1. GPS coordinates
    if is_gps_coordinates(text):
        try:
            latitude, longitude = map(float, text.split(","))
        except ValueError:
            raise InvalidLocationError("Invalid GPS coordinates.")
        return location_from_coordinates(latitude, longitude)

    has_digit = any(ch.isdigit() for ch in text)

    # 2. "postal code, country"  (e.g. "44000, Pakistan")
    match = re.match(r"^([A-Za-z0-9\- ]{3,10})\s*,\s*(.+)$", text)
    if match and any(ch.isdigit() for ch in match.group(1)):
        results = search_nominatim({
            "postalcode": match.group(1).strip(),
            "country": match.group(2).strip(),
        })
        if results:
            return make_result(
                "found", nominatim_to_location(results[0], text), text
            )

    # 3. Free-text search
    if has_digit:
        # Postal codes repeat across countries, so look at several results
        results = search_nominatim({"q": text}, limit=5)
        valid = [r for r in results if is_relevant_location(text, r)]

        # Keep one result per country
        per_country = {}
        for r in valid:
            country = r.get("address", {}).get("country", "Unknown")
            per_country.setdefault(country, r)

        candidates = [
            nominatim_to_location(r, text, short_label=True)
            for r in per_country.values()
        ]

        if len(candidates) == 1:
            return make_result("found", candidates[0], text)

        if len(candidates) > 1:
            return make_result("ambiguous", candidates[0], text, candidates)

        raise LocationNotFoundError(
            f"Could not find '{text}'. Try 'code, country' "
            "(for example '44000, Pakistan') or a city name."
        )

    results = search_nominatim({"q": text}, limit=5)
    for result in results:
        if is_relevant_location(text, result):
            return make_result(
                "found", nominatim_to_location(result, text), text
            )

    # 4. Nothing found: try spelling correction
    # Allow "lahor, pakistan": correct the name, use the country as a filter
    name_part, _, country_hint = text.partition(",")
    suggestions = get_location_suggestions(name_part)

    if country_hint.strip():
        matched = [
            s for s in suggestions
            if similarity(country_hint, s["country"]) >= 0.6
        ]
        suggestions = matched or suggestions

    if not suggestions:
        raise LocationNotFoundError(
            f"No matching location found for '{text}'."
        )

    best = suggestions[0]
    candidates = [suggestion_to_location(s) for s in suggestions[:3]]

    # The text is already a correct place name (nothing to correct)
    if best["score"] >= 0.99:
        return make_result("found", candidates[0], text, candidates)

    # Auto-correct only if no differently named place is almost as good
    rivals = [
        s for s in suggestions[1:]
        if s["name"].lower() != best["name"].lower()
        and s["score"] >= best["score"] - 0.1
    ]
    better = [s for s in suggestions if s["score"] > best["score"] + 0.1]

    if best["score"] >= 0.85 and not rivals and not better:
        return make_result("corrected", candidates[0], text, candidates)

    return make_result("ambiguous", candidates[0], text, candidates)


# --------------------------------------------------
# WEATHER (raw API data + friendly builders)
# --------------------------------------------------

def describe_weather(code):
    """Turn a WMO weather code into readable text."""
    if code is None:
        return "Unknown"
    return WEATHER_CODES.get(code, "Unknown")


def _fetch_weather_json(params, what):
    try:
        response = requests.get(WEATHER_URL, params=params, timeout=TIMEOUT)
        response.raise_for_status()
        return response.json()

    except requests.exceptions.Timeout:
        raise WeatherError(f"{what} API request timed out.")

    except requests.exceptions.HTTPError as error:
        raise WeatherError(f"{what} API returned an HTTP error: {error}")

    except requests.exceptions.RequestException as error:
        raise WeatherError(f"Could not connect to {what} API: {error}")

    except (ValueError, TypeError) as error:
        raise WeatherError(f"Invalid {what} response: {error}")


def get_weather(latitude, longitude, units="metric"):
    """Fetch current weather using Open-Meteo (raw API data)."""

    extra = unit_params(units)
    key = (round(latitude, 2), round(longitude, 2), units)
    cached = WEATHER_CACHE.get(key)
    if cached is not None:
        return cached

    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current": ",".join([
            "temperature_2m",
            "relative_humidity_2m",
            "apparent_temperature",
            "is_day",
            "precipitation",
            "weather_code",
            "wind_speed_10m",
            "wind_direction_10m",
            "wind_gusts_10m",
            "cloud_cover",
            "pressure_msl",
        ]),
        "timezone": "auto",
    }
    params.update(extra)

    data = _fetch_weather_json(params, "Weather")

    if not isinstance(data, dict) or "current" not in data:
        raise WeatherError("Weather API returned an unexpected response.")

    WEATHER_CACHE.set(key, data)
    return data


def get_forecast(latitude, longitude, days=5, units="metric"):
    """Fetch daily + hourly forecast in one request (raw API data)."""

    extra = unit_params(units)
    key = (round(latitude, 2), round(longitude, 2), days, units)
    cached = FORECAST_CACHE.get(key)
    if cached is not None:
        return cached

    params = {
        "latitude": latitude,
        "longitude": longitude,
        "daily": ",".join([
            "weather_code",
            "temperature_2m_max",
            "temperature_2m_min",
            "precipitation_sum",
            "precipitation_probability_max",
            "wind_speed_10m_max",
            "sunrise",
            "sunset",
            "uv_index_max",
        ]),
        "hourly": ",".join([
            "temperature_2m",
            "apparent_temperature",
            "relative_humidity_2m",
            "precipitation_probability",
            "precipitation",
            "weather_code",
            "wind_speed_10m",
            "is_day",
        ]),
        "forecast_days": days,
        "timezone": "auto",
    }
    params.update(extra)

    data = _fetch_weather_json(params, "Forecast")

    if (
        not isinstance(data, dict)
        or "daily" not in data
        or "hourly" not in data
    ):
        raise WeatherError("Forecast API returned an unexpected response.")

    FORECAST_CACHE.set(key, data)
    return data


def build_current(data):
    """Raw current-weather data -> friendly dict."""
    c = data["current"]
    return {
        "time": c.get("time"),
        "temperature": c.get("temperature_2m"),
        "feels_like": c.get("apparent_temperature"),
        "humidity": c.get("relative_humidity_2m"),
        "precipitation": c.get("precipitation"),
        "wind_speed": c.get("wind_speed_10m"),
        "wind_direction": c.get("wind_direction_10m"),
        "wind_gusts": c.get("wind_gusts_10m"),
        "cloud_cover": c.get("cloud_cover"),
        "pressure": c.get("pressure_msl"),
        "is_day": bool(c.get("is_day")),
        "weather_code": c.get("weather_code"),
        "conditions": describe_weather(c.get("weather_code")),
    }


def _at(values, i):
    """values[i], or None when the API left that variable out."""
    return values[i] if values and i < len(values) else None


def build_daily(data):
    """Raw daily arrays -> list with one dict per day."""

    daily = data["daily"]
    days = []

    for i, date in enumerate(daily["time"]):
        days.append({
            "date": date,
            "weather_code": daily["weather_code"][i],
            "conditions": describe_weather(daily["weather_code"][i]),
            "temp_max": daily["temperature_2m_max"][i],
            "temp_min": daily["temperature_2m_min"][i],
            "rain_chance": daily["precipitation_probability_max"][i],
            "rain_total": daily["precipitation_sum"][i],
            "wind_max": daily["wind_speed_10m_max"][i],
            "sunrise": daily["sunrise"][i],
            "sunset": daily["sunset"][i],
            "uv_index_max": _at(daily.get("uv_index_max"), i),
        })

    return days


def build_hourly(data, date):
    """Return the 24 hourly entries that belong to one date (YYYY-MM-DD)."""

    hourly = data["hourly"]
    hours = []

    for i, time_text in enumerate(hourly["time"]):
        if not time_text.startswith(date):
            continue

        hours.append({
            "time": time_text,
            "temperature": hourly["temperature_2m"][i],
            "feels_like": hourly["apparent_temperature"][i],
            "humidity": hourly["relative_humidity_2m"][i],
            "rain_chance": hourly["precipitation_probability"][i],
            "rain": hourly["precipitation"][i],
            "wind": hourly["wind_speed_10m"][i],
            "weather_code": hourly["weather_code"][i],
            "conditions": describe_weather(hourly["weather_code"][i]),
            "is_day": _at(hourly.get("is_day"), i),
        })

    return hours


def simplify_units(units):
    """
    Open-Meteo unit names (temperature_2m, wind_speed_10m_max, ...)
    -> simple names (temperature, wind_speed, ...).
    """
    names = {
        "temperature": ("temperature_2m", "temperature_2m_max"),
        "humidity": ("relative_humidity_2m",),
        "precipitation": ("precipitation", "precipitation_sum"),
        "wind_speed": ("wind_speed_10m", "wind_speed_10m_max"),
        "wind_direction": ("wind_direction_10m",),
    }
    simple = {}
    for name, candidates in names.items():
        for candidate in candidates:
            if candidate in units:
                simple[name] = units[candidate]
                break
    return simple

# --------------------------------------------------
# AIR QUALITY
# --------------------------------------------------

# US EPA Air Quality Index bands
AQI_BANDS = (
    (50, "Good", "Air quality is fine for everyone."),
    (100, "Moderate", "Unusually sensitive people should limit long outdoor exertion."),
    (150, "Unhealthy for sensitive groups",
     "Children, older adults and people with asthma should limit time outdoors."),
    (200, "Unhealthy", "Everyone should limit long or heavy outdoor exertion."),
    (300, "Very unhealthy", "Avoid outdoor exertion; keep windows closed."),
)


def aqi_category(aqi):
    if aqi is None:
        return "Unknown", "No air quality reading right now."
    for limit, name, advice in AQI_BANDS:
        if aqi <= limit:
            return name, advice
    return "Hazardous", "Stay indoors and avoid all outdoor activity."


def get_air_quality(latitude, longitude):
    """Current air quality from Open-Meteo (US AQI, PM2.5, PM10, ozone, NO2)."""
    key = (round(latitude, 2), round(longitude, 2))
    cached = AIR_CACHE.get(key)
    if cached is not None:
        return cached

    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current": "us_aqi,pm2_5,pm10,ozone,nitrogen_dioxide",
        "timezone": "auto",
    }
    try:
        response = requests.get(AIR_QUALITY_URL, params=params, timeout=TIMEOUT)
        response.raise_for_status()
        data = response.json()
    except (requests.exceptions.RequestException, ValueError) as error:
        raise WeatherError(f"Air quality service unavailable: {error}")

    current = data.get("current") if isinstance(data, dict) else None
    if not isinstance(current, dict):
        raise WeatherError("Air quality API returned an unexpected response.")

    aqi = current.get("us_aqi")
    category, advice = aqi_category(aqi)
    result = {
        "time": current.get("time"),
        "us_aqi": aqi,
        "category": category,
        "advice": advice,
        "pm2_5": current.get("pm2_5"),
        "pm10": current.get("pm10"),
        "ozone": current.get("ozone"),
        "nitrogen_dioxide": current.get("nitrogen_dioxide"),
        "units": data.get("current_units") or {},
    }
    AIR_CACHE.set(key, result)
    return result
