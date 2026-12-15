"""
Read-only view of the SQLite database (/db), so anyone checking the app can
see the tables and rows behind it without installing a database tool.

Safety: only SELECT and PRAGMA statements run here. Table and column names
from the request are checked against the real schema before use and then
quoted; values are always passed as query parameters. Set DB_VIEWER=0 to
turn the viewer off.
"""

import os
import sqlite3
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

import database

router = APIRouter(prefix="/db", tags=["database viewer"])

MAX_ROWS = 200


def _require_enabled():
    if os.getenv("DB_VIEWER", "1").strip().lower() in ("0", "false", "no", "off"):
        raise HTTPException(404, "The database viewer is turned off (DB_VIEWER=0).")


def _quote(name):
    """SQL identifier quoting, used only for names already checked."""
    return '"' + name.replace('"', '""') + '"'


def _table_names(conn):
    rows = conn.execute(
        "SELECT name FROM sqlite_master "
        "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    ).fetchall()
    return [row["name"] for row in rows]


def _describe(conn, name):
    columns = [
        {
            "name": c["name"],
            "type": c["type"],
            "not_null": bool(c["notnull"]),
            "primary_key": c["pk"],          # 0, or its position in the key
            "default": c["dflt_value"],
        }
        for c in conn.execute(f"PRAGMA table_info({_quote(name)})")
    ]
    foreign_keys = [
        {
            "column": f["from"],
            "references_table": f["table"],
            "references_column": f["to"],
            "on_delete": f["on_delete"],
        }
        for f in conn.execute(f"PRAGMA foreign_key_list({_quote(name)})")
    ]
    sql = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)
    ).fetchone()["sql"]
    count = conn.execute(f"SELECT COUNT(*) FROM {_quote(name)}").fetchone()[0]
    return {
        "name": name,
        "row_count": count,
        "columns": columns,
        "foreign_keys": foreign_keys,
        "sql": sql,
    }


@router.get("/tables")
def list_tables():
    """Every table with its columns, keys, CREATE statement and row count."""
    _require_enabled()
    path = os.path.abspath(database.DB_PATH)
    with database.connect() as conn:
        tables = [_describe(conn, name) for name in _table_names(conn)]
    return {
        "engine": "SQLite",
        "version": sqlite3.sqlite_version,
        "file": path,
        "size_bytes": os.path.getsize(path) if os.path.exists(path) else 0,
        "tables": tables,
    }


@router.get("/tables/{name}")
def table_rows(
    name: str,
    limit: int = Query(25, ge=1, le=MAX_ROWS),
    offset: int = Query(0, ge=0),
    column: Optional[str] = Query(None, description="Show only rows where this column ..."),
    value: Optional[str] = Query(None, description="... equals this value"),
):
    """Rows of one table exactly as stored, newest first, with paging."""
    _require_enabled()
    with database.connect() as conn:
        if name not in _table_names(conn):
            raise HTTPException(404, f"There is no table named '{name}'.")
        info = _describe(conn, name)
        names = [c["name"] for c in info["columns"]]

        where, params = "", []
        if column is not None or value is not None:
            if column not in names:
                raise HTTPException(400, f"'{column}' is not a column of {name}.")
            if value is None:
                raise HTTPException(400, "Give a value to filter by.")
            where, params = f"WHERE {_quote(column)} = ?", [value]

        # Newest first: first key column descending, the rest ascending
        # (so a record's days stay in date order)
        keys = sorted((c for c in info["columns"] if c["primary_key"]),
                      key=lambda c: c["primary_key"])
        order = ", ".join(
            f"{_quote(c['name'])} {'DESC' if i == 0 else 'ASC'}"
            for i, c in enumerate(keys)
        ) or "rowid DESC"

        total = conn.execute(
            f"SELECT COUNT(*) FROM {_quote(name)} {where}", params
        ).fetchone()[0]
        rows = conn.execute(
            f"SELECT * FROM {_quote(name)} {where} ORDER BY {order} LIMIT ? OFFSET ?",
            params + [limit, offset],
        ).fetchall()

    return {
        "table": name,
        "columns": names,
        "primary_key": [c["name"] for c in keys],
        "total": total,
        "limit": limit,
        "offset": offset,
        "filter": {"column": column, "value": value} if where else None,
        "rows": [list(row) for row in rows],
    }