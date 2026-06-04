"""
Event schema definitions and JSONL event emission utilities.

This module defines the canonical event format used throughout the
retail analytics pipeline and provides a lightweight event writer
for persisting events to JSONL files.

Responsibilities:

- Define supported behavioral event types.
- Construct standardized event payloads.
- Enforce schema consistency across pipeline stages.
- Generate unique event identifiers.
- Normalize timestamps and confidence values.
- Persist events as line-delimited JSON records.

Each emitted event represents a visitor interaction or movement within
the store and serves as the source of truth for downstream analytics
including funnel computation, heatmap generation, dwell-time analysis,
queue monitoring, and anomaly detection.

Events are written directly to JSONL storage to maintain a simple,
portable, and reproducible processing architecture without requiring
external messaging systems or streaming infrastructure.

The emitter preserves all generated events, including low-confidence
observations, allowing downstream analytics and validation layers to
apply their own confidence thresholds when required.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Optional


class EventType(str, Enum):
	ENTRY = "ENTRY"
	EXIT = "EXIT"
	ZONE_ENTER = "ZONE_ENTER"
	ZONE_EXIT = "ZONE_EXIT"
	ZONE_DWELL = "ZONE_DWELL"
	BILLING_QUEUE_JOIN = "BILLING_QUEUE_JOIN"
	BILLING_QUEUE_ABANDON = "BILLING_QUEUE_ABANDON"
	REENTRY = "REENTRY"


def build_event(
	*,
	store_id: str,
	camera_id: str,
	visitor_id: str,
	event_type: EventType,
	timestamp: datetime,
	zone_id: Optional[str] = None,
	dwell_ms: int = 0,
	is_staff: bool,
	confidence: float,
	session_seq: int,
	queue_depth: Optional[int] = None,
	sku_zone: Optional[str] = None,
	metadata: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
	base_meta: dict[str, Any] = {
		"queue_depth": queue_depth,
		"sku_zone": sku_zone,
		"session_seq": session_seq,
	}
	if metadata:
		base_meta.update(metadata)

	return {
		"event_id": str(uuid.uuid4()),
		"store_id": store_id,
		"camera_id": camera_id,
		"visitor_id": visitor_id,
		"event_type": event_type.value,
		"timestamp": timestamp.isoformat().replace("+00:00", "Z"),
		"zone_id": zone_id,
		"dwell_ms": int(max(0, dwell_ms)),
		"is_staff": bool(is_staff),
		"confidence": float(max(0.0, min(1.0, confidence))),
		"metadata": base_meta,
	}


@dataclass
class EventEmitter:
	output_path: Path

	def __post_init__(self) -> None:
		self.output_path.parent.mkdir(parents=True, exist_ok=True)
		self._fh = self.output_path.open("a", encoding="utf-8")

	def emit(self, event: dict[str, Any]) -> None:
		self._fh.write(json.dumps(event, ensure_ascii=False) + "\n")
		self._fh.flush()

	def close(self) -> None:
		try:
			self._fh.close()
		except Exception:
			pass
