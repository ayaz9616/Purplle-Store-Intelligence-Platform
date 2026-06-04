"""
Store analytics and KPI endpoints.

Computes operational retail metrics from visitor sessions and
behavioral events, including conversion, dwell time, queue
performance, zone engagement, and analytics confidence indicators.
"""

from __future__ import annotations

from datetime import date as date_type, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db_session
from app.models import StoreMetrics, ZoneMetric
from app.heatmap import _load_zones_from_layout


router = APIRouter(prefix="/stores", tags=["metrics"])


@router.get("/{store_id}/metrics", response_model=StoreMetrics)
async def store_metrics(
    store_id: str,
    date: str | None = Query(default=None, description="YYYY-MM-DD, default today (UTC)"),
    db: AsyncSession = Depends(get_db_session),
) -> StoreMetrics:
    try:
        target_date = date_type.fromisoformat(date) if date else datetime.now(timezone.utc).date()

        # Unique visitors (sessions table is preferred; fall back to events)
        unique_visitors_res = await db.execute(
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
        unique_visitors = int(unique_visitors_res.scalar_one() or 0)

        converted_res = await db.execute(
            text(
                """
                SELECT COUNT(*)
                FROM visitor_sessions
                WHERE store_id = :store_id
                  AND is_staff = FALSE
                  AND is_converted = TRUE
                  AND DATE(entry_ts) = :target_date
                """
            ),
            {"store_id": store_id, "target_date": target_date},
        )
        converted = int(converted_res.scalar_one() or 0)
        conversion_rate = round((converted / unique_visitors), 4) if unique_visitors > 0 else 0.0

        zone_dwells = await db.execute(
            text(
                """
                SELECT zone_id, AVG(dwell_ms) AS avg_dwell_ms, COUNT(DISTINCT visitor_id) AS uv
                FROM events
                WHERE store_id = :store_id
                  AND is_staff = FALSE
                  AND event_type = 'ZONE_DWELL'
                  AND DATE(timestamp) = :target_date
                  AND zone_id IS NOT NULL
                GROUP BY zone_id
                """
            ),
            {"store_id": store_id, "target_date": target_date},
        )
        zone_metrics = [
            ZoneMetric(
                zone_id=row[0],
                avg_dwell_ms=float(row[1] or 0.0),
                unique_visitors=int(row[2] or 0),
            )
            for row in zone_dwells.fetchall()
        ]

        observed_zone_visits = sum(zone.unique_visitors for zone in zone_metrics)
        expected_zones = _load_zones_from_layout(store_id)
        active_zone_count = sum(1 for zone in zone_metrics if zone.unique_visitors > 0)

        for zone in zone_metrics:
            dwell_multiplier = 1.0 + min(zone.avg_dwell_ms / 120000.0, 0.75)
            zone.engagement_score = round(min(100.0, zone.unique_visitors * dwell_multiplier * 8.5), 1)
            if zone.avg_dwell_ms < 15000:
                zone.engagement_note = "Observed pass-through traffic"
            elif zone.avg_dwell_ms < 45000:
                zone.engagement_note = "Observed browsing behaviour"
            else:
                zone.engagement_note = "Observed deep engagement"

        estimated_zone_engagement = int(
            round(
                sum(
                    zone.unique_visitors * (1.0 + min(zone.avg_dwell_ms / 90000.0, 1.0))
                    for zone in zone_metrics
                )
            )
        )

        queue_depth_res = await db.execute(
            text(
                """
                SELECT COUNT(DISTINCT visitor_id)
                FROM events
                WHERE store_id = :store_id
                  AND event_type IN ('BILLING_QUEUE_JOIN', 'ZONE_ENTER')
                  AND (zone_id = 'CASH_COUNTER' OR (metadata->>'queue_depth') IS NOT NULL)
                  AND timestamp >= (NOW() - INTERVAL '5 minutes')
                """
            ),
            {"store_id": store_id},
        )
        queue_depth = int(queue_depth_res.scalar_one() or 0)

        abandoned_res = await db.execute(
            text(
                """
                SELECT COUNT(*)
                FROM events
                WHERE store_id = :store_id
                  AND event_type = 'BILLING_QUEUE_ABANDON'
                  AND DATE(timestamp) = :target_date
                """
            ),
            {"store_id": store_id, "target_date": target_date},
        )
        abandoned = int(abandoned_res.scalar_one() or 0)

        joins_res = await db.execute(
            text(
                """
                SELECT COUNT(*)
                FROM events
                WHERE store_id = :store_id
                  AND event_type = 'BILLING_QUEUE_JOIN'
                  AND DATE(timestamp) = :target_date
                """
            ),
            {"store_id": store_id, "target_date": target_date},
        )
        joins = int(joins_res.scalar_one() or 0)
        abandonment_rate = round((abandoned / joins), 4) if joins > 0 else 0.0

        avg_dwell_res = await db.execute(
            text(
                """
                SELECT AVG(total_dwell_ms)
                FROM visitor_sessions
                WHERE store_id = :store_id
                  AND is_staff = FALSE
                  AND DATE(entry_ts) = :target_date
                """
            ),
            {"store_id": store_id, "target_date": target_date},
        )
        avg_dwell_ms = float(avg_dwell_res.scalar_one() or 0.0)

        low_confidence_res = await db.execute(
            text(
                """
                SELECT COUNT(*)
                FROM events
                WHERE store_id = :store_id
                  AND DATE(timestamp) = :target_date
                  AND confidence < 0.65
                """
            ),
            {"store_id": store_id, "target_date": target_date},
        )
        low_confidence_events = int(low_confidence_res.scalar_one() or 0)

        total_events_res = await db.execute(
            text(
                """
                SELECT COUNT(*)
                FROM events
                WHERE store_id = :store_id
                  AND DATE(timestamp) = :target_date
                """
            ),
            {"store_id": store_id, "target_date": target_date},
        )
        total_events = int(total_events_res.scalar_one() or 0)

        analytics_confidence = "LOW"
        if unique_visitors >= 8 and active_zone_count >= min(3, max(1, len(expected_zones))):
            analytics_confidence = "HIGH"
        elif unique_visitors >= 4 and active_zone_count >= 2:
            analytics_confidence = "MEDIUM"

        if total_events and low_confidence_events / total_events > 0.3:
            analytics_confidence = "MEDIUM" if analytics_confidence == "HIGH" else "LOW"

        coverage_note = None
        if not expected_zones:
            coverage_note = "No layout metadata available, so analytics rely on observed events only."
        elif active_zone_count == 0:
            coverage_note = "No named zones captured yet; run demo mode or pipeline to populate floor activity."
        elif active_zone_count < len(expected_zones):
            coverage_note = (
                f"Observed {active_zone_count} of {len(expected_zones)} named zones today. "
                "Estimated engagement compensates for partial camera coverage."
            )

        return StoreMetrics(
            store_id=store_id,
            date=target_date.isoformat(),
            unique_visitors=unique_visitors,
            conversion_rate=conversion_rate,
            avg_dwell_ms=avg_dwell_ms,
            queue_depth=queue_depth,
            abandonment_rate=abandonment_rate,
            zone_metrics=zone_metrics,
            observed_zone_visits=observed_zone_visits,
            estimated_zone_engagement=estimated_zone_engagement,
            analytics_confidence=analytics_confidence,
            coverage_note=coverage_note,
            data_window="today",
            generated_at=datetime.now(timezone.utc),
        )
    except Exception as e:
        raise HTTPException(status_code=503, detail={"error": "DB_QUERY_FAILED", "message": str(e)})
