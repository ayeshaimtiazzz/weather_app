# Weather App - PM Accelerator Tech Assignment

**Author:** Ayesha Imtiaz

**Assessment completed:** **Full Stack**: Tech Assessment #1 (Frontend) **and** Tech Assessment #2 (Backend)

**Demo video:** (https://drive.google.com/file/d/1e7A3EdT-zl0FVPhJjB8gPLc3taMwhUW4/view?usp=sharing)

A full-stack weather app: search any place by city, landmark, postal code or GPS coordinates; get the
current weather and a 5-day forecast; save temperature records for any date range in a database;
create, read, update, delete and export them; and get local dishes picked for the forecast.

- **Frontend:** React 19 + Vite (JavaScript, no UI libraries)
- **Backend:** Python, FastAPI (REST API with Swagger docs)
- **Database:** SQLite
- **External APIs:** Open-Meteo (weather, history, air quality), Nominatim/OpenStreetMap (geocoding),
  TheMealDB (recipes), ipwho.is (IP location), YouTube Data API (optional)


---

## Quick start

You need **Python 3.10+** and **Node.js 18+**.

### 1. Backend

```bash
# from the project root (weather_app/)
python -m venv .venv
.venv\Scripts\activate            # Windows
# source .venv/bin/activate       # macOS / Linux

pip install -r requirements.txt

cd backend
python -m uvicorn server:app --reload
```

- API: http://127.0.0.1:8000
- Interactive API docs (Swagger): http://127.0.0.1:8000/docs
- The SQLite database `backend/weather.db` is created automatically on first run.

### 2. Frontend (in a second terminal)

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173

### 3. Tests

```bash
# from the project root, with the virtual environment active
python -m pytest testcase -v
```

All tests run **offline**: external APIs are faked, so they are fast and repeatable and can also test
outages. To also check the real APIs:

```bash
$env:RUN_LIVE="1"; python -m pytest testcase/test_live.py -v     # PowerShell
RUN_LIVE=1 python -m pytest testcase/test_live.py -v             # macOS / Linux
```

---

## Features

### Tech Assessment #1: Frontend

| Requirement | How it is done |
|---|---|
| Enter a location in any form | City, town, landmark (`Eiffel Tower`), postal code (`44000, Pakistan`), GPS (`33.68,73.04`). Suggestions while typing, automatic spelling correction (`lahor` → Lahore), and a "which place did you mean?" picker when a name matches several places |
| Show the weather clearly | Large "now" card (temperature, feels like, high/low, rain chance, wind), hourly strip with a temperature line, detail tiles (humidity, wind direction, gusts, pressure, cloud cover, UV, sunrise/sunset, rain) |
| Weather at the current location | **My location** uses browser GPS; if permission is refused, it falls back to IP-based location and says so |
| Icons / images | Custom SVG weather icons (day and night versions), dish photos |
| **1.1 Five-day forecast** | Day rows with icon, rain chance and a colour-coded temperature range bar; expands to 10 days; click a day for its hourly forecast |
| **1.2 Error handling** | Place not found, ambiguous place, weather service down (with *Try again*), backend not running, request timeout, invalid input. If one part fails (e.g. air quality), only that card shows an error |
| Responsive design | Desktop (sidebar), tablet (top bar), phone (icon tabs, records table turns into cards) |

**Responsive techniques:** CSS Grid with `minmax(0, 1fr)`, Flexbox wrapping, `clamp()` for fluid type and
spacing, `auto-fill` grids, `aspect-ratio`, horizontal scroll with scroll-snap, SVG charts scaled with
`viewBox`, media queries at 640px and 1024px, and `prefers-reduced-motion`.

**Thinking like a traveller:** a "Good to know" card turns the data into practical advice: take an
umbrella (and when), sunscreen for high UV, frost warnings, heat warnings, strong gusts, poor air quality,
big temperature swings, and tomorrow being much colder or warmer.

### Tech Assessment #2: Backend

#### 2.1 CRUD (SQLite)

| Operation | How |
|---|---|
| **Create** | `POST /records`: a location and a date range → daily min/max/mean temperatures, stored in the database. Every search on the Today page is also **saved automatically** (`POST /records/from-search`) with its 5-day forecast; searching the same place again on the same day updates that record instead of creating a copy |
| Date validation | End date not before start date; not before 1940-01-01; at most 15 days into the future; at most 366 days long |
| Location validation | The place must exist (404 if not); fuzzy matching corrects spelling; ambiguous names return 409 with candidates to choose from |
| **Read** | `GET /records` (paged list), `GET /records/{id}` (one record with all its days). The app shows a chart and a daily table |
| **Update** | `PATCH /records/{id}`: change location, dates and/or units; the same validation runs and the temperatures are fetched again. The change is all-or-nothing: if anything fails, the old record stays unchanged |
| **Delete** | `DELETE /records/{id}`; its daily temperatures are deleted too (`ON DELETE CASCADE`) |

**See the database itself:** the app's **Database** page is a live, read-only view of the SQLite file:
every table's columns, keys and `CREATE TABLE` SQL, and every row as stored. Rows added or changed since
the last visit are highlighted, and deletions are listed, so each CRUD action can be checked in the data.
(Read-only: only `SELECT` queries; table and column names are checked against the real schema.)

You can also open `backend/weather.db` with DB Browser for SQLite or the VS Code "SQLite Viewer" extension.

**Database schema**

```
weather_records                         daily_temperatures
--------------------------------        ------------------------------------
id             INTEGER PK               record_id  INTEGER  → weather_records.id
location_input TEXT    (what was typed)                     (ON DELETE CASCADE)
location_name  TEXT                     date       TEXT      PK (record_id, date)
country        TEXT                     temp_min   REAL
display_name   TEXT                     temp_max   REAL
latitude       REAL    (-90..90)        temp_mean  REAL
longitude      REAL    (-180..180)
start_date     TEXT
end_date       TEXT    (>= start_date)
units          TEXT    (metric|imperial)
created_at     TEXT
updated_at     TEXT
```

#### 2.2 API integration

- **Google Maps:** each record has an embedded map plus *Open in Google Maps* and *Directions* links (`GET /records/{id}/map`).
- **Food for the weather (creative):** `GET /food?location=…` returns local dishes from TheMealDB, ranked for the next 5 days' forecast: warming dishes (stews, curries, soups) when it will be cold, light ones (salads, grills) when hot. Each has a photo, ingredients, step-by-step method and a cooking video. If TheMealDB has no recipes for that country, it uses the nearest cuisine (e.g. Pakistan → India) or weather-matched dishes from anywhere, and says so.
- **Air quality:** `GET /weather/air-quality`: US AQI, PM2.5, PM10, ozone, NO₂, with plain-language advice.
- **YouTube:** `GET /records/{id}/videos` returns travel videos of the place when `YOUTUBE_API_KEY` is set (otherwise a YouTube search link). Errors never expose the API key.

#### 2.3 Data export

All five formats, for all records, selected records, or one record:

```
GET /export/records?format=json|csv|xml|md|pdf          (add &ids=1&ids=3 for selected records)
GET /export/records/{id}?format=json|csv|xml|md|pdf
```

- **CSV:** one row per day; protected against spreadsheet formula injection; UTF-8 with BOM for Excel
- **XML / Markdown / PDF:** user text is escaped; PDF has a summary per record and paged tables
- The app has export buttons on the records list and on each record

---

## API overview

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/weather/current?location=&units=` | Current weather |
| GET | `/weather/forecast?location=&days=&units=&hourly_date=` | Daily + hourly forecast (up to 16 days) |
| GET | `/weather/air-quality?location=` | Air quality |
| GET | `/locations/search?q=` | Place suggestions |
| GET | `/location/detect` | Approximate location from IP |
| GET | `/food?location=&units=&days=&limit=` | Dishes for the forecast |
| POST | `/records` | Create a record |
| POST | `/records/from-search` | Save a search (create or refresh) |
| GET | `/records`, `/records/{id}` | Read records |
| PATCH | `/records/{id}` | Update a record |
| DELETE | `/records/{id}` | Delete a record |
| GET | `/records/{id}/map`, `/records/{id}/videos` | Map links, videos |
| GET | `/export/records`, `/export/records/{id}` | Export |
| GET | `/db/tables`, `/db/tables/{name}` | Read-only database viewer |

Full details with "Try it out": http://127.0.0.1:8000/docs

---

## Configuration (all optional)

| Variable | Where | What it does |
|---|---|---|
| `VITE_API_URL` | `frontend/.env` | Backend URL (default `http://127.0.0.1:8000`) |
| `WEATHER_DB` | backend | Path of the SQLite file (default `backend/weather.db`) |
| `YOUTUBE_API_KEY` | backend | Enables real YouTube video results |
| `GOOGLE_MAPS_EMBED_KEY` | backend | Adds a Google Maps embed (restrict the key by website) |
| `DB_VIEWER` | backend | Set to `0` to turn off the Database page |
| `RUN_LIVE` | tests | Set to `1` to run the live API tests |

---

## Project structure

```
weather_app/
├── backend/
│   ├── server.py         FastAPI app: weather, forecast, air quality, food, location endpoints
│   ├── weather_core.py   Geocoding, spelling correction, weather/forecast/air-quality calls, caching
│   ├── records.py        CRUD endpoints with validation
│   ├── database.py       SQLite schema and queries (transactions, cascade delete)
│   ├── export.py         Export endpoints
│   ├── export_core.py    JSON / CSV / XML / Markdown / PDF writers
│   ├── extras.py         Map and video endpoints for a record
│   ├── extras_core.py    Map links, YouTube search, weather-matched food (TheMealDB)
│   ├── db_viewer.py      Read-only database viewer endpoints
│   └── main.py           The original command-line version of the app
├── frontend/
│   └── src/
│       ├── api.js        Every backend call + error handling
│       ├── config.js     App name, author name, PM Accelerator description
│       ├── pages/        Today, Saved records, Record detail, Database, About
│       └── components/   Search, forecast, hourly strip, recipe view, charts, icons, ...
├── testcase/             pytest tests (offline, with faked APIs) + live tests
└── requirements.txt
```

---

## Design notes and limits

- **Caching:** places (1 h), current weather (5 min), forecasts and air quality (15 min) and recipes (24 h) are cached to respect free API limits (Nominatim allows about 1 request per second).
- **Archive vs forecast:** dates more than 90 days ago come from Open-Meteo's archive API, recent and future dates from the forecast API; a range across both is joined automatically. Incomplete data is never saved.
- **TheMealDB** has recipes for a limited set of cuisines, hence the nearest-cuisine fallback.
- **No user accounts:** all records are shared, as the brief allows (no row-level security).
- **PDF export** uses a Latin font; place names in non-Latin scripts show correctly in every other format.
