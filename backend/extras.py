"""Extra endpoints for a saved record: map, travel videos, food for the weather."""

from fastapi import APIRouter, HTTPException, Query

from extras_core import ExtrasError, build_map, location_videos, recommend_food
from records import RecordId, require_record

router = APIRouter(prefix="/records", tags=["extras"])


@router.get("/{record_id}/map")
def record_map(record_id: int = RecordId):
    """Google Maps and OpenStreetMap links for the saved place."""
    return {"record_id": record_id, **build_map(require_record(record_id))}


@router.get("/{record_id}/videos")
def record_videos(record_id: int = RecordId,
                  limit: int = Query(5, ge=1, le=10)):
    """Travel videos of the saved place (a search link if no API key is set)."""
    record = require_record(record_id)
    try:
        return {"record_id": record_id, **location_videos(record, limit)}
    except ExtrasError as error:
        raise HTTPException(502, str(error))


@router.get("/{record_id}/food")
def record_food(record_id: int = RecordId,
                limit: int = Query(5, ge=1, le=10)):
    """
    Local dishes with recipes and cooking videos, ranked for the record's
    temperatures: warming dishes when it is cold, light ones when it is hot.
    """
    record = require_record(record_id)
    try:
        return {"record_id": record_id, **recommend_food(record, limit)}
    except ExtrasError as error:
        raise HTTPException(502, str(error))