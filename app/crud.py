"""Database query helpers.

Provides lightweight data access utilities used by admin/debug
endpoints, including recent event retrieval and event quality
monitoring queries.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def fetch_recent_events(
    db: AsyncSession,
    *,
    store_id: str | None = None,
    limit: int = 50,
) -> list[dict]:
    query = """
        SELECT event_id, store_id, camera_id, visitor_id, event_type, timestamp,
               zone_id, dwell_ms, is_staff, confidence, metadata
        FROM events
        {where_clause}
        ORDER BY timestamp DESC, id DESC
        LIMIT :limit
    """
    params: dict[str, object] = {"limit": limit}
    where_clause = ""
    if store_id:
        where_clause = "WHERE store_id = :store_id"
        params["store_id"] = store_id

    res = await db.execute(text(query.format(where_clause=where_clause)), params)
    rows = res.fetchall()
    return [
        {
            "event_id": str(row[0]),
            "store_id": row[1],
            "camera_id": row[2],
            "visitor_id": row[3],
            "event_type": row[4],
            "timestamp": row[5].isoformat() if row[5] else None,
            "zone_id": row[6],
            "dwell_ms": row[7],
            "is_staff": row[8],
            "confidence": row[9],
            "metadata": dict(row[10] or {}),
        }
        for row in rows
    ]


async def count_low_confidence_events(
    db: AsyncSession,
    *,
    store_id: str | None = None,
    threshold: float = 0.6,
) -> int:
    query = """
        SELECT COUNT(*)
        FROM events
        WHERE confidence < :threshold
        {store_clause}
    """
    params: dict[str, object] = {"threshold": threshold}
    store_clause = ""
    if store_id:
        store_clause = "AND store_id = :store_id"
        params["store_id"] = store_id
    res = await db.execute(text(query.format(store_clause=store_clause)), params)
    return int(res.scalar_one() or 0)
