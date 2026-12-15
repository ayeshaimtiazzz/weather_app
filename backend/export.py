"""Export saved records as JSON, CSV, XML, Markdown or PDF downloads (/export)."""

from datetime import date
from typing import List, Literal, Optional

from fastapi import APIRouter, HTTPException, Query, Response

import database
from export_core import export_records
from records import RecordId, require_record

# A separate /export prefix: "/records/export" would clash with
# "/records/{record_id}" and be rejected as a bad id
router = APIRouter(prefix="/export", tags=["export"])

Format = Literal["json", "csv", "xml", "md", "pdf"]
MAX_IDS = 100


def download(records, fmt, filename):
    content, media_type, extension = export_records(records, fmt)
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition":
                 f'attachment; filename="{filename}.{extension}"'},
    )


@router.get("/records")
def export_all(
    fmt: Format = Query("json", alias="format"),
    ids: Optional[List[int]] = Query(
        None, description="Only these records, e.g. ?ids=1&ids=3 (all if empty)"
    ),
):
    """Download every saved record, or only the ones in `ids`."""
    if ids:
        ids = list(dict.fromkeys(ids))       # drop repeats, keep order
        if len(ids) > MAX_IDS:
            raise HTTPException(400, f"Export at most {MAX_IDS} ids at a time.")
        if any(i < 1 for i in ids):
            raise HTTPException(400, "ids must be positive.")

    records = database.get_records(ids or None)

    if ids:
        missing = sorted(set(ids) - {r["id"] for r in records})
        if missing:
            raise HTTPException(
                404, f"Records not found: {', '.join(map(str, missing))}."
            )

    return download(records, fmt, f"weather_records_{date.today():%Y%m%d}")


@router.get("/records/{record_id}")
def export_one(record_id: int = RecordId,
               fmt: Format = Query("json", alias="format")):
    """Download one saved record."""
    return download([require_record(record_id)], fmt, f"weather_record_{record_id}")