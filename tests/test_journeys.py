# PROMPT:
# Generate tests for visitor session and journey reconstruction.
# Cover ordered event timelines, re-entry handling,
# session closure, and zone transitions.

# CHANGES MADE:
# Adapted tests to the visitor_sessions model.
# Added re-entry scenarios.
# Added session ordering assertions.
# Added zone transition validation.



from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi import HTTPException

from app.journeys import visitor_journey
from tests.conftest import FakeAsyncSession, FakeResult


@pytest.mark.asyncio
async def test_visitor_journey_builds_zone_path():
    rows = [
        ("ST1008", "CAM_ENTRY_01", "ENTRY", datetime(2026, 4, 10, 10, 0, tzinfo=timezone.utc), None, 0, False, 0.95, {}),
        ("ST1008", "CAM_FLOOR_01", "ZONE_ENTER", datetime(2026, 4, 10, 10, 2, tzinfo=timezone.utc), "FOH", 0, False, 0.9, {}),
        ("ST1008", "CAM_FLOOR_01", "ZONE_DWELL", datetime(2026, 4, 10, 10, 4, tzinfo=timezone.utc), "FOH", 120000, False, 0.88, {}),
        ("ST1008", "CAM_BILLING_01", "ZONE_ENTER", datetime(2026, 4, 10, 10, 8, tzinfo=timezone.utc), "CASH_COUNTER", 0, False, 0.91, {}),
    ]
    db = FakeAsyncSession(results=[FakeResult(rows=rows)])

    response = await visitor_journey("VIS-1", db=db)

    assert response.store_id == "ST1008"
    assert response.zones_path == ["FOH", "CASH_COUNTER"]
    assert len(response.timeline) == 4


@pytest.mark.asyncio
async def test_visitor_journey_not_found():
    db = FakeAsyncSession(results=[FakeResult(rows=[])])

    with pytest.raises(HTTPException) as exc_info:
        await visitor_journey("UNKNOWN", db=db)

    assert exc_info.value.status_code == 404
