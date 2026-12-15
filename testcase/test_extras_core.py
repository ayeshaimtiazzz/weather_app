"""Offline tests for extras_core.py. No FastAPI or internet needed."""

import pytest
import requests

import extras_core as ec

AREAS = ["Pakistani", "Indian", "German", "Nigerien", "Nigerian",
         "Canadian", "American", "British", "Greek"]


def meal(meal_id, name, category, area, youtube="", tags=None):
    return {
        "idMeal": meal_id, "strMeal": name, "strCategory": category,
        "strArea": area, "strTags": tags, "strYoutube": youtube,
        "strMealThumb": f"https://img/{meal_id}.jpg",
        "strInstructions": "Cook it.", "strSource": None,
        "strIngredient1": "Chicken", "strMeasure1": "1 kg",
        "strIngredient2": "", "strMeasure2": " ",
    }


# TheMealDB keeps Indian dishes under "India", not "Indian"
MEALS = {
    "1": meal("1", "Chicken Karahi", "Chicken", "India",
              youtube="https://www.youtube.com/watch?v=abc"),
    "2": meal("2", "Lamb Rogan josh", "Lamb", "India"),
    "3": meal("3", "Kachumber Salad", "Side", "India"),
    "4": meal("4", "Seekh Kebab", "Lamb", "India"),
}
SEARCHES = {
    "soup": [meal("10", "Tomato Soup", "Starter", "British")],
    "stew": [meal("11", "Irish Stew", "Lamb", "Irish")],
    "curry": [meal("12", "Thai Green Curry", "Chicken", "Thai")],
    "salad": [meal("13", "Greek Salad", "Vegetarian", "Greek")],
    "grilled": [meal("14", "Grilled Fish", "Seafood", "Greek")],
    "chicken": [meal("15", "Chicken Pie", "Chicken", "British")],
}
calls = []


class Fake:
    def __init__(self, data, status=200):
        self.data, self.status_code = data, status

    def raise_for_status(self):
        if self.status_code >= 400:
            error = requests.exceptions.HTTPError(
                f"{self.status_code} for url: ...&key=SECRET")
            error.response = self
            raise error

    def json(self):
        return self.data


def fake_get(url, params=None, **kwargs):
    calls.append((url, params))
    if "themealdb" in url:
        path = url.rsplit("/", 1)[1]
        if path == "list.php":
            return Fake({"meals": [{"strArea": a} for a in AREAS]})
        if path == "filter.php":
            found = [{"idMeal": m["idMeal"], "strMeal": m["strMeal"],
                      "strMealThumb": m["strMealThumb"]}
                     for m in MEALS.values() if m["strArea"] == params["a"]]
            return Fake({"meals": found or None})
        if path == "lookup.php":
            found = MEALS.get(params["i"])
            return Fake({"meals": [found] if found else None})
        if path == "search.php":
            return Fake({"meals": SEARCHES.get(params["s"])})
    if "googleapis" in url:
        return Fake({"items": [
            {"id": {"videoId": "v1"}, "snippet": {
                "title": "Lahore&#39;s best food", "channelTitle": "Trips",
                "publishedAt": "2026-01-01T00:00:00Z",
                "thumbnails": {"medium": {"url": "https://t/v1.jpg"}}}},
            {"id": {"channelId": "c1"}, "snippet": {"title": "A channel"}},
        ]})
    raise AssertionError(f"unexpected URL {url}")


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(requests, "get", fake_get)
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_MAPS_EMBED_KEY", raising=False)
    ec.MEAL_CACHE._data.clear()
    ec.VIDEO_CACHE._data.clear()
    calls.clear()


def record(country="Pakistan", temps=((5, 15, 10),), units="metric"):
    return {
        "location_name": "Lahore", "country": country,
        "display_name": "Lahore, Punjab, Pakistan",
        "latitude": 31.5, "longitude": 74.3, "units": units,
        "temperatures": [{"date": f"2026-12-0{i + 1}", "temp_min": lo,
                          "temp_max": hi, "temp_mean": mean}
                         for i, (lo, hi, mean) in enumerate(temps)],
    }


# ---------- cuisine names ----------

@pytest.mark.parametrize("country, expected", [
    ("Pakistan", "Pakistani"),
    ("Germany", "German"),        # drops the trailing 'y'
    ("India", "Indian"),
    ("Nigeria", "Nigerian"),
    ("Niger", "Nigerien"),        # ambiguous by rule, so an override
    ("Greece", "Greek"),
    ("United States", "American"),
    ("Unknown", None),
    ("Atlantis", None),
])
def test_cuisine_name(country, expected):
    assert ec.cuisine_name(country, AREAS) == expected


# ---------- temperatures ----------

@pytest.mark.parametrize("temps, units, band", [
    (((5, 15, 10),), "metric", "cold"),
    (((15, 25, 20),), "metric", "mild"),
    (((25, 35, 30),), "metric", "hot"),
    (((80, 100, 90),), "imperial", "hot"),   # 90 °F is about 32 °C
    (((40, 60, None),), "imperial", "cold"),  # no mean: uses (min+max)/2
])
def test_temperature_band(temps, units, band):
    weather = ec.summarize_temperatures(record(temps=temps)["temperatures"], units)
    assert weather["band"] == band


def test_keywords_match_word_starts_only():
    assert ec.keywords_found("Grilled Fish", ec.COOLING) == ["grill"]
    assert ec.keywords_found("Beef Medallions", ec.WARMING) == []   # not 'dal'


# ---------- food ----------

def test_cold_weather_puts_warming_dishes_first():
    food = ec.recommend_food(record(temps=((5, 15, 10),)))
    names = [d["name"] for d in food["dishes"]]
    assert food["cuisine"] == "India"
    assert "nearest cuisine" in food["note"]
    assert names[0] in ("Lamb Rogan josh", "Chicken Karahi")
    assert names[-1] == "Kachumber Salad"


def test_hot_weather_puts_light_dishes_first():
    food = ec.recommend_food(record(temps=((28, 40, 34),)))
    names = [d["name"] for d in food["dishes"]]
    assert names[0] == "Kachumber Salad"
    assert food["dishes"][0]["why"].startswith("Light")


def test_country_name_used_when_cuisine_name_is_empty():
    food = ec.recommend_food(record(country="India"))
    assert food["cuisine"] == "India" and food["note"] is None


def test_video_link_from_mealdb_or_search():
    dishes = {d["name"]: d for d in ec.recommend_food(record())["dishes"]}
    assert dishes["Chicken Karahi"]["video_source"] == "themealdb"
    assert dishes["Seekh Kebab"]["video_source"] == "youtube_search"
    assert "search_query=how+to+cook+Seekh+Kebab" in dishes["Seekh Kebab"]["video_url"]
    assert dishes["Chicken Karahi"]["ingredients"] == ["1 kg Chicken"]


@pytest.mark.parametrize("country", ["Canada", "Unknown"])
def test_no_local_recipes_uses_weather_matched_dishes(country):
    food = ec.recommend_food(record(country=country, temps=((25, 35, 30),)))
    assert food["cuisine"] is None
    assert "around the world" in food["note"]
    assert food["dishes"][0]["name"] in ("Greek Salad", "Grilled Fish")


def test_limit():
    assert len(ec.recommend_food(record(), limit=2)["dishes"]) == 2


def test_recipe_service_down(monkeypatch):
    def down(*args, **kwargs):
        raise requests.exceptions.ConnectionError("down")
    monkeypatch.setattr(requests, "get", down)
    with pytest.raises(ec.ExtrasError):
        ec.recommend_food(record())


def test_recipes_are_cached():
    ec.recommend_food(record())
    count = len(calls)
    ec.recommend_food(record())
    assert len(calls) == count


# ---------- videos ----------

def test_videos_without_key_give_a_link_and_make_no_request():
    result = ec.location_videos(record())
    assert result["source"] == "link" and result["videos"] == []
    assert "Lahore%2C+Pakistan+travel+guide" in result["search_url"]
    assert calls == []


def test_videos_with_key(monkeypatch):
    monkeypatch.setenv("YOUTUBE_API_KEY", "SECRET")
    result = ec.location_videos(record())
    assert result["source"] == "youtube"
    assert len(result["videos"]) == 1                    # channel result skipped
    assert result["videos"][0]["title"] == "Lahore's best food"
    assert result["videos"][0]["url"].endswith("watch?v=v1")


def test_youtube_error_never_shows_the_key(monkeypatch):
    monkeypatch.setenv("YOUTUBE_API_KEY", "SECRET")
    monkeypatch.setattr(requests, "get", lambda *a, **k: Fake({}, status=403))
    with pytest.raises(ec.ExtrasError) as error:
        ec.location_videos(record())
    assert "403" in str(error.value) and "SECRET" not in str(error.value)


# ---------- map ----------

def test_map_links(monkeypatch):
    result = ec.build_map(record())
    assert result["google_maps_url"].endswith("query=31.5%2C74.3")
    assert "embed.html" in result["embed_url"]
    assert "google_embed_url" not in result

    monkeypatch.setenv("GOOGLE_MAPS_EMBED_KEY", "K")
    assert "key=K" in ec.build_map(record())["google_embed_url"]


def test_gps_place_label():
    gps = {**record(country="Unknown"), "location_name": "GPS Location",
           "display_name": "31.5000, 74.3000"}
    assert ec.place_label(gps) == "31.5000, 74.3000"