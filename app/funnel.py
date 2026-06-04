from __future__ import annotations

from datetime import date as date_type, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db_session
from app.models import FunnelResponse, FunnelStage


router = APIRouter(prefix="/stores", tags=["funnel"])


FUNNEL_STAGES = [
    ("STORE_ENTRY", "All sessions that entered the store"),
    ("ZONE_VISIT", "Sessions that visited at least one named zone"),
    ("BILLING_APPROACH", "Sessions that reached billing zone"),
    ("PURCHASE", "Sessions correlated with a POS transaction"),
]


@router.get("/{store_id}/funnel", response_model=FunnelResponse)
async def funnel(
    store_id: str,
    date: str | None = Query(default=None, description="YYYY-MM-DD, default today (UTC)"),
    db: AsyncSession = Depends(get_db_session),
) -> FunnelResponse:
    try:
        target_date = date_type.fromisoformat(date) if date else datetime.now(timezone.utc).date()

        # Stage 1: total sessions (exclude staff and re-entry sessions)
        entry_res = await db.execute(
            text(
                """
                SELECT COUNT(DISTINCT session_id)
                FROM visitor_sessions
                WHERE store_id = :store_id
                  AND is_staff = FALSE
                  AND is_reentry = FALSE
                  AND DATE(entry_ts) = :target_date
                """
            ),
            {"store_id": store_id, "target_date": target_date},
        )
        s1 = int(entry_res.scalar_one() or 0)

        # Stage 2: zone visit
        zone_res = await db.execute(
            text(
                """
                SELECT COUNT(DISTINCT session_id)
                FROM visitor_sessions
                WHERE store_id = :store_id
                  AND is_staff = FALSE
                  AND is_reentry = FALSE
                  AND DATE(entry_ts) = :target_date
                  AND jsonb_array_length(zones_visited) > 0
                """
            ),
            {"store_id": store_id, "target_date": target_date},
        )
        s2 = int(zone_res.scalar_one() or 0)

        # Stage 3: billing approach
        billing_res = await db.execute(
            text(
                """
                SELECT COUNT(DISTINCT session_id)
                FROM visitor_sessions
                WHERE store_id = :store_id
                  AND is_staff = FALSE
                  AND is_reentry = FALSE
                  AND DATE(entry_ts) = :target_date
                  AND reached_billing = TRUE
                """
            ),
            {"store_id": store_id, "target_date": target_date},
        )
        s3 = int(billing_res.scalar_one() or 0)

        # Stage 4: purchase (POS correlation comes later; keep accurate when available)
        purchase_res = await db.execute(
            text(
                """
                SELECT COUNT(DISTINCT session_id)
                FROM visitor_sessions
                WHERE store_id = :store_id
                  AND is_staff = FALSE
                  AND is_reentry = FALSE
                  AND DATE(entry_ts) = :target_date
                  AND is_converted = TRUE
                """
            ),
            {"store_id": store_id, "target_date": target_date},
        )
        s4 = int(purchase_res.scalar_one() or 0)

        counts = [s1, s2, s3, s4]
        stages: list[FunnelStage] = []
        for i, (name, _) in enumerate(FUNNEL_STAGES):
            prev_count = counts[i - 1] if i > 0 else counts[0]
            drop_off = 0.0
            if i > 0 and prev_count > 0:
                drop_off = round((prev_count - counts[i]) / prev_count * 100, 2)
            stages.append(FunnelStage(stage=name, count=counts[i], drop_off_pct=drop_off))

        return FunnelResponse(store_id=store_id, stages=stages, session_count=s1, window=target_date.isoformat())
    except Exception as e:
        raise HTTPException(status_code=503, detail={"error": "FUNNEL_FAILED", "message": str(e)})
