from __future__ import annotations

import uuid

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db_session
from app.models import Anomaly, AnomalyResponse
from app.heatmap import _load_zones_from_layout


router = APIRouter(prefix="/stores", tags=["anomalies"])


ANOMALY_THRESHOLDS = {
    "queue_spike_multiplier": 2.0,
    "conversion_drop_pct": 0.70,
    "dead_zone_minutes": 30,
    "hotspot_dwell_ms": 90000,
    "low_confidence_ratio": 0.28,
}


async def _get_current_queue_depth(db: AsyncSession, store_id: str) -> int:
    res = await db.execute(
        text(
            """
            SELECT COUNT(DISTINCT visitor_id)
            FROM events
            WHERE store_id = :store_id
              AND event_type = 'BILLING_QUEUE_JOIN'
              AND timestamp >= (NOW() - INTERVAL '15 minutes')
            """
        ),
        {"store_id": store_id},
    )
    return int(res.scalar_one() or 0)


async def _get_7day_avg_queue(db: AsyncSession, store_id: str) -> float:
    res = await db.execute(
        text(
            """
            SELECT AVG(daily_count)::float
            FROM (
              SELECT DATE(timestamp) AS d, COUNT(DISTINCT visitor_id) AS daily_count
              FROM events
              WHERE store_id = :store_id
                AND event_type = 'BILLING_QUEUE_JOIN'
                AND timestamp >= (NOW() - INTERVAL '7 days')
              GROUP BY DATE(timestamp)
            ) t
            """
        ),
        {"store_id": store_id},
    )
    return float(res.scalar_one() or 0.0)


async def _get_today_conversion_rate(db: AsyncSession, store_id: str) -> float:
    res_total = await db.execute(
        text(
            """
            SELECT COUNT(*)
            FROM visitor_sessions
            WHERE store_id = :store_id
              AND is_staff = FALSE
              AND DATE(entry_ts) = DATE(NOW())
            """
        ),
        {"store_id": store_id},
    )
    total = int(res_total.scalar_one() or 0)

    res_conv = await db.execute(
        text(
            """
            SELECT COUNT(*)
            FROM visitor_sessions
            WHERE store_id = :store_id
              AND is_staff = FALSE
              AND is_converted = TRUE
              AND DATE(entry_ts) = DATE(NOW())
            """
        ),
        {"store_id": store_id},
    )
    conv = int(res_conv.scalar_one() or 0)

    return 0.0 if total == 0 else float(conv / total)


async def _get_7day_avg_conversion(db: AsyncSession, store_id: str) -> float:
    res = await db.execute(
        text(
            """
            SELECT AVG(rate)::float
            FROM (
              SELECT DATE(entry_ts) AS d,
                     CASE WHEN COUNT(*) = 0 THEN 0.0
                          ELSE (SUM(CASE WHEN is_converted THEN 1 ELSE 0 END)::float / COUNT(*))
                     END AS rate
              FROM visitor_sessions
              WHERE store_id = :store_id
                AND is_staff = FALSE
                AND entry_ts >= (NOW() - INTERVAL '7 days')
              GROUP BY DATE(entry_ts)
            ) t
            """
        ),
        {"store_id": store_id},
    )
    return float(res.scalar_one() or 0.0)


async def _get_last_zone_visit(db: AsyncSession, store_id: str, zone_id: str):
    res = await db.execute(
        text(
            """
            SELECT MAX(timestamp)
            FROM events
            WHERE store_id = :store_id
              AND is_staff = FALSE
              AND event_type = 'ZONE_ENTER'
              AND zone_id = :zone_id
            """
        ),
        {"store_id": store_id, "zone_id": zone_id},
    )
    return res.scalar_one_or_none()


async def _get_low_confidence_ratio(db: AsyncSession, store_id: str) -> float:
    res = await db.execute(
        text(
            """
            SELECT
              COALESCE(AVG(CASE WHEN confidence < 0.65 THEN 1.0 ELSE 0.0 END), 0.0)
            FROM events
            WHERE store_id = :store_id
              AND timestamp >= (NOW() - INTERVAL '2 hours')
            """
        ),
        {"store_id": store_id},
    )
    return float(res.scalar_one() or 0.0)


async def _get_hotspot_zone(db: AsyncSession, store_id: str):
    res = await db.execute(
        text(
            """
            SELECT zone_id, COUNT(DISTINCT visitor_id) AS visitors, AVG(dwell_ms) AS avg_dwell_ms
            FROM events
            WHERE store_id = :store_id
              AND is_staff = FALSE
              AND event_type = 'ZONE_DWELL'
              AND zone_id IS NOT NULL
              AND timestamp >= (NOW() - INTERVAL '2 hours')
            GROUP BY zone_id
            ORDER BY COUNT(DISTINCT visitor_id) DESC, AVG(dwell_ms) DESC
            LIMIT 1
            """
        ),
        {"store_id": store_id},
    )
    return res.fetchone()


@router.get("/{store_id}/anomalies", response_model=AnomalyResponse)
async def anomalies(store_id: str, db: AsyncSession = Depends(get_db_session)) -> AnomalyResponse:
    try:
        now = datetime.now(timezone.utc)
        active: list[Anomaly] = []

        current_queue = await _get_current_queue_depth(db, store_id)
        avg_queue_7d = await _get_7day_avg_queue(db, store_id)
        if avg_queue_7d > 0 and current_queue > avg_queue_7d * ANOMALY_THRESHOLDS["queue_spike_multiplier"]:
            severity = "CRITICAL" if current_queue > avg_queue_7d * 3 else "WARN"
            active.append(
                Anomaly(
                    anomaly_id=str(uuid.uuid4()),
                    anomaly_type="QUEUE_SPIKE",
                    severity=severity,  # type: ignore[arg-type]
                    description=(
                        f"Billing queue activity {current_queue} is {current_queue / avg_queue_7d:.1f}x the 7-day average of {avg_queue_7d:.1f}"
                    ),
                    suggested_action="Open additional billing counter or move 1 staff to billing for 20 minutes",
                    detected_at=now,
                    metadata={"current_queue": current_queue, "avg_7d": avg_queue_7d},
                )
            )

        today_conversion = await _get_today_conversion_rate(db, store_id)
        avg_conversion_7d = await _get_7day_avg_conversion(db, store_id)
        if avg_conversion_7d > 0 and today_conversion < avg_conversion_7d * ANOMALY_THRESHOLDS["conversion_drop_pct"]:
            drop_pct = round((1 - today_conversion / avg_conversion_7d) * 100, 1)
            active.append(
                Anomaly(
                    anomaly_id=str(uuid.uuid4()),
                    anomaly_type="CONVERSION_DROP",
                    severity="WARN",
                    description=(
                        f"Today's conversion rate {today_conversion:.1%} is {drop_pct}% below the 7-day average of {avg_conversion_7d:.1%}"
                    ),
                    suggested_action="Check staff coverage and inventory gaps in high-dwell zones",
                    detected_at=now,
                    metadata={"today": today_conversion, "avg_7d": avg_conversion_7d},
                )
            )

        dead_zone_candidates: list[tuple[str, float | None]] = []
        for zone_id in _load_zones_from_layout(store_id):
            last_visit = await _get_last_zone_visit(db, store_id, zone_id)
            if last_visit is None:
                dead_zone_candidates.append((zone_id, None))
                continue

            minutes_since = (now - last_visit).total_seconds() / 60.0
            if minutes_since > ANOMALY_THRESHOLDS["dead_zone_minutes"]:
                dead_zone_candidates.append((zone_id, minutes_since))

        if dead_zone_candidates:
            zone_id, minutes_since = sorted(
                dead_zone_candidates,
                key=lambda item: float("inf") if item[1] is None else item[1],
                reverse=True,
            )[0]
            if minutes_since is None:
                description = f"Zone {zone_id} has no recorded customer visits in the active demo window"
            else:
                description = f"Traffic collapsed in {zone_id}; no customer visits for the last {int(minutes_since)} minutes"
            active.append(
                Anomaly(
                    anomaly_id=str(uuid.uuid4()),
                    anomaly_type="DEAD_ZONE",
                    severity="INFO",
                    description=description,
                    suggested_action=f"Refresh merchandising or run staff-led discovery in {zone_id}",
                    detected_at=now,
                    metadata={"zone_id": zone_id, "minutes_since_last_visit": None if minutes_since is None else int(minutes_since)},
                )
            )

        hotspot = await _get_hotspot_zone(db, store_id)
        if hotspot is not None and hotspot[0] and float(hotspot[2] or 0.0) >= ANOMALY_THRESHOLDS["hotspot_dwell_ms"]:
            active.append(
                Anomaly(
                    anomaly_id=str(uuid.uuid4()),
                    anomaly_type="HOTSPOT_CONGESTION",
                    severity="WARN",
                    description=(
                        f"{hotspot[0]} is holding shoppers for {int(float(hotspot[2]) / 1000)} seconds on average, "
                        "suggesting crowding or difficult decision-making."
                    ),
                    suggested_action="Deploy an advisor to the hotspot and clear any aisle friction nearby",
                    detected_at=now,
                    metadata={"zone_id": hotspot[0], "visitors": int(hotspot[1] or 0), "avg_dwell_ms": float(hotspot[2] or 0.0)},
                )
            )

        low_confidence_ratio = await _get_low_confidence_ratio(db, store_id)
        if low_confidence_ratio >= ANOMALY_THRESHOLDS["low_confidence_ratio"]:
            active.append(
                Anomaly(
                    anomaly_id=str(uuid.uuid4()),
                    anomaly_type="LOW_CONFIDENCE",
                    severity="WARN",
                    description=(
                        f"{low_confidence_ratio:.0%} of recent events were low-confidence, so inferred engagement is carrying more weight than direct observation."
                    ),
                    suggested_action="Check camera angle, lighting, or occlusion on the noisiest feed before acting on micro-zone deltas",
                    detected_at=now,
                    metadata={"low_confidence_ratio": round(low_confidence_ratio, 3)},
                )
            )

        # Stale feed anomaly (store-level)
        last_event_res = await db.execute(
            text("SELECT MAX(timestamp) FROM events WHERE store_id = :store_id"),
            {"store_id": store_id},
        )
        last_event = last_event_res.scalar_one_or_none()
        if last_event is not None:
            lag_minutes = (now - last_event).total_seconds() / 60.0
            if lag_minutes > 10:
                active.append(
                    Anomaly(
                        anomaly_id=str(uuid.uuid4()),
                        anomaly_type="STALE_FEED",
                        severity="WARN",
                        description=f"No events received for {int(lag_minutes)} minutes",
                        suggested_action="Check CCTV feed and pipeline runner",
                        detected_at=now,
                        metadata={"lag_minutes": int(lag_minutes)},
                    )
                )

        return AnomalyResponse(store_id=store_id, active_anomalies=active, checked_at=now)
    except Exception as e:
        raise HTTPException(status_code=503, detail={"error": "ANOMALIES_FAILED", "message": str(e)})
