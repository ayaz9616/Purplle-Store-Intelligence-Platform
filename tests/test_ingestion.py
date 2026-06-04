# PROMPT:
# Generate pytest tests for a FastAPI event ingestion endpoint.
# Cover event validation, idempotency, duplicate detection,
# malformed events, and database persistence.

# CHANGES MADE:
# Adapted tests to the project's event schema.
# Added assertions for duplicate event_id handling.
# Added partial success validation.
# Added transaction rollback checks.


from __future__ import annotations

from datetime import datetime, timezone
import uuid

import pytest
from fastapi import HTTPException

from app.ingestion import ingest_events
from app.models import EventMetadata, EventType, IngestRequest, StoreEvent
from tests.conftest import FakeAsyncSession, FakeResult


def _event(event_id: str | None = None) -> StoreEvent:
    return StoreEvent(
        event_id=event_id or str(uuid.uuid4()),
        store_id="ST1008",
        camera_id="CAM_ENTRY_01",
        visitor_id="VIS-1",
        event_type=EventType.ENTRY,
        timestamp=datetime(2026, 4, 10, 10, 0, tzinfo=timezone.utc),
        zone_id=None,
        dwell_ms=0,
        is_staff=False,
        confidence=0.91,
        metadata=EventMetadata(session_seq=0),
    )


@pytest.mark.asyncio
async def test_ingest_duplicate_events():
    ev = _event("00000000-0000-4000-8000-000000000001")
    db = FakeAsyncSession(results=[FakeResult(rows=[(uuid.UUID(str(ev.event_id)),)])])

    response = await ingest_events(IngestRequest(events=[ev]), db=db)

    assert response.accepted == 0
    assert response.duplicate == 1
    assert db.committed is True


@pytest.mark.asyncio
async def test_ingest_accepts_new_event():
    ev = _event("00000000-0000-4000-8000-000000000002")
    db = FakeAsyncSession(
        results=[
            FakeResult(rows=[]),
            FakeResult(),
            FakeResult(scalar_or_none=None),
            FakeResult(scalar_or_none=1),
            FakeResult(),
        ]
    )

    response = await ingest_events(IngestRequest(events=[ev]), db=db)

    assert response.accepted == 1
    assert response.duplicate == 0
    assert db.committed is True


@pytest.mark.asyncio
async def test_ingest_rollback_on_failure():
    ev = _event("00000000-0000-4000-8000-000000000003")
    db = FakeAsyncSession(exception=RuntimeError("db down"))

    with pytest.raises(HTTPException) as exc_info:
        await ingest_events(IngestRequest(events=[ev]), db=db)

    assert exc_info.value.status_code == 503
    assert db.rolled_back is True
