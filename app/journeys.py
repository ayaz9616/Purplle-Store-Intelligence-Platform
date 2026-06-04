"""
Visitor journey replay endpoint.

Provides a chronological view of a visitor's in-store journey,
including event history, zone transitions, and movement path
reconstruction for analytics, debugging, and reviewer inspection.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db_session
from app.models import EventType, JourneyEvent, JourneyResponse


router = APIRouter(prefix="/visitors", tags=["journeys"])


@router.get("/{visitor_id}/journey", response_model=JourneyResponse)
async def visitor_journey(
    visitor_id: str,
    db: AsyncSession = Depends(get_db_session),
) -> JourneyResponse:
    try:
        res = await db.execute(
            text(
                """
                SELECT store_id, camera_id, event_type, timestamp, zone_id,
                       dwell_ms, is_staff, confidence, metadata
                FROM events
                WHERE visitor_id = :visitor_id
                ORDER BY timestamp ASC, id ASC
                """
            ),
            {"visitor_id": visitor_id},
        )
        rows = res.fetchall()
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail={"error": "JOURNEY_FAILED", "message": str(exc)},
        ) from exc

    if not rows:
        raise HTTPException(
            status_code=404,
            detail={"error": "VISITOR_NOT_FOUND", "visitor_id": visitor_id},
        )

    timeline: list[JourneyEvent] = []
    zones_path: list[str] = []
    last_zone: str | None = None

    for row in rows:
        zone_id = row[4]
        timeline.append(
            JourneyEvent(
                event_type=EventType(row[2]),
                timestamp=row[3],
                zone_id=zone_id,
                dwell_ms=int(row[5] or 0),
                is_staff=bool(row[6]),
                confidence=float(row[7] or 0.0),
                camera_id=row[1],
                metadata=dict(row[8] or {}),
            )
        )
        if zone_id and zone_id != last_zone:
            zones_path.append(str(zone_id))
            last_zone = str(zone_id)

    return JourneyResponse(
        visitor_id=visitor_id,
        store_id=rows[0][0],
        first_seen_at=rows[0][3],
        last_seen_at=rows[-1][3],
        is_staff=any(bool(row[6]) for row in rows),
        zones_path=zones_path,
        timeline=timeline,
    )
