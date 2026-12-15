import math
import re
from datetime import datetime
import difflib
import requests
from math import isfinite
from concurrent.futures import ThreadPoolExecutor


# API endpoints
GEOCODING_URL = "https://nominatim.openstreetmap.org/search"
OPEN_METEO_GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"

# Identify the application to the geocoding service
HEADERS = {
    "User-Agent": "AURA-Weather-CLI/1.0 (personal educational project)"
}

TIMEOUT = 10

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


# Custom exceptions
class InvalidLocationError(Exception):
    pass


class LocationNotFoundError(Exception):
    pass


class GeocodingError(Exception):
    pass


class WeatherError(Exception):
    pass


# --------------------------------------------------
# 1. GPS COORDINATES
# --------------------------------------------------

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


# --------------------------------------------------
# 2. SPELLING CORRECTION (no hard-coded place list)
# --------------------------------------------------

def similarity(a, b):
    return difflib.SequenceMatcher(
        None, a.lower().strip(), b.lower().strip()
    ).ratio()


def search_open_meteo(query, original, count=3):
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
    except (requests.exceptions.RequestException, ValueError):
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
          (islanabd -> islamabd, lslamabad -> islamabad)
    - insert a missing vowel (islamabd -> islamabad)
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


def clean_variants(original, variants):
    """Remove duplicates, the original text, and very short strings."""
    seen = {original}
    unique = []
    for v in variants:
        if len(v) >= 3 and v not in seen:
            seen.add(v)
            unique.append(v)
    return unique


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


# --------------------------------------------------
# 3. GEOCODING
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


def nominatim_to_location(result, fallback_name):
    address = result.get("address", {})
    return {
        "name": result.get("name") or fallback_name,
        "country": address.get("country", "Unknown"),
        "display_name": result.get("display_name", fallback_name),
        "latitude": float(result["lat"]),
        "longitude": float(result["lon"]),
    }


def nominatim_label(result):
    """Short readable label for menus."""
    address = result.get("address", {})
    parts = [
        result.get("name"),
        address.get("state") or address.get("county"),
        address.get("country"),
    ]
    return ", ".join(p for p in parts if p)


def choose_from_menu(options, labels):
    """Ask the user to pick one option. Returns the chosen option."""
    print("\nDid you mean one of these locations?")
    for index, label in enumerate(labels, start=1):
        print(f"{index}. {label}")
    print("0. None of these")

    valid = [str(i) for i in range(len(options) + 1)]

    while True:
        choice = input(f"\nSelect a location (0-{len(options)}): ").strip()

        if choice in valid:
            if choice == "0":
                raise LocationNotFoundError(
                    "Please try entering the location again."
                )
            return options[int(choice) - 1]

        print(f"Invalid choice. Enter a number from 0 to {len(options)}.")


def get_coordinates(location):

    # 1. GPS coordinates
    if is_gps_coordinates(location):
        try:
            latitude, longitude = map(float, location.split(","))
            validate_coordinates(latitude, longitude)
            return {
                "name": "GPS Location",
                "country": "User Provided",
                "latitude": latitude,
                "longitude": longitude
            }
        except ValueError:
            raise InvalidLocationError("Invalid GPS coordinates.")

    has_digit = any(ch.isdigit() for ch in location)

    # 2. "postal code, country"  (e.g. "44000, Pakistan")
    match = re.match(r"^([A-Za-z0-9\- ]{3,10})\s*,\s*(.+)$", location)
    if match and any(ch.isdigit() for ch in match.group(1)):
        results = search_nominatim({
            "postalcode": match.group(1).strip(),
            "country": match.group(2).strip(),
        })
        if results:
            return nominatim_to_location(results[0], location)

    # 3. Free-text search
    if has_digit:
        # Postal codes repeat across countries, so look at several results
        results = search_nominatim({"q": location}, limit=5)
        valid = [r for r in results if is_relevant_location(location, r)]

        # Keep one result per country
        per_country = {}
        for r in valid:
            country = r.get("address", {}).get("country", "Unknown")
            per_country.setdefault(country, r)
        valid = list(per_country.values())

        if len(valid) == 1:
            return nominatim_to_location(valid[0], location)

        if len(valid) > 1:
            print("\nThat code exists in more than one country.")
            chosen = choose_from_menu(valid, [nominatim_label(r) for r in valid])
            return nominatim_to_location(chosen, location)

        raise LocationNotFoundError(
            f"Could not find '{location}'. Try 'code, country' "
            "(for example '44000, Pakistan') or a city name."
        )

    results = search_nominatim({"q": location}, limit=5)
    for result in results:
        if is_relevant_location(location, result):
            return nominatim_to_location(result, location)

    # 4. Nothing found: try spelling correction
    print("\nLocation not found. Checking possible corrections...")

    # Allow "lahor, pakistan": correct the name, use the country as a filter
    name_part, _, country_hint = location.partition(",")
    suggestions = get_location_suggestions(name_part)

    if country_hint.strip():
        matched = [
            s for s in suggestions
            if similarity(country_hint, s["country"]) >= 0.6
        ]
        suggestions = matched or suggestions

    if not suggestions:
        raise LocationNotFoundError(
            f"No matching location found for '{location}'."
        )

    def to_location(item):
        return {
            "name": item["name"],
            "country": item["country"],
            "display_name": item["label"],
            "latitude": item["latitude"],
            "longitude": item["longitude"],
        }

    best = suggestions[0]

    # The text is already a correct place name (nothing to correct)
    if best["score"] >= 0.99:
        return to_location(best)

    # Auto-correct only if no differently named place is almost as good
    rivals = [
        s for s in suggestions[1:]
        if s["name"].lower() != best["name"].lower()
        and s["score"] >= best["score"] - 0.1
    ]
    better = [s for s in suggestions if s["score"] > best["score"] + 0.1]

    if best["score"] >= 0.85 and not rivals and not better:
        print(f"Showing results for '{best['name']}' "
              f"instead of '{name_part.strip()}'.")
        return to_location(best)

    options = suggestions[:3]
    chosen = choose_from_menu(options, [s["label"] for s in options])
    return to_location(chosen)


# --------------------------------------------------
# 4. FETCH WEATHER
# --------------------------------------------------

def get_weather(latitude, longitude):
    """Fetch current weather using Open-Meteo."""

    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current": [
            "temperature_2m",
            "relative_humidity_2m",
            "apparent_temperature",
            "is_day",
            "precipitation",
            "weather_code",
            "wind_speed_10m",
            "wind_direction_10m"
        ],
        "timezone": "auto"
    }

    try:
        response = requests.get(WEATHER_URL, params=params, timeout=TIMEOUT)
        response.raise_for_status()
        data = response.json()

        if not isinstance(data, dict) or "current" not in data:
            raise WeatherError("Weather API returned an unexpected response.")

        return data

    except requests.exceptions.Timeout:
        raise WeatherError("Weather API request timed out.")

    except requests.exceptions.HTTPError as error:
        raise WeatherError(f"Weather API returned an HTTP error: {error}")

    except requests.exceptions.RequestException as error:
        raise WeatherError(f"Could not connect to weather API: {error}")

    except (ValueError, TypeError) as error:
        raise WeatherError(f"Invalid weather response: {error}")


# --------------------------------------------------
# 5. DISPLAY WEATHER
# --------------------------------------------------

def print_weather(location, weather):

    current = weather["current"]
    units = weather["current_units"]

    print("\n" + "=" * 45)
    print("           AURA WEATHER REPORT")
    print("=" * 45)

    print(f"Location:          {location['name']}")
    print(f"Country:           {location['country']}")

    if "display_name" in location:
        print(f"Full Address:      {location['display_name']}")

    print("-" * 45)

    print(f"Conditions:        {describe_weather(current.get('weather_code'))}")
    print(f"Temperature:       {current['temperature_2m']} "
          f"{units['temperature_2m']}")
    print(f"Feels Like:        {current['apparent_temperature']} "
          f"{units['apparent_temperature']}")
    print(f"Humidity:          {current['relative_humidity_2m']} "
          f"{units['relative_humidity_2m']}")
    print(f"Precipitation:     {current['precipitation']} "
          f"{units['precipitation']}")
    print(f"Wind Speed:        {current['wind_speed_10m']} "
          f"{units['wind_speed_10m']}")
    print(f"Wind Direction:    {current['wind_direction_10m']} "
          f"{units['wind_direction_10m']}")
    print(f"Daytime:           {'Yes' if current['is_day'] else 'No'}")
    print(f"Updated At:        {current['time']}")

    print("=" * 45)


# --------------------------------------------------
# 6. FORECAST (5 days + 24 hours per day)
# --------------------------------------------------

def describe_weather(code):
    """Turn a WMO weather code into readable text."""
    if code is None:
        return "Unknown"
    return WEATHER_CODES.get(code, "Unknown")


def get_forecast(latitude, longitude, days=5):
    """Fetch daily + hourly forecast in one Open-Meteo request."""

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
        ]),
        "hourly": ",".join([
            "temperature_2m",
            "apparent_temperature",
            "relative_humidity_2m",
            "precipitation_probability",
            "precipitation",
            "weather_code",
            "wind_speed_10m",
        ]),
        "forecast_days": days,
        "timezone": "auto",
    }

    try:
        response = requests.get(WEATHER_URL, params=params, timeout=TIMEOUT)
        response.raise_for_status()
        data = response.json()

        if (
            not isinstance(data, dict)
            or "daily" not in data
            or "hourly" not in data
        ):
            raise WeatherError("Forecast API returned an unexpected response.")

        return data

    except requests.exceptions.Timeout:
        raise WeatherError("Forecast API request timed out.")

    except requests.exceptions.HTTPError as error:
        raise WeatherError(f"Forecast API returned an HTTP error: {error}")

    except requests.exceptions.RequestException as error:
        raise WeatherError(f"Could not connect to forecast API: {error}")

    except (ValueError, TypeError) as error:
        raise WeatherError(f"Invalid forecast response: {error}")


def build_daily(data):
    """Turn the raw daily arrays into a list of one dict per day."""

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
        })

    return days


def build_hourly(data, date):
    """Return the 24 hourly entries that belong to one date (YYYY-MM-DD)."""

    hourly = data["hourly"]
    hours = []

    for i, time in enumerate(hourly["time"]):
        if not time.startswith(date):
            continue

        hours.append({
            "time": time,
            "temperature": hourly["temperature_2m"][i],
            "feels_like": hourly["apparent_temperature"][i],
            "humidity": hourly["relative_humidity_2m"][i],
            "rain_chance": hourly["precipitation_probability"][i],
            "rain": hourly["precipitation"][i],
            "wind": hourly["wind_speed_10m"][i],
            "weather_code": hourly["weather_code"][i],
            "conditions": describe_weather(hourly["weather_code"][i]),
        })

    return hours


def fmt(value, unit=""):
    """Format a value for printing; the API sometimes returns null."""
    if value is None:
        return "-"
    return f"{value}{unit}"


def format_date(date):
    """'2026-12-04' -> 'Fri 04 Dec'"""
    return datetime.strptime(date, "%Y-%m-%d").strftime("%a %d %b")


def print_forecast(location, days, units):
    """Print the multi-day summary table."""

    temp_unit = units["temperature_2m_max"]
    wind_unit = units["wind_speed_10m_max"]

    print("\n" + "=" * 82)
    print(f"  {len(days)}-DAY FORECAST: {location['name']}, {location['country']}")
    print("=" * 82)
    print(
        f"{'#':<3}{'Date':<13}{'Conditions':<23}{'Min / Max':<18}"
        f"{'Rain':<7}{'Rain mm':<10}{'Wind max'}"
    )
    print("-" * 82)

    for number, day in enumerate(days, start=1):
        temps = f"{fmt(day['temp_min'])} / {fmt(day['temp_max'])} {temp_unit}"
        print(
            f"{number:<3}"
            f"{format_date(day['date']):<13}"
            f"{day['conditions'][:21]:<23}"
            f"{temps:<18}"
            f"{fmt(day['rain_chance'], '%'):<7}"
            f"{fmt(day['rain_total']):<10}"
            f"{fmt(day['wind_max'])} {wind_unit}"
        )

    print("=" * 82)


def print_hourly(location, day, hours, units, now_hour=None):
    """Print the 24-hour breakdown for one day."""

    temp_unit = units["temperature_2m"]
    wind_unit = units["wind_speed_10m"]

    print("\n" + "=" * 82)
    print(
        f"  HOURLY FORECAST: {location['name']}, "
        f"{format_date(day['date'])}"
    )
    print(f"  Sunrise {day['sunrise'][11:16]}   Sunset {day['sunset'][11:16]}")
    print("=" * 82)
    print(
        f"{'Time':<7}{'Conditions':<23}{'Temp':<10}{'Feels':<10}"
        f"{'Rain':<7}{'Humidity':<10}{'Wind'}"
    )
    print("-" * 82)

    for hour in hours:
        marker = "  <- now" if now_hour and hour["time"][:13] == now_hour else ""
        print(
            f"{hour['time'][11:16]:<7}"
            f"{hour['conditions'][:21]:<23}"
            f"{fmt(hour['temperature'], ' ' + temp_unit):<10}"
            f"{fmt(hour['feels_like'], ' ' + temp_unit):<10}"
            f"{fmt(hour['rain_chance'], '%'):<7}"
            f"{fmt(hour['humidity'], '%'):<10}"
            f"{fmt(hour['wind'])} {wind_unit}{marker}"
        )

    print("=" * 82)


def show_forecast(location, weather):
    """Show the 5-day table, then let the user open any day's hourly view."""

    data = get_forecast(location["latitude"], location["longitude"])
    days = build_daily(data)

    print_forecast(location, days, data["daily_units"])

    # e.g. "2026-12-04T15" so we can mark the current hour
    now_hour = weather["current"]["time"][:13]

    while True:
        choice = input(
            f"\nEnter a day number (1-{len(days)}) for the hourly forecast, "
            "or press Enter to search another location: "
        ).strip()

        if choice == "":
            break

        if choice.isdigit() and 1 <= int(choice) <= len(days):
            day = days[int(choice) - 1]
            hours = build_hourly(data, day["date"])
            print_hourly(location, day, hours, data["hourly_units"], now_hour)
        else:
            print(f"Invalid choice. Enter a number from 1 to {len(days)}.")


# --------------------------------------------------
# 7. MAIN APPLICATION
# --------------------------------------------------

def main():

    print("\nWelcome to AURA Weather Assistant!")
    print("---------------------------------")

    print("You can enter:")
    print("1. City name")
    print("2. Postal / ZIP code (e.g. 44000, Pakistan)")
    print("3. GPS coordinates")
    print("4. Landmark")

    while True:

        location_input = input(
            "\nEnter a location (or type 'exit'): "
        ).strip()

        if location_input.lower() == "exit":
            print("Closing AURA Weather Assistant.")
            break

        if not location_input:
            print("Error: Location cannot be empty.")
            continue

        try:
            print("\nFinding your location...")

            location = get_coordinates(location_input)

            print(f"Location found: {location['name']}, "
                  f"{location['country']}")

            print("Fetching weather information...")

            weather = get_weather(location["latitude"], location["longitude"])

            print_weather(location, weather)

            show_forecast(location, weather)

        except InvalidLocationError as error:
            print(f"\nInvalid Input: {error}")

        except LocationNotFoundError as error:
            print(f"\nLocation Error: {error}")

        except GeocodingError as error:
            print(f"\nGeocoding Error: {error}")

        except WeatherError as error:
            print(f"\nWeather Error: {error}")

        except Exception as error:
            print(f"\nUnexpected Error: {error}")

        print("\nYou can try another location.")


if __name__ == "__main__":
    main()