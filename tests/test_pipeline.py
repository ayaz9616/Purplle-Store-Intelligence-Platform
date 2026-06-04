# PROMPT:
# Generate tests for a CCTV analytics detection pipeline.
# Cover event generation, zone mapping, visitor tracking,
# staff detection, and event schema validation.

# CHANGES MADE:
# Modified tests to use the repository event format.
# Added schema compliance checks.
# Added zone-mapping validation.
# Added staff detection assertions.
# Added event uniqueness verification.


from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import numpy as np

from pipeline.emit import EventType, build_event
from pipeline.pos_correlator import PosTransaction, SessionRecord, correlate_transactions_to_sessions
from pipeline.staff_detector import StaffDetector
from pipeline.zone_mapper import ZoneMapper


def test_event_schema_compliance():
    event = build_event(
        store_id="ST1008",
        camera_id="CAM_ENTRY_01",
        visitor_id="VIS_001",
        event_type=EventType.ENTRY,
        timestamp=datetime(2026, 4, 10, 10, 0, tzinfo=timezone.utc),
        is_staff=False,
        confidence=0.91,
        session_seq=0,
    )

    assert set(event) == {
        "event_id",
        "store_id",
        "camera_id",
        "visitor_id",
        "event_type",
        "timestamp",
        "zone_id",
        "dwell_ms",
        "is_staff",
        "confidence",
        "metadata",
    }
    assert event["event_type"] == "ENTRY"
    assert event["confidence"] == 0.91
    assert event["metadata"]["session_seq"] == 0


def test_event_id_uniqueness():
    base_kwargs = {
        "store_id": "ST1008",
        "camera_id": "CAM_ENTRY_01",
        "visitor_id": "VIS_001",
        "event_type": EventType.ENTRY,
        "timestamp": datetime(2026, 4, 10, 10, 0, tzinfo=timezone.utc),
        "is_staff": False,
        "confidence": 0.91,
        "session_seq": 0,
    }
    first = build_event(**base_kwargs)
    second = build_event(**base_kwargs)
    assert first["event_id"] != second["event_id"]


def test_zone_mapper_returns_expected_zone():
    mapper = ZoneMapper(
        {
            "zones": [
                {
                    "zone_id": "ENTRY_EXIT",
                    "camera": "CAM_ENTRY_01",
                    "polygon": [(0.0, 0.8), (1.0, 0.8), (1.0, 1.0), (0.0, 1.0)],
                }
            ]
        }
    )

    zone_id = mapper.get_zone(
        bbox=[20, 70, 40, 95],
        frame_wh=(100, 100),
        camera_id="CAM_ENTRY_01",
    )
    assert zone_id == "ENTRY_EXIT"


def test_staff_detector_flags_long_high_diversity_tracks():
    detector = StaffDetector(min_minutes_before_staff=0.0)
    frame = np.zeros((200, 120, 3), dtype=np.uint8)
    bbox = [10, 10, 60, 180]
    start = datetime(2026, 4, 10, 10, 0, tzinfo=timezone.utc)

    zones = [
        "ENTRY_EXIT",
        "FOH",
        "MINIMALIST",
        "CASH_COUNTER",
        "DERMDOC",
        "PMU",
        "MAYBELLINE",
        "ACCESSORIES",
    ]

    result = False
    for idx, zone in enumerate(zones):
        ts = start + timedelta(minutes=3 * idx)
        result = detector.is_staff(
            track_id=7,
            frame_ts=ts,
            zone_id=zone,
            frame=frame,
            bbox=bbox,
        )

    assert result is True


def test_pos_transactions_correlate_to_billing_sessions():
    tx = PosTransaction(
        transaction_id="INV-1",
        store_id="ST1008",
        timestamp=datetime(2026, 4, 10, 10, 40, tzinfo=timezone.utc),
        basket_value=Decimal("100"),
        order_date=datetime(2026, 4, 10, 10, 40, tzinfo=timezone.utc).date(),
        brand_name="Lakme",
    )
    sessions = [
        SessionRecord(
            session_id="S-1",
            store_id="ST1008",
            visitor_id="VIS-1",
            entry_ts=datetime(2026, 4, 10, 10, 5, tzinfo=timezone.utc),
            exit_ts=datetime(2026, 4, 10, 10, 35, tzinfo=timezone.utc),
            reached_billing=True,
        ),
        SessionRecord(
            session_id="S-2",
            store_id="ST1008",
            visitor_id="VIS-2",
            entry_ts=datetime(2026, 4, 10, 10, 10, tzinfo=timezone.utc),
            exit_ts=datetime(2026, 4, 10, 11, 5, tzinfo=timezone.utc),
            reached_billing=False,
        ),
    ]

    correlations, updated_sessions = correlate_transactions_to_sessions([tx], sessions)

    assert len(correlations) == 1
    assert correlations[0].session_id == "S-1"
    assert any(session.session_id == "S-1" and session.is_converted for session in updated_sessions)
