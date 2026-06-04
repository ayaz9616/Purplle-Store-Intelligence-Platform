from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db_session
from app.models import InsightsResponse
from app.metrics import store_metrics
from app.funnel import funnel
from app.heatmap import heatmap
from app.anomalies import anomalies as anomalies_endpoint


router = APIRouter(prefix="/stores", tags=["insights"])


def _queue_risk(current_queue: int, avg_7d: float) -> str:
    if avg_7d <= 0:
        return "LOW"
    if current_queue > avg_7d * 2.0:
        return "HIGH"
    if current_queue > avg_7d * 1.3:
        return "MEDIUM"
    return "LOW"


@router.get("/{store_id}/insights", response_model=InsightsResponse)
async def insights(store_id: str, db: AsyncSession = Depends(get_db_session)) -> InsightsResponse:
    try:
        # Use same-day window by default (consistent with other endpoints)
        target_date = datetime.now(timezone.utc).date().isoformat()

        m = await store_metrics(store_id=store_id, date=target_date, db=db)
        f = await funnel(store_id=store_id, date=target_date, db=db)
        h = await heatmap(store_id=store_id, date=target_date, db=db)
        a = await anomalies_endpoint(store_id=store_id, db=db)

        top_zone = None
        dead_zone = None
        best_conversion_zone = None

        if h.zones:
            top_zone = max(h.zones, key=lambda z: z.overall_score).zone_id
            zero_visit = [z for z in h.zones if z.visit_frequency == 0]
            if zero_visit:
                dead_zone = zero_visit[0].zone_id
            else:
                dead_zone = min(h.zones, key=lambda z: z.traffic_score).zone_id

            best_conversion_zone = max(h.zones, key=lambda z: (z.conversion_score, z.visit_frequency)).zone_id

        # Queue risk derived from anomaly metadata if present, else from metrics queue_depth.
        avg_7d = 0.0
        for an in a.active_anomalies:
            if an.anomaly_type == "QUEUE_SPIKE":
                avg_7d = float(an.metadata.get("avg_7d") or 0.0)
                break

        queue_risk = _queue_risk(m.queue_depth, avg_7d)

        recommended_action = "Replicate winning display cues into low-performing zones."
        if any(an.anomaly_type == "QUEUE_SPIKE" for an in a.active_anomalies) or queue_risk == "HIGH":
            recommended_action = "Open another billing counter / move 1 staff to billing for 20 minutes."
        elif dead_zone:
            recommended_action = f"Run staff-led discovery + promo callout in {dead_zone} for 30 minutes."
        elif any(an.anomaly_type == "CONVERSION_DROP" for an in a.active_anomalies):
            recommended_action = f"Investigate blockers around {top_zone or 'top zone'}: staffing, inventory, or pricing."
        elif best_conversion_zone:
            recommended_action = f"Replicate cues from {best_conversion_zone} into low-performing zones."

        business_summary = (
            f"{store_id} has {m.unique_visitors} customer sessions today with conversion rate {m.conversion_rate:.1%}. "
            f"Queue depth is {m.queue_depth} and abandonment rate is {m.abandonment_rate:.1%}. "
            f"Top zone is {top_zone or 'N/A'}; dead zone candidate is {dead_zone or 'N/A'}."
        )

        return InsightsResponse(
            store_id=store_id,
            window=target_date,
            top_zone=top_zone,
            dead_zone=dead_zone,
            best_conversion_zone=best_conversion_zone,
            queue_risk=queue_risk,  # type: ignore[arg-type]
            recommended_action=recommended_action,
            business_summary=business_summary,
            confidence_level=h.confidence_level,
            generated_at=datetime.now(timezone.utc),
        )
    except Exception as e:
        raise HTTPException(status_code=503, detail={"error": "INSIGHTS_FAILED", "message": str(e)})
