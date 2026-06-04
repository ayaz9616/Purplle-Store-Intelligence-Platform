"""
Store zone mapping and spatial localization utilities.

This module maps visitor detections to logical store zones using
polygon-based spatial boundaries defined in the store layout
configuration.

Core responsibilities:

- Load zone definitions from store layout metadata.
- Support both normalized and absolute-coordinate polygons.
- Convert visitor detections into spatial zone assignments.
- Associate tracked visitors with business-relevant store areas.
- Provide resilient fallback mappings when precise zone boundaries
  are unavailable.

Zone assignment is performed using the bottom-center point of each
detected bounding box, which serves as an approximation of the
visitor's floor contact position. This approach provides stable
localization for retail analytics use cases such as dwell tracking,
heatmap generation, funnel analysis, and customer journey modeling.

The mapper supports normalized polygon coordinates to maintain
compatibility across cameras with different resolutions and field
of view characteristics.

When exact polygon matching is unavailable, camera-level fallback
mappings are used to preserve pipeline continuity and prevent
analytics failures caused by incomplete store-layout definitions.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ZoneDef:
	zone_id: str
	polygon: list[tuple[float, float]]
	is_normalized: bool = False


class ZoneMapper:
	def __init__(self, store_layout: dict):
		self.camera_zones: dict[str, list[ZoneDef]] = {}
		self.camera_zone_fallback: dict[str, str] = self._load_camera_zone_fallback()

		for zone in store_layout.get("zones", []):
			cam = zone.get("camera")
			if not cam:
				continue

			polygon = zone.get("polygon")
			if not polygon:
				continue

			pts: list[tuple[float, float]] = []
			for p in polygon:
				if not isinstance(p, (list, tuple)) or len(p) != 2:
					continue
				pts.append((float(p[0]), float(p[1])))

			if not pts:
				continue

			self.camera_zones.setdefault(cam, []).append(
				ZoneDef(
					zone_id=str(zone.get("zone_id")),
					polygon=pts,
					is_normalized=max(max(x for x, _ in pts), max(y for _, y in pts)) <= 1.5,
				)
			)

	def get_zone(self, *, bbox, frame_wh: tuple[int, int], camera_id: str) -> str | None:
		"""Return zone_id for a bbox.

		bbox is expected as [x1, y1, x2, y2] in pixel coords.
		Polygons are stored in store-layout pixel coordinates., so we normalize the hit-test point.
		"""

		frame_w, frame_h = frame_wh
		if frame_w <= 0 or frame_h <= 0:
			return None

		x1, y1, x2, y2 = map(float, bbox)

		# Use bottom-center of bbox as a stable floor contact point.
		cx = (x1 + x2) / 2.0
		cy = y2

		nx = cx / float(frame_w)
		ny = cy / float(frame_h)

		# Store-layout coordinate system derived from Brigade layout.
		layout_x = nx * 4080.0
		layout_y = ny * 2554.0

		zones = self.camera_zones.get(camera_id, [])
		for zone_def in zones:
			px = nx if zone_def.is_normalized else layout_x
			py = ny if zone_def.is_normalized else layout_y
			if self._point_in_polygon(px, py, zone_def.polygon):
				return zone_def.zone_id

		fallback_zone = self.camera_zone_fallback.get(camera_id)
		if fallback_zone:
			return fallback_zone


		return None

	def _load_camera_zone_fallback(self) -> dict[str, str]:
		# Keep startup resilient: missing/invalid fallback file should not break pipeline.
		candidates = [Path("data/camera_zones.json"), Path("/app/data/camera_zones.json")]
		for path in candidates:
			if not path.exists():
				continue
			try:
				raw = json.loads(path.read_text(encoding="utf-8"))
			except Exception:
				return {}

			if not isinstance(raw, dict):
				return {}

			out: dict[str, str] = {}
			for cam, zone in raw.items():
				if isinstance(zone, dict):
					for nested_cam, nested_zone in zone.items():
						if nested_cam is None or nested_zone is None:
							continue
						out[str(nested_cam)] = str(nested_zone)
					continue
				if cam is None or zone is None:
					continue
				out[str(cam)] = str(zone)
			return out

		return {}

	def _point_in_polygon(self, x: float, y: float, polygon: list[tuple[float, float]]) -> bool:
		# Ray casting algorithm
		n = len(polygon)
		if n < 3:
			return False

		inside = False
		j = n - 1
		for i in range(n):
			xi, yi = polygon[i]
			xj, yj = polygon[j]
			intersects = ((yi > y) != (yj > y)) and (
				x < (xj - xi) * (y - yi) / ((yj - yi) if (yj - yi) != 0 else 1e-9) + xi
			)
			if intersects:
				inside = not inside
			j = i

		return inside
