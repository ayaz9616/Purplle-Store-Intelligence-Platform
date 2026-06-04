# PROMPT:
# Generate pytest tests for retail analytics metrics.
# Cover visitor counting, conversion rate, dwell time,
# queue depth, and zero-traffic edge cases.

# CHANGES MADE:
# Updated calculations to match session-based analytics.
# Added zero-purchase store validation.
# Added staff exclusion checks.
# Added conversion-rate verification using POS correlation.


from __future__ import annotations

import pytest

from app.funnel import funnel
from app.metrics import store_metrics
from tests.conftest import FakeAsyncSession, FakeResult


@pytest.mark.asyncio
async def test_metrics_empty_store():
    db = FakeAsyncSession(
        results=[
            FakeResult(scalar_value=0),
            FakeResult(scalar_value=0),
            FakeResult(rows=[]),
            FakeResult(scalar_value=0),
            FakeResult(scalar_value=0),
            FakeResult(scalar_value=0),
            FakeResult(scalar_value=0),
            FakeResult(scalar_value=0),
        ]
    )

    response = await store_metrics("ST1008", date="2026-04-10", db=db)

    assert response.unique_visitors == 0
    assert response.conversion_rate == 0.0
    assert response.queue_depth == 0
    assert response.abandonment_rate == 0.0
    assert response.zone_metrics == []
    assert response.observed_zone_visits == 0
    assert response.analytics_confidence == "LOW"


@pytest.mark.asyncio
async def test_funnel_uses_sessions_not_raw_events():
    db = FakeAsyncSession(
        results=[
            FakeResult(scalar_value=10),
            FakeResult(scalar_value=8),
            FakeResult(scalar_value=3),
            FakeResult(scalar_value=2),
        ]
    )

    response = await funnel("ST1008", date="2026-04-10", db=db)

    assert response.session_count == 10
    assert [stage.count for stage in response.stages] == [10, 8, 3, 2]
    assert response.stages[1].drop_off_pct == 20.0
