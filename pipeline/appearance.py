"""
Re-entry detection using lightweight appearance signature matching.

This module maintains visitor identity continuity across temporary exits
and re-entries without relying on computationally expensive deep
re-identification models.

Each exiting visitor is represented by an appearance signature composed of:

- HSV color histogram extracted from the torso region
- Bounding box aspect ratio
- Normalized bounding box size
- Exit timestamp
- Exit position within the frame

When a new visitor enters, the appearance signature is compared against
recent exit signatures stored within a configurable time window. A weighted
similarity score is calculated using:

- 50% color similarity
- 30% size and aspect ratio similarity
- 20% position similarity

If the similarity score exceeds the configured threshold, the visitor is
classified as a re-entry and the original visitor identifier is reused.

This deterministic matching approach provides a lightweight and explainable
alternative to deep Re-ID models while remaining suitable for CPU-based
retail analytics pipelines and near real-time processing workloads.
"""

from __future__ import annotations

import uuid
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import cv2
import numpy as np


@dataclass(frozen=True)
class AppearanceSignature:
	hist: np.ndarray
	aspect_ratio: float
	size_norm: float
	exit_ts: datetime
	exit_pos: tuple[float, float]


class AppearanceReentryMatcher:
	REENTRY_WINDOW = timedelta(minutes=10)
	REENTRY_THRESHOLD = 0.78
	MAX_EXIT_POOL = 300

	def __init__(self):
		self._recent_exits: deque[tuple[str, AppearanceSignature]] = deque(maxlen=self.MAX_EXIT_POOL)
		self._track_to_visitor: dict[int, str] = {}

	def assign_visitor_id(
		self, *, frame, bbox, frame_ts: datetime, track_id: int
	) -> tuple[str, bool]:
		sig = self._signature(frame=frame, bbox=bbox, ts=frame_ts)

		best_id: str | None = None
		best_score = 0.0

		for visitor_id, exit_sig in self._recent_exits:
			if (frame_ts - exit_sig.exit_ts) > self.REENTRY_WINDOW:
				continue
			score = self._match_score(sig, exit_sig)
			if score > best_score:
				best_score = score
				best_id = visitor_id

		if best_id is not None and best_score >= self.REENTRY_THRESHOLD:
			visitor_id = best_id
			is_reentry = True
		else:
			visitor_id = f"VIS_{uuid.uuid4().hex[:6]}"
			is_reentry = False

		self._track_to_visitor[track_id] = visitor_id
		return visitor_id, is_reentry

	def record_exit(self, *, track_id: int, frame, bbox, exit_ts: datetime) -> None:
		visitor_id = self._track_to_visitor.get(track_id)
		if not visitor_id:
			return
		sig = self._signature(frame=frame, bbox=bbox, ts=exit_ts)
		self._recent_exits.appendleft((visitor_id, sig))

	def add_exit_snapshot(self, visitor_id: str, frame, bbox) -> None:
		sig = self._signature(
			frame=frame,
			bbox=bbox,
			ts=datetime.now(timezone.utc)
		)
		self._recent_exits.appendleft((visitor_id, sig))	

	def _signature(self, *, frame, bbox, ts: datetime) -> AppearanceSignature:
		h, w = frame.shape[:2]
		x1, y1, x2, y2 = map(float, bbox)
		bw = max(1.0, x2 - x1)
		bh = max(1.0, y2 - y1)
		cx = (x1 + x2) / 2.0
		cy = y2

		ix1, iy1, ix2, iy2 = map(int, [x1, y1, x2, y2])
		torso_y1 = iy1 + int((iy2 - iy1) * 0.3)
		torso_y2 = iy1 + int((iy2 - iy1) * 0.7)
		crop = frame[max(0, torso_y1) : max(0, torso_y2), max(0, ix1) : max(0, ix2)]
		hist = self._hsv_hist(crop) if crop.size else np.zeros((16, 16), dtype=np.float32)

		return AppearanceSignature(
			hist=hist,
			aspect_ratio=(bw / bh),
			size_norm=float((bw * bh) / max(1.0, w * h)),
			exit_ts=ts,
			exit_pos=(float(cx / max(1.0, w)), float(cy / max(1.0, h))),
		)

	def _match_score(self, s1: AppearanceSignature, s2: AppearanceSignature) -> float:
		color_sim = self._hist_similarity(s1.hist, s2.hist)
		size_sim = self._size_similarity(s1, s2)
		pos_sim = self._pos_similarity(s1.exit_pos, s2.exit_pos)
		return round(0.5 * color_sim + 0.3 * size_sim + 0.2 * pos_sim, 4)

	def _hsv_hist(self, bgr_crop) -> np.ndarray:
		hsv = cv2.cvtColor(bgr_crop, cv2.COLOR_BGR2HSV)
		hist = cv2.calcHist([hsv], [0, 1], None, [16, 16], [0, 180, 0, 256])
		cv2.normalize(hist, hist, alpha=0, beta=1, norm_type=cv2.NORM_MINMAX)
		return hist.astype(np.float32)

	def _hist_similarity(self, h1: np.ndarray, h2: np.ndarray) -> float:
		inter = float(np.minimum(h1, h2).sum())
		denom = float(np.maximum(h1, h2).sum())
		return 0.0 if denom <= 0 else max(0.0, min(1.0, inter / denom))

	def _size_similarity(self, s1: AppearanceSignature, s2: AppearanceSignature) -> float:
		size_diff = abs(s1.size_norm - s2.size_norm)
		ar_diff = abs(s1.aspect_ratio - s2.aspect_ratio)
		size_sim = max(0.0, 1.0 - (size_diff / 0.15))
		ar_sim = max(0.0, 1.0 - (ar_diff / 0.6))
		return max(0.0, min(1.0, 0.6 * size_sim + 0.4 * ar_sim))

	def _pos_similarity(self, p1: tuple[float, float], p2: tuple[float, float]) -> float:
		dx = p1[0] - p2[0]
		dy = p1[1] - p2[1]
		dist = float((dx * dx + dy * dy) ** 0.5)
		return max(0.0, min(1.0, 1.0 - dist / 0.35))
