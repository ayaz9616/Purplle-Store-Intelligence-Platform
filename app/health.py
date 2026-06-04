"""
System health monitoring endpoint.

Provides service-level and store-level health status, including
database connectivity checks and event-feed freshness monitoring
based on the latest observed store activity.
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db_session
from app.models import HealthResponse, StoreHealth


router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health(db: AsyncSession = Depends(get_db_session)) -> HealthResponse:
    now = datetime.now(timezone.utc)

    db_ok = False
    try:
        await db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    store_health: list[StoreHealth] = []
    if db_ok:
        stores_res = await db.execute(text("SELECT DISTINCT store_id FROM events"))
        store_ids = [r[0] for r in stores_res.fetchall() if r[0]]

        for store_id in store_ids:
            last_event_res = await db.execute(
                text("SELECT MAX(timestamp) FROM events WHERE store_id = :store_id"),
                {"store_id": store_id},
            )
            last_event_ts = last_event_res.scalar_one_or_none()

            if last_event_ts is None:
                store_health.append(
                    StoreHealth(
                        store_id=store_id,
                        status="NO_DATA",
                        last_event_ts=None,
                        lag_minutes=None,
                    )
                )
                continue

            lag_minutes = round((now - last_event_ts).total_seconds() / 60.0, 1)
            status = "STALE_FEED" if lag_minutes > 10 else "OK"
            store_health.append(
                StoreHealth(
                    store_id=store_id,
                    status=status,
                    last_event_ts=last_event_ts,
                    lag_minutes=lag_minutes,
                )
            )

    return HealthResponse(
        service_status="OK" if db_ok else "DEGRADED",
        stores=store_health,
        db_connected=db_ok,
        checked_at=now,
    )
