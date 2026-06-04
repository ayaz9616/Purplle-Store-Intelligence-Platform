"""
Staff identification using behavioral and appearance-based heuristics.

This module distinguishes store staff from customers using a hybrid
scoring approach based on observed movement patterns, store engagement,
and optional appearance cues.

Core signals used for classification:

- Time spent inside the store
- Diversity of zones visited
- Frequency of billing-area interactions
- Optional uniform-color detection

Staff identification is performed using a weighted scoring model where
behavioral signals dominate the final decision. The appearance-based
uniform signal acts only as a weak prior and is never sufficient on its
own to classify an individual as staff.

This approach was selected because labeled staff-identification datasets
are unavailable for the target retail environment. By relying primarily
on duration and movement patterns, the detector remains explainable,
lightweight, and adaptable across different store layouts and camera
conditions.

Conservative guardrails are applied to reduce false positives, including
a minimum observation period before any track can be classified as staff.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

import cv2
import numpy as np


@dataclass
class TrackStaffState:
	first_seen_ts: datetime
	last_seen_ts: datetime
	zones_visited: set[str] = field(default_factory=set)
	billing_visits: int = 0
	uniform_hits: int = 0
	uniform_checks: int = 0
	is_staff: bool = False


class StaffDetector:
	"""Hybrid staff detection optimized for few stores + offline CCTV.

	Rationale:
	- Uniform-only is brittle (lighting, brand colors, customers in dark clothes).
	- Duration + movement patterns are strong staff indicators without labels.
	- Billing visits help separate staff vs wandering visitors.
	"""

	BILLING_ZONE_ID = "CASH_COUNTER"

	# Optional uniform prior: default dark navy/black ranges (tunable per store).
	UNIFORM_HSV_RANGES = [
		(np.array([100, 50, 20]), np.array([130, 255, 100])),
		(np.array([0, 0, 0]), np.array([180, 50, 60])),
	]

	def __init__(
		self,
		staff_threshold: float = 0.75,
		min_minutes_before_staff: float = 8.0,
	):
		self.staff_threshold = staff_threshold
		self.min_minutes_before_staff = min_minutes_before_staff
		self._state: dict[int, TrackStaffState] = {}

	def is_staff(
		self,
		*,
		track_id: int,
		frame_ts: datetime,
		zone_id: Optional[str],
		frame,
		bbox,
	) -> bool:
		state = self._state.get(track_id)
		if state is None:
			state = TrackStaffState(first_seen_ts=frame_ts, last_seen_ts=frame_ts)
			self._state[track_id] = state
		else:
			state.last_seen_ts = frame_ts

		if zone_id:
			state.zones_visited.add(zone_id)
			if zone_id == self.BILLING_ZONE_ID:
				state.billing_visits += 1

		# Optional weak prior: uniform color
		uniform_hit = self._uniform_signal(frame, bbox)
		state.uniform_checks += 1
		if uniform_hit:
			state.uniform_hits += 1

		score = self._staff_score(state)
		minutes_in_store = (state.last_seen_ts - state.first_seen_ts).total_seconds() / 60.0

		# Guardrail: don’t mark staff too early.
		if minutes_in_store < self.min_minutes_before_staff:
			state.is_staff = False
			return False

		state.is_staff = score >= self.staff_threshold
		return state.is_staff

	def _staff_score(self, state: TrackStaffState) -> float:
		minutes_in_store = (state.last_seen_ts - state.first_seen_ts).total_seconds() / 60.0

		duration_score = min(1.0, minutes_in_store / 20.0)  # saturates at 20min
		zone_diversity_score = min(1.0, len(state.zones_visited) / 8.0)  # saturates at 8 zones
		billing_score = min(1.0, state.billing_visits / 3.0)  # 3+ billing touches
		uniform_rate = state.uniform_hits / max(1, state.uniform_checks)
		uniform_score = 1.0 if uniform_rate >= 0.55 else 0.0

		# Required hybrid: duration + diversity + billing dominate; uniform is optional.
		return round(
			0.45 * duration_score
			+ 0.35 * zone_diversity_score
			+ 0.15 * billing_score
			+ 0.05 * uniform_score,
			4,
		)

	def _uniform_signal(self, frame, bbox) -> bool:
		x1, y1, x2, y2 = map(int, bbox)
		torso_y1 = y1 + int((y2 - y1) * 0.3)
		torso_y2 = y1 + int((y2 - y1) * 0.7)
		torso = frame[torso_y1:torso_y2, x1:x2]
		if torso.size == 0:
			return False
		hsv = cv2.cvtColor(torso, cv2.COLOR_BGR2HSV)
		total_pixels = torso.shape[0] * torso.shape[1]
		for lower, upper in self.UNIFORM_HSV_RANGES:
			mask = cv2.inRange(hsv, lower, upper)
			uniform_pixels = cv2.countNonZero(mask)
			if uniform_pixels / max(1, total_pixels) > 0.55:
				return True
		return False
