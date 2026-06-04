"""
Event ingestion and session attribution endpoints.

Handles validation, deduplication, persistence, and session
tracking for incoming behavioral events. Also performs POS
correlation to support conversion and funnel analytics.
"""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db_session
from app.event_bus import event_bus
from app.models import IngestRequest, IngestResponse, StoreEvent
from pipeline.pos_correlator import SessionRecord, correlate_transactions_to_sessions, load_pos_transactions


router = APIRouter(prefix="/events", tags=["ingestion"])


def _resolve_pos_csv_path() -> Path | None:
    candidates = [
        Path("data/POS - sample transactionsb1e826f.csv"),
        Path("/app/data/POS - sample transactionsb1e826f.csv"),
        Path("data/pos_transactions.csv"),
        Path("/app/data/pos_transactions.csv"),
    ]
    for path in candidates:
        if path.exists():
            return path
    return None


async def _apply_pos_attribution(db: AsyncSession) -> None:
    pos_csv_path = _resolve_pos_csv_path()
    if pos_csv_path is None:
        return

    transactions = load_pos_transactions(pos_csv_path)
    if not transactions:
        return

    sessions_res = await db.execute(
        text(
            """
            SELECT session_id, store_id, visitor_id, entry_ts, exit_ts, reached_billing, is_staff, is_converted
            FROM visitor_sessions
            WHERE is_staff = FALSE
            """
        )
    )
    sessions = [
        SessionRecord(
            session_id=str(row[0]),
            store_id=str(row[1]),
            visitor_id=str(row[2]),
            entry_ts=row[3],
            exit_ts=row[4],
            reached_billing=bool(row[5]),
            is_staff=bool(row[6]),
            is_converted=bool(row[7]),
        )
        for row in sessions_res.fetchall()
    ]

    if not sessions:
        return

    correlations, updated_sessions = correlate_transactions_to_sessions(transactions, sessions)
    tx_by_id = {tx.transaction_id: tx for tx in transactions}
    converted_sessions = {session.session_id for session in updated_sessions if session.is_converted}

    for correlation in correlations:
        tx = tx_by_id.get(correlation.transaction_id)
        if tx is None:
            continue

        await db.execute(
            text(
                """
                UPDATE visitor_sessions
                SET is_converted = TRUE,
                    conversion_ts = COALESCE(conversion_ts, :conversion_ts)
                WHERE session_id = :session_id
                """
            ),
            {
                "session_id": correlation.session_id,
                "conversion_ts": tx.timestamp,
            },
        )

    for tx in transactions:
        await db.execute(
            text(
                """
                INSERT INTO pos_transactions (
                    store_id, transaction_id, timestamp, basket_value,
                    order_date, brand_name, dep_name, sub_category, correlated_session_id
                )
                VALUES (
                    CAST(:store_id AS varchar), CAST(:transaction_id AS varchar), :timestamp, :basket_value,
                    :order_date, :brand_name, :dep_name, :sub_category, :correlated_session_id
                )
                ON CONFLICT (transaction_id) DO UPDATE SET
                    correlated_session_id = EXCLUDED.correlated_session_id
                """
            ),
                {
                        "store_id": str(tx.store_id),
                        "transaction_id": str(tx.transaction_id),
                        "timestamp": tx.timestamp,
                        "basket_value": tx.basket_value,
                        "order_date": tx.order_date,
                        "brand_name": tx.brand_name,
                        "dep_name": tx.dep_name,
                        "sub_category": tx.sub_category,
                        "correlated_session_id": next(
                            (correlation.session_id for correlation in correlations if correlation.transaction_id == tx.transaction_id),
                            None,
                        ),
                    },
        )


@router.post("/ingest", response_model=IngestResponse)
async def ingest_events(payload: IngestRequest, db: AsyncSession = Depends(get_db_session)) -> IngestResponse:
    accepted = 0
    rejected = 0
    duplicate = 0
    errors: list[dict] = []

    async def is_cross_camera_duplicate(ev: StoreEvent) -> bool:
        # Same visitor_id within +/-5 seconds from another camera for the same store.
        window_start = ev.timestamp - timedelta(seconds=5)
        window_end = ev.timestamp + timedelta(seconds=5)
        res = await db.execute(
            text(
                """
                SELECT 1
                FROM events
                WHERE store_id = :store_id
                  AND visitor_id = :visitor_id
                  AND camera_id <> :camera_id
                  AND timestamp BETWEEN :window_start AND :window_end
                LIMIT 1
                """
            ),
            {
                "store_id": ev.store_id,
                "visitor_id": ev.visitor_id,
                "camera_id": ev.camera_id,
                "window_start": window_start,
                "window_end": window_end,
            },
        )
        return res.scalar_one_or_none() is not None

    async def update_sessions(ev: StoreEvent) -> None:
        # Minimal sessionization needed for Phase 3 metrics/funnel.
        if ev.event_type in ("ENTRY", "REENTRY"):
            session_id = f"{ev.visitor_id}_{int(ev.timestamp.timestamp())}"
            await db.execute(
                text(
                    """
                    INSERT INTO visitor_sessions (
                      session_id, store_id, visitor_id, entry_ts, is_staff, is_reentry
                    ) VALUES (
                      :session_id, :store_id, :visitor_id, :entry_ts, :is_staff, :is_reentry
                    )
                    ON CONFLICT (session_id) DO NOTHING
                    """
                ),
                {
                    "session_id": session_id[:50],
                    "store_id": ev.store_id,
                    "visitor_id": ev.visitor_id,
                    "entry_ts": ev.timestamp,
                    "is_staff": ev.is_staff,
                    "is_reentry": ev.event_type == "REENTRY",
                },
            )
            return

        if ev.event_type == "EXIT":
            # Close the most recent open session.
            await db.execute(
                text(
                    """
                    UPDATE visitor_sessions
                    SET exit_ts = :exit_ts,
                        total_dwell_ms = GREATEST(0, (EXTRACT(EPOCH FROM (:exit_ts - entry_ts)) * 1000)::int),
                        is_staff = (is_staff OR :is_staff)
                    WHERE id = (
                      SELECT id FROM visitor_sessions
                      WHERE store_id = :store_id AND visitor_id = :visitor_id AND exit_ts IS NULL
                      ORDER BY entry_ts DESC
                      LIMIT 1
                    )
                    """
                ),
                {
                    "exit_ts": ev.timestamp,
                    "is_staff": ev.is_staff,
                    "store_id": ev.store_id,
                    "visitor_id": ev.visitor_id,
                },
            )
            return

        if ev.event_type in ("ZONE_ENTER", "ZONE_DWELL", "BILLING_QUEUE_JOIN"):
            zone_id = ev.zone_id
            reached_billing = zone_id == "CASH_COUNTER"
            if zone_id is None:
                await db.execute(
                    text(
                        """
                        UPDATE visitor_sessions
                        SET reached_billing = (reached_billing OR :reached_billing),
                            is_staff = (is_staff OR :is_staff)
                        WHERE id = (
                          SELECT id FROM visitor_sessions
                          WHERE store_id = :store_id AND visitor_id = :visitor_id AND exit_ts IS NULL
                          ORDER BY entry_ts DESC
                          LIMIT 1
                        )
                        """
                    ),
                    {
                        "reached_billing": reached_billing,
                        "is_staff": ev.is_staff,
                        "store_id": ev.store_id,
                        "visitor_id": ev.visitor_id,
                    },
                )
            else:
                await db.execute(
                    text(
                        """
                        UPDATE visitor_sessions
                        SET zones_visited = zones_visited || to_jsonb(CAST(:zone_id AS text)),
                            reached_billing = (reached_billing OR :reached_billing),
                            is_staff = (is_staff OR :is_staff)
                        WHERE id = (
                          SELECT id FROM visitor_sessions
                          WHERE store_id = :store_id AND visitor_id = :visitor_id AND exit_ts IS NULL
                          ORDER BY entry_ts DESC
                          LIMIT 1
                        )
                        """
                    ),
                    {
                        "zone_id": zone_id,
                        "reached_billing": reached_billing,
                        "is_staff": ev.is_staff,
                        "store_id": ev.store_id,
                        "visitor_id": ev.visitor_id,
                    },
                )
            return

    try:
        event_ids = [str(e.event_id) for e in payload.events]
        existing_res = await db.execute(
            text("SELECT event_id FROM events WHERE event_id = ANY(CAST(:ids AS uuid[]))"),
            {"ids": event_ids},
        )
        existing_ids = {str(r[0]) for r in existing_res.fetchall()}

        # Insert events in order; keep partial failure accounting.
        for ev in payload.events:
            ev_id = str(ev.event_id)
            # The session update must happen for every event to correctly build session history,
            # even if the base event is a duplicate.
            await update_sessions(ev)

            if ev_id in existing_ids:
                duplicate += 1
                continue

            if await is_cross_camera_duplicate(ev):
                duplicate += 1
                continue

            metadata_dict = ev.metadata.model_dump()

            res = await db.execute(
                text(
                    """
                    INSERT INTO events (
                        event_id, store_id, camera_id, visitor_id, event_type,
                        timestamp, zone_id, dwell_ms, is_staff, confidence, metadata
                    )
                    VALUES (
                        :event_id, :store_id, :camera_id, :visitor_id, :event_type,
                        :timestamp, :zone_id, :dwell_ms, :is_staff, :confidence, CAST(:metadata AS jsonb)
                    )
                    ON CONFLICT (event_id) DO NOTHING
                    RETURNING id
                    """
                ),
                {
                    "event_id": ev_id,
                    "store_id": ev.store_id,
                    "camera_id": ev.camera_id,
                    "visitor_id": ev.visitor_id,
                    "event_type": ev.event_type.value,
                    "timestamp": ev.timestamp,
                    "zone_id": ev.zone_id,
                    "dwell_ms": ev.dwell_ms,
                    "is_staff": ev.is_staff,
                    "confidence": ev.confidence,
                    "metadata": json.dumps(metadata_dict),
                },
            )

            inserted_id = res.scalar_one_or_none()
            if inserted_id is None:
                duplicate += 1
                existing_ids.add(ev_id)
                continue

            accepted += 1
            existing_ids.add(ev_id)
            event_bus.publish(
                {
                    "event_id": ev_id,
                    "store_id": ev.store_id,
                    "camera_id": ev.camera_id,
                    "visitor_id": ev.visitor_id,
                    "event_type": ev.event_type.value,
                    "timestamp": ev.timestamp.isoformat(),
                    "zone_id": ev.zone_id,
                    "dwell_ms": ev.dwell_ms,
                    "is_staff": ev.is_staff,
                    "confidence": ev.confidence,
                    "metadata": metadata_dict,
                }
            )
            await update_sessions(ev)

        await _apply_pos_attribution(db)
        await db.commit()
        return IngestResponse(
            accepted=accepted,
            rejected=rejected,
            duplicate=duplicate,
            errors=errors,
        )
    except Exception as e:
        await db.rollback()
        raise HTTPException(status_code=503, detail={"error": "INGEST_FAILED", "message": str(e)})
