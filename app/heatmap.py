from __future__ import annotations

import json
from datetime import date as date_type, datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db_session
from app.models import HeatmapResponse, HeatmapZone


router = APIRouter(prefix="/stores", tags=["heatmap"])


def _load_zones_from_layout(store_id: str) -> list[str]:
    # Minimal single-layout support (Phase 3 baseline).
    layout_path = Path("/app/data/store_layout.json")
    if not layout_path.exists():
        layout_path = Path("data/store_layout.json")

    if not layout_path.exists():
        return []

    layout = json.loads(layout_path.read_text(encoding="utf-8"))
    if layout.get("store_id") not in (None, store_id):
        # If layout is for a different store, still return whatever it contains.
        pass

    zone_ids = []
    for z in layout.get("zones", []):
        zid = z.get("zone_id")
        if zid:
            zone_ids.append(str(zid))

    # Keep stable order and unique.
    seen: set[str] = set()
    out: list[str] = []
    for zid in zone_ids:
        if zid not in seen:
            out.append(zid)
            seen.add(zid)
    return out


@router.get("/{store_id}/heatmap", response_model=HeatmapResponse)
async def heatmap(
    store_id: str,
    date: str | None = Query(default=None, description="YYYY-MM-DD, default today (UTC)"),
    db: AsyncSession = Depends(get_db_session),
) -> HeatmapResponse:
    try:
        target_date = date_type.fromisoformat(date) if date else datetime.now(timezone.utc).date()
        zone_ids = _load_zones_from_layout(store_id)

        # Total sessions for confidence
        sessions_res = await db.execute(
            text(
                """
                SELECT COUNT(DISTINCT session_id)
                FROM visitor_sessions
                WHERE store_id = :store_id
                  AND is_staff = FALSE
                  AND DATE(entry_ts) = :target_date
                """
            ),
            {"store_id": store_id, "target_date": target_date},
        )
        total_sessions = int(sessions_res.scalar_one() or 0)

        zone_rows: list[HeatmapZone] = []

        # Precompute max values for normalization
        zone_stats: dict[str, dict[str, float]] = {}
        max_visits = 0
        max_avg_dwell = 0.0

        for zone_id in zone_ids:
            visits_res = await db.execute(
                text(
                    """
                    SELECT COUNT(DISTINCT visitor_id)
                    FROM events
                    WHERE store_id = :store_id
                      AND is_staff = FALSE
                      AND event_type = 'ZONE_ENTER'
                      AND zone_id = :zone_id
                      AND DATE(timestamp) = :target_date
                    """
                ),
                {"store_id": store_id, "zone_id": zone_id, "target_date": target_date},
            )
            visit_frequency = int(visits_res.scalar_one() or 0)

            dwell_res = await db.execute(
                text(
                    """
                    SELECT AVG(dwell_ms)
                    FROM events
                    WHERE store_id = :store_id
                      AND is_staff = FALSE
                      AND event_type = 'ZONE_DWELL'
                      AND zone_id = :zone_id
                      AND DATE(timestamp) = :target_date
                    """
                ),
                {"store_id": store_id, "zone_id": zone_id, "target_date": target_date},
            )
            avg_dwell_ms = float(dwell_res.scalar_one() or 0.0)

            conversion_visits = 0  # POS correlation comes later

            zone_stats[zone_id] = {
                "visit_frequency": float(visit_frequency),
                "avg_dwell_ms": float(avg_dwell_ms),
                "conversion_visits": float(conversion_visits),
            }

            max_visits = max(max_visits, visit_frequency)
            max_avg_dwell = max(max_avg_dwell, avg_dwell_ms)

        confidence_level: str = "HIGH"
        confidence_reason: str | None = None
        if total_sessions < 4:
            confidence_level = "LOW"
            confidence_reason = "sparse_sessions"
        elif total_sessions < 10:
            confidence_level = "MEDIUM"
            confidence_reason = "limited_session_volume"

        for zone_id in zone_ids:
            visit_frequency = int(zone_stats[zone_id]["visit_frequency"])
            avg_dwell_ms = float(zone_stats[zone_id]["avg_dwell_ms"])
            conversion_visits = int(zone_stats[zone_id]["conversion_visits"])

            if confidence_level == "HIGH" and visit_frequency < 3:
                confidence_level = "MEDIUM"
                confidence_reason = "thin_zone_coverage"
            elif confidence_level == "MEDIUM" and visit_frequency == 0:
                confidence_level = "LOW"
                confidence_reason = "sparse_zone_visits"

            traffic_score = 100.0 * (visit_frequency / max(1, max_visits))
            dwell_score = 100.0 * (avg_dwell_ms / max(1.0, max_avg_dwell))
            conversion_score = 100.0 * (conversion_visits / max(1, visit_frequency))
            overall_score = 0.4 * traffic_score + 0.3 * dwell_score + 0.3 * conversion_score
            estimated_engagement_visits = int(round(visit_frequency * (1.0 + min(avg_dwell_ms / 90000.0, 1.0))))

            zone_rows.append(
                HeatmapZone(
                    zone_id=zone_id,
                    visit_frequency=visit_frequency,
                    avg_dwell_ms=avg_dwell_ms,
                    conversion_visits=conversion_visits,
                    estimated_engagement_visits=estimated_engagement_visits,
                    label_source="layout",
                    traffic_score=round(traffic_score, 2),
                    dwell_score=round(dwell_score, 2),
                    conversion_score=round(conversion_score, 2),
                    overall_score=round(overall_score, 2),
                )
            )

        return HeatmapResponse(
            store_id=store_id,
            zones=zone_rows,
            confidence_level=confidence_level,  # type: ignore[arg-type]
            confidence_reason=confidence_reason,
            window=target_date.isoformat(),
        )
    except Exception as e:
        raise HTTPException(status_code=503, detail={"error": "HEATMAP_FAILED", "message": str(e)})
