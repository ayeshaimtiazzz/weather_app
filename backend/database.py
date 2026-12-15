"""SQLite storage for saved weather records. No web or API logic here."""

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = os.getenv("WEATHER_DB", str(Path(__file__).with_name("weather.db")))

SCHEMA = """
CREATE TABLE IF NOT EXISTS weather_records (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    location_input TEXT NOT NULL,
    location_name  TEXT NOT NULL,
    country        TEXT NOT NULL,
    display_name   TEXT NOT NULL,
    latitude       REAL NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    longitude      REAL NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    start_date     TEXT NOT NULL,
    end_date       TEXT NOT NULL CHECK (end_date >= start_date),
    units          TEXT NOT NULL CHECK (units IN ('metric', 'imperial')),
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS daily_temperatures (
    record_id INTEGER NOT NULL
              REFERENCES weather_records(id) ON DELETE CASCADE,
    date      TEXT NOT NULL,
    temp_min  REAL,
    temp_max  REAL,
    temp_mean REAL,
    PRIMARY KEY (record_id, date)
);
"""

FIELDS = (
    "location_input", "location_name", "country", "display_name",
    "latitude", "longitude", "start_date", "end_date", "units",
)


@contextmanager
def connect():
    """Open a connection, commit on success, roll back on error, then close."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        conn.executescript(SCHEMA)
        with conn:
            yield conn
    finally:
        conn.close()


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _insert_temperatures(conn, record_id, temperatures):
    conn.executemany(
        "INSERT INTO daily_temperatures VALUES (?, ?, ?, ?, ?)",
        [(record_id, t["date"], t["temp_min"], t["temp_max"], t["temp_mean"])
         for t in temperatures],
    )


def _read(conn, record_id):
    row = conn.execute(
        "SELECT * FROM weather_records WHERE id = ?", (record_id,)
    ).fetchone()
    if row is None:
        return None
    temps = conn.execute(
        "SELECT date, temp_min, temp_max, temp_mean FROM daily_temperatures "
        "WHERE record_id = ? ORDER BY date", (record_id,)
    ).fetchall()
    return {**dict(row), "temperatures": [dict(t) for t in temps]}


def create_record(data, temperatures):
    now = _now()
    columns = FIELDS + ("created_at", "updated_at")
    values = [data[f] for f in FIELDS] + [now, now]
    with connect() as conn:
        cursor = conn.execute(
            f"INSERT INTO weather_records ({', '.join(columns)}) "
            f"VALUES ({', '.join('?' * len(columns))})",
            values,
        )
        _insert_temperatures(conn, cursor.lastrowid, temperatures)
        return _read(conn, cursor.lastrowid)


def get_record(record_id):
    with connect() as conn:
        return _read(conn, record_id)


def list_records(limit, offset):
    """Summaries only (no temperatures), newest first."""
    with connect() as conn:
        total = conn.execute("SELECT COUNT(*) FROM weather_records").fetchone()[0]
        rows = conn.execute(
            "SELECT * FROM weather_records ORDER BY id DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
    return total, [dict(r) for r in rows]


def get_records(record_ids=None):
    """
    Full records with temperatures, oldest first, for export.
    record_ids=None means every record. Two queries in total, not one per record.
    """
    if record_ids is not None and not record_ids:
        return []

    if record_ids is None:
        record_where, temp_where, params = "", "", []
    else:
        marks = ", ".join("?" * len(record_ids))
        record_where = f"WHERE id IN ({marks})"
        temp_where = f"WHERE record_id IN ({marks})"
        params = list(record_ids)

    with connect() as conn:
        rows = conn.execute(
            f"SELECT * FROM weather_records {record_where} ORDER BY id", params
        ).fetchall()
        temps = conn.execute(
            "SELECT record_id, date, temp_min, temp_max, temp_mean "
            f"FROM daily_temperatures {temp_where} ORDER BY record_id, date",
            params,
        ).fetchall()

    by_record = {}
    for t in temps:
        by_record.setdefault(t["record_id"], []).append({
            "date": t["date"], "temp_min": t["temp_min"],
            "temp_max": t["temp_max"], "temp_mean": t["temp_mean"],
        })
    return [{**dict(r), "temperatures": by_record.get(r["id"], [])} for r in rows]


def find_record(latitude, longitude, start_date, end_date):
    """
    Id of the newest record for the same place (within about 100 m) and the
    same dates, or None. Used so repeated searches do not pile up copies.
    """
    with connect() as conn:
        row = conn.execute(
            "SELECT id FROM weather_records "
            "WHERE ABS(latitude - ?) < 0.001 AND ABS(longitude - ?) < 0.001 "
            "AND start_date = ? AND end_date = ? ORDER BY id DESC LIMIT 1",
            (latitude, longitude, start_date, end_date),
        ).fetchone()
    return row["id"] if row else None


def update_record(record_id, data, temperatures):
    """Replace a record and its temperatures in one transaction."""
    assignments = ", ".join(f"{f} = ?" for f in FIELDS + ("updated_at",))
    with connect() as conn:
        cursor = conn.execute(
            f"UPDATE weather_records SET {assignments} WHERE id = ?",
            [data[f] for f in FIELDS] + [_now(), record_id],
        )
        if cursor.rowcount == 0:
            return None
        conn.execute(
            "DELETE FROM daily_temperatures WHERE record_id = ?", (record_id,)
        )
        _insert_temperatures(conn, record_id, temperatures)
        return _read(conn, record_id)


def delete_record(record_id):
    with connect() as conn:
        cursor = conn.execute(
            "DELETE FROM weather_records WHERE id = ?", (record_id,)
        )
        return cursor.rowcount > 0