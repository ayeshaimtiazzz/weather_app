"""
extras_core.py

Extra information for a saved weather record, with NO FastAPI code here:
  - a map of the place (Google Maps links + an OpenStreetMap embed)
  - travel videos of the place (YouTube Data API, or a search link without a key)
  - local dishes, ranked for the record's temperatures (TheMealDB)

Environment variables (both optional):
  YOUTUBE_API_KEY        enables real video results
  GOOGLE_MAPS_EMBED_KEY  adds a Google Maps embed URL (Maps Embed API)
"""

import html
import os
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode

import requests

from weather_core import TIMEOUT, TTLCache

MEALDB_URL = "https://www.themealdb.com/api/json/v1/1"
YOUTUBE_SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"

MEAL_CACHE = TTLCache(ttl_seconds=24 * 3600)   # recipes rarely change
VIDEO_CACHE = TTLCache(ttl_seconds=6 * 3600)   # one search costs 100 quota units

COLD_BELOW_C = 15     # average below this: warming dishes first
HOT_ABOVE_C = 25      # average above this: light, cooling dishes first
LOOKUP_LIMIT = 12     # full recipes fetched per request before final ranking

# Words in a dish's name or tags that suggest a hot, filling dish ...
WARMING = (
    "soup", "stew", "curry", "broth", "casserole", "pie", "roast", "chili",
    "chilli", "hotpot", "hot pot", "goulash", "ramen", "pho", "porridge",
    "dal", "dhal", "daal", "karahi", "korma", "nihari", "haleem", "handi",
    "rogan", "braise", "bake", "tagine", "stroganoff", "lasagne", "risotto",
    "chowder", "dumpling", "pudding",
)
# ... or a light, cooling one
COOLING = (
    "salad", "grill", "ceviche", "gazpacho", "cold", "kebab", "kabab",
    "skewer", "taco", "sushi", "wrap", "raita", "lassi", "smoothie",
    "sorbet", "ice cream", "lemonade", "tabbouleh", "poke", "fresh", "summer",
)
# Heavier categories lean warming (+), lighter ones lean cooling (-)
CATEGORY_LEAN = {
    "Beef": 1, "Lamb": 1, "Goat": 1, "Pork": 1,
    "Seafood": -1, "Vegetarian": -1, "Vegan": -1, "Starter": -1, "Side": -1,
}
# When the weather picks dishes from anywhere, search for these
GLOBAL_SEARCHES = {
    "cold": ("soup", "stew", "curry"),
    "hot": ("salad", "grilled"),
    "mild": ("chicken", "salad", "stew"),
}

# Country -> cuisine name, where the name can't be derived from the country
CUISINE_OVERRIDES = {
    "united states": "American", "united states of america": "American",
    "united kingdom": "British", "england": "British", "scotland": "British",
    "wales": "British", "northern ireland": "British",
    "netherlands": "Dutch", "the netherlands": "Dutch",
    "france": "French", "spain": "Spanish", "greece": "Greek",
    "turkey": "Turkish", "türkiye": "Turkish", "portugal": "Portuguese",
    "poland": "Polish", "philippines": "Filipino", "thailand": "Thai",
    "ireland": "Irish", "sweden": "Swedish", "denmark": "Danish",
    "finland": "Finnish", "norway": "Norwegian", "switzerland": "Swiss",
    "belgium": "Belgian", "lebanon": "Lebanese", "afghanistan": "Afghan",
    "myanmar": "Burmese", "côte d'ivoire": "Ivorian", "ivory coast": "Ivorian",
    "united arab emirates": "Emirati", "niger": "Nigerien",
    "guinea": "Guinean", "slovakia": "Slovak", "slovenia": "Slovene",
    "cyprus": "Cypriot", "czech republic": "Czech", "laos": "Laotian",
    "maldives": "Maldivan", "mauritius": "Mauritian", "seychelles": "Seychellois",
    "turkmenistan": "Turkmen", "kyrgyzstan": "Kirghiz", "tajikistan": "Tadzhik",
    "botswana": "Motswana", "lesotho": "Mosotho", "madagascar": "Malagasy",
    "north macedonia": "Macedonian", "dominican republic": "Dominican",
    "democratic republic of the congo": "Congolese", "congo": "Congolese",
    "el salvador": "Salvadoran", "honduras": "Honduran",
    "trinidad and tobago": "Trinidadian", "barbados": "Barbadian",
    "bahamas": "Bahamian", "the bahamas": "Bahamian",
}
# TheMealDB has no recipes yet for many cuisines; use a close one instead.
# Extend as needed (values are country names).
NEARBY_CUISINES = {
    "pakistan": ("India",),
    "bangladesh": ("India",),
    "nepal": ("India",),
    "sri lanka": ("India",),
    "bhutan": ("India",),
}
UNKNOWN_PLACES = ("", "unknown", "user provided", "gps location")


class ExtrasError(Exception):
    """An extra service (TheMealDB, YouTube) failed."""


# --------------------------------------------------
# SHARED HELPERS
# --------------------------------------------------

def place_label(record):
    """'Lahore, Pakistan' (falls back to the full address)."""
    parts = [
        p for p in (record.get("location_name"), record.get("country"))
        if p and p.strip().lower() not in UNKNOWN_PLACES
    ]
    return ", ".join(parts) or record.get("display_name") or "this place"


def youtube_search_url(query):
    return "https://www.youtube.com/results?" + urlencode({"search_query": query})


# --------------------------------------------------
# MAP
# --------------------------------------------------

def build_map(record, zoom=12):
    """Map links for the record's coordinates. No network calls."""
    lat, lon = record["latitude"], record["longitude"]
    point = f"{lat},{lon}"
    half = 0.05    # about 5 km around the point
    bbox = ",".join(str(round(v, 5)) for v in (
        max(lon - half, -180), max(lat - half, -90),
        min(lon + half, 180), min(lat + half, 90),
    ))

    result = {
        "label": place_label(record),
        "latitude": lat,
        "longitude": lon,
        "google_maps_url": "https://www.google.com/maps/search/?"
                           + urlencode({"api": 1, "query": point}),
        "directions_url": "https://www.google.com/maps/dir/?"
                          + urlencode({"api": 1, "destination": point}),
        "openstreetmap_url": f"https://www.openstreetmap.org/?mlat={lat}"
                             f"&mlon={lon}#map={zoom}/{lat}/{lon}",
        # Works in an <iframe> with no key
        "embed_url": "https://www.openstreetmap.org/export/embed.html?"
                     + urlencode({"bbox": bbox, "layer": "mapnik", "marker": point}),
    }

    # The Embed API key is used in the browser, so restrict it by HTTP referrer
    key = os.getenv("GOOGLE_MAPS_EMBED_KEY")
    if key:
        result["google_embed_url"] = (
            "https://www.google.com/maps/embed/v1/place?"
            + urlencode({"key": key, "q": point, "zoom": zoom})
        )
    return result


# --------------------------------------------------
# YOUTUBE
# --------------------------------------------------

def _video(item):
    snippet = item.get("snippet") or {}
    video_id = item["id"]["videoId"]
    thumbnails = snippet.get("thumbnails") or {}
    thumbnail = (thumbnails.get("medium") or thumbnails.get("default") or {})
    return {
        # YouTube sends titles HTML-escaped (&#39; for ')
        "title": html.unescape(snippet.get("title", "")),
        "channel": html.unescape(snippet.get("channelTitle", "")),
        "published_at": snippet.get("publishedAt"),
        "video_id": video_id,
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "embed_url": f"https://www.youtube.com/embed/{video_id}",
        "thumbnail": thumbnail.get("url"),
    }


def search_videos(query, limit=5):
    """
    YouTube search. Without YOUTUBE_API_KEY, returns a search link and
    no videos instead of failing.
    """
    result = {
        "query": query,
        "search_url": youtube_search_url(query),
        "source": "link",
        "videos": [],
    }
    key = os.getenv("YOUTUBE_API_KEY")
    if not key:
        result["message"] = ("Set YOUTUBE_API_KEY to get video results. "
                             "Showing a YouTube search link instead.")
        return result

    cache_key = (query.lower(), limit)
    videos = VIDEO_CACHE.get(cache_key)
    if videos is None:
        params = {
            "part": "snippet", "q": query, "type": "video",
            "maxResults": limit, "safeSearch": "strict", "key": key,
        }
        # Error texts from requests contain the URL, and so the API key:
        # never pass them on to the client.
        try:
            response = requests.get(YOUTUBE_SEARCH_URL, params=params,
                                    timeout=TIMEOUT)
            response.raise_for_status()
            items = response.json().get("items") or []
            videos = [_video(i) for i in items
                      if (i.get("id") or {}).get("videoId")]
        except requests.exceptions.HTTPError as error:
            status = getattr(error.response, "status_code", "error")
            raise ExtrasError(f"YouTube returned HTTP {status}.")
        except (requests.exceptions.RequestException,
                ValueError, KeyError, TypeError, AttributeError):
            raise ExtrasError("YouTube is unavailable.")
        VIDEO_CACHE.set(cache_key, videos)

    return {**result, "source": "youtube", "videos": videos}


def location_videos(record, limit=5):
    label = place_label(record)
    return {"label": label, **search_videos(f"{label} travel guide", limit)}


# --------------------------------------------------
# FOOD: temperatures
# --------------------------------------------------

def summarize_temperatures(temperatures, units):
    """Average temperature of a record and its band: cold / mild / hot."""
    means, lows, highs = [], [], []
    for t in temperatures:
        low, high, mean = t.get("temp_min"), t.get("temp_max"), t.get("temp_mean")
        if mean is None and low is not None and high is not None:
            mean = (low + high) / 2
        if mean is not None:
            means.append(mean)
        if low is not None:
            lows.append(low)
        if high is not None:
            highs.append(high)

    symbol = "°F" if units == "imperial" else "°C"
    if not means:
        return {"average_temp": None, "coldest": None, "warmest": None,
                "unit": symbol, "band": "mild",
                "summary": "No temperatures saved, so dishes are not sorted by weather."}

    average = sum(means) / len(means)
    celsius = (average - 32) * 5 / 9 if units == "imperial" else average

    if celsius < COLD_BELOW_C:
        band, advice = "cold", "warming dishes come first"
    elif celsius > HOT_ABOVE_C:
        band, advice = "hot", "light, cooling dishes come first"
    else:
        band, advice = "mild", "you get a mix of local favourites"

    return {
        "average_temp": round(average, 1),
        "coldest": min(lows) if lows else None,
        "warmest": max(highs) if highs else None,
        "unit": symbol,
        "band": band,
        "summary": f"{band.capitalize()}: averages {average:.1f} {symbol}, so {advice}.",
    }


# --------------------------------------------------
# FOOD: scoring a dish for the weather
# --------------------------------------------------

def keywords_found(text, keywords):
    """Keywords that start a word of the text ('grill' finds 'Grilled')."""
    words = re.findall(r"[a-z]+", (text or "").lower())
    padded = " " + " ".join(words)
    found = []
    for keyword in keywords:
        if " " in keyword:
            hit = f" {keyword}" in padded
        else:
            hit = any(w.startswith(keyword) for w in words)
        if hit:
            found.append(keyword)
    return found


def heat_of(meal):
    """Above 0: a warming dish. Below 0: a cooling one."""
    text = f"{meal.get('strMeal', '')} {meal.get('strTags') or ''}"
    warm = keywords_found(text, WARMING)
    cool = keywords_found(text, COOLING)
    heat = 2 * len(warm) - 2 * len(cool) + CATEGORY_LEAN.get(meal.get("strCategory"), 0)
    return heat, warm, cool


def score_for_band(heat, band):
    if band == "cold":
        return heat
    if band == "hot":
        return -heat
    return 0      # mild: keep the cuisine's own order


def reason_for(meal, band):
    heat, warm, cool = heat_of(meal)
    area = meal.get("strArea")
    if band == "cold" and warm:
        return f"Warming {warm[0]} for cold weather."
    if band == "hot" and cool:
        return f"Light {cool[0]} dish for hot weather."
    if band == "cold" and heat < 0:
        return "Lighter dish, better on a warmer day."
    if band == "hot" and heat > 0:
        return "Heavy dish, better on a cooler day."
    # TheMealDB names areas "India" or "Canadian", so keep the wording neutral
    return "A classic local dish." if area else "A popular dish."


def ingredients_of(meal):
    items = []
    for i in range(1, 21):
        name = (meal.get(f"strIngredient{i}") or "").strip()
        measure = (meal.get(f"strMeasure{i}") or "").strip()
        if name:
            items.append(f"{measure} {name}".strip())
    return items


def to_dish(meal, band):
    name = meal["strMeal"]
    video = (meal.get("strYoutube") or "").strip()
    return {
        "id": meal["idMeal"],
        "name": name,
        "cuisine": meal.get("strArea"),
        "category": meal.get("strCategory"),
        "why": reason_for(meal, band),
        "thumbnail": meal.get("strMealThumb"),
        "ingredients": ingredients_of(meal),
        "instructions": (meal.get("strInstructions") or "").strip(),
        "source_url": meal.get("strSource") or None,
        # TheMealDB links a cooking video for many dishes; otherwise a
        # search link, so no YouTube quota is spent per dish
        "video_url": video or youtube_search_url(f"how to cook {name}"),
        "video_source": "themealdb" if video else "youtube_search",
    }


# --------------------------------------------------
# FOOD: TheMealDB
# --------------------------------------------------

def _mealdb(path, params):
    """Call TheMealDB; returns the 'meals' list ([] when there are none)."""
    key = (path, tuple(sorted(params.items())))
    cached = MEAL_CACHE.get(key)
    if cached is not None:
        return cached

    try:
        response = requests.get(f"{MEALDB_URL}/{path}", params=params,
                                timeout=TIMEOUT)
        response.raise_for_status()
        meals = response.json().get("meals")
    except (requests.exceptions.RequestException,
            ValueError, AttributeError) as error:
        raise ExtrasError(f"Recipe service (TheMealDB) is unavailable: {error}")

    meals = meals if isinstance(meals, list) else []
    MEAL_CACHE.set(key, meals)
    return meals


def cuisine_name(country, areas):
    """
    'Pakistan' -> 'Pakistani', 'Germany' -> 'German', 'France' -> 'French'.
    Matches the country against TheMealDB's cuisine list, dropping
    trailing vowels until exactly one cuisine starts with it.
    """
    name = (country or "").strip().lower()
    if name in UNKNOWN_PLACES:
        return None
    if name in CUISINE_OVERRIDES:
        return CUISINE_OVERRIDES[name]

    areas = {a.lower(): a for a in areas}
    stem = name
    while len(stem) >= 4:
        matches = [a for low, a in areas.items() if low.startswith(stem)]
        if len(matches) == 1:
            return matches[0]
        if matches or stem[-1] not in "aeiouy":
            return None
        stem = stem[:-1]
    return None


def area_candidates(country, areas):
    """TheMealDB stores some dishes under 'India', others under 'Indian'."""
    if (country or "").strip().lower() in UNKNOWN_PLACES:
        return []
    names = [country.strip(), cuisine_name(country, areas)]
    return list(dict.fromkeys(n for n in names if n))


def local_meals(country):
    """
    Short meal entries for the country's cuisine.
    Returns (cuisine used, meals, note or None).
    """
    if (country or "").strip().lower() in UNKNOWN_PLACES:
        return None, [], None

    areas = [m["strArea"] for m in _mealdb("list.php", {"a": "list"})
             if m.get("strArea")]

    for area in area_candidates(country, areas):
        meals = _mealdb("filter.php", {"a": area})
        if meals:
            return area, meals, None

    for neighbour in NEARBY_CUISINES.get(country.strip().lower(), ()):
        for area in area_candidates(neighbour, areas):
            meals = _mealdb("filter.php", {"a": area})
            if meals:
                note = (f"TheMealDB has no {country} recipes yet, so these "
                        f"come from the nearest cuisine it has ({neighbour}).")
                return area, meals, note

    return None, [], None


def lookup_meals(ids):
    """Full recipes for several ids, in parallel."""
    with ThreadPoolExecutor(max_workers=6) as pool:
        batches = list(pool.map(lambda i: _mealdb("lookup.php", {"i": i}), ids))
    return [batch[0] for batch in batches if batch]


def weather_matched_meals(band):
    """Dishes from anywhere that suit the weather (search returns full recipes)."""
    found = {}
    for term in GLOBAL_SEARCHES[band]:
        for meal in _mealdb("search.php", {"s": term}):
            found.setdefault(meal["idMeal"], meal)
    return list(found.values())


def recommend_food(record, limit=5):
    """Local dishes for the record's country, best for its temperatures first."""
    weather = summarize_temperatures(record["temperatures"], record["units"])
    band = weather["band"]
    country = record.get("country") or ""

    cuisine, listed, note = local_meals(country)
    meals = []
    if listed:
        # Only names are known here: rank by name, fetch the best few in full
        listed = sorted(
            listed,
            key=lambda m: -score_for_band(heat_of(m)[0], band),
        )
        meals = lookup_meals([m["idMeal"] for m in listed[:LOOKUP_LIMIT]])

    if not meals:
        cuisine = None
        if country.strip().lower() in UNKNOWN_PLACES:
            note = ("The country is unknown, so these are weather-matched "
                    "dishes from around the world.")
        else:
            note = (f"TheMealDB has no {country} recipes yet, so these are "
                    "weather-matched dishes from around the world.")
        meals = weather_matched_meals(band)

    # sorted() is stable, so ties keep TheMealDB's order
    ranked = sorted(meals, key=lambda m: -score_for_band(heat_of(m)[0], band))
    return {
        "label": place_label(record),
        "cuisine": cuisine,
        "note": note,
        "weather": weather,
        "dishes": [to_dish(m, band) for m in ranked[:limit]],
    }
