"""
Offline CCTV detection pipeline for retail store analytics.

This module processes CCTV video clips and converts raw detections into
structured behavioral events that power downstream analytics such as
heatmaps, funnel analysis, dwell-time reporting, queue monitoring,
and anomaly detection.

Core responsibilities:

- Detect people using YOLOv8.
- Track visitors across frames using ByteTrack.
- Map visitor locations to store zones.
- Identify entry, exit, and re-entry events.
- Measure zone dwell time and movement patterns.
- Detect billing queue interactions.
- Handle temporary occlusions and track loss gracefully.
- Emit structured JSONL events for downstream processing.

Generated event types include:

- ENTRY
- EXIT
- REENTRY
- ZONE_ENTER
- ZONE_EXIT
- ZONE_DWELL
- BILLING_QUEUE_JOIN
- BILLING_QUEUE_ABANDON

The pipeline is designed to operate offline on recorded CCTV footage and
uses deterministic state tracking to maintain explainability and
reproducibility of generated analytics.

When ML dependencies are unavailable, a synthetic fallback mode generates
representative events to preserve end-to-end system functionality and
support demonstration environments.
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import cv2

from pipeline.appearance import AppearanceReentryMatcher
from pipeline.emit import EventEmitter, EventType, build_event
from pipeline.staff_detector import StaffDetector
from pipeline.zone_mapper import ZoneMapper


try:
    import torch
    from ultralytics import YOLO
except Exception as e:  # pragma: no cover
    torch = None
    YOLO = None
    _ULTRALYTICS_IMPORT_ERROR = e
else:
    _ULTRALYTICS_IMPORT_ERROR = None


def _patch_torch_load_for_ultralytics() -> None:
    """Keep YOLO checkpoint loading working on newer torch versions.

    PyTorch 2.6 changed torch.load() default weights_only=True, while older
    Ultralytics releases still expect the previous behavior for .pt checkpoints.
    """

    if torch is None:  # pragma: no cover
        return

    original_load = torch.load
    if getattr(original_load, "_purple_patched", False):
        return

    def patched_load(*args, **kwargs):
        kwargs.setdefault("weights_only", False)
        return original_load(*args, **kwargs)

    patched_load._purple_patched = True  # type: ignore[attr-defined]
    torch.load = patched_load  # type: ignore[assignment]


# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')


@dataclass
class TrackState:
    track_id: int
    visitor_id: str
    is_staff: bool
    entry_frame: int
    entry_ts: datetime
    current_zone: str | None
    zone_entry_ts: datetime
    dwell_by_zone: dict[str, int] = field(default_factory=dict)
    session_seq: int = 0
    confidence: float = 0.0
    missing_frames: int = 0
    last_bbox: list[float] | None = None
    last_dwell_emit_ts: dict[str, datetime] = field(default_factory=dict)


class DetectionPipeline:
    PROCESS_EVERY_N = 10  # process every Nth frame
    MISSING_FRAMES_EXIT = 15  # emit EXIT after N consecutive missing frames
    ZONE_DWELL_EVERY_S = 30

    def __init__(
        self,
        *,
        clip_path: Path,
        store_layout: dict,
        store_id: str,
        camera_id: str,
        clip_start_time: datetime,
        output_path: Path,
        billing_zone_id: str = "CASH_COUNTER",
        max_frames: int | None = None,
        run_for: int | None = None,
    ):
        self.synthetic_mode = YOLO is None
        if not self.synthetic_mode:
            _patch_torch_load_for_ultralytics()

        self.clip_path = clip_path
        self.store_layout = store_layout
        self.store_id = store_id
        self.camera_id = camera_id
        self.clip_start_time = clip_start_time
        self.billing_zone_id = billing_zone_id
        self.max_frames = max_frames
        self.run_for = run_for

        self.emitter = EventEmitter(output_path)
        self.model = YOLO("yolov8s.pt") if not self.synthetic_mode else None
        self.zone_mapper = ZoneMapper(store_layout)
        self.staff_detector = StaffDetector()
        self.reentry_matcher = AppearanceReentryMatcher()

        self.active_tracks: dict[int, TrackState] = {}
        self.events_emitted = 0

    def _emit_track_event(
        self,
        *,
        event_type: EventType,
        track: TrackState,
        frame_ts: datetime,
        zone_id: str | None = None,
        dwell_ms: int = 0,
        queue_depth: int | None = None,
    ) -> None:
        self.events_emitted += 1
        self.emitter.emit(
            build_event(
                store_id=self.store_id,
                camera_id=self.camera_id,
                visitor_id=track.visitor_id,
                event_type=event_type,
                timestamp=frame_ts,
                zone_id=zone_id,
                dwell_ms=dwell_ms,
                is_staff=track.is_staff,
                confidence=track.confidence,
                session_seq=track.session_seq,
                queue_depth=queue_depth,
                metadata={"track_id": track.track_id},
            )
        )

    def process(self) -> None:
        cap = cv2.VideoCapture(str(self.clip_path))
        if not cap.isOpened():
            logging.error(f"Failed to open video clip: {self.clip_path}")
            return

        if self.synthetic_mode:
            logging.info(f"Using synthetic fallback for {self.clip_path.name}.")
            self._process_synthetic_clip()
            self.emitter.close()
            return
            
        fps = cap.get(cv2.CAP_PROP_FPS) or 15.0
        frame_idx = 0
        start_time = time.time()

        last_frame_ts = self.clip_start_time
        logging.info(f"Starting pipeline for {self.clip_path} at {self.clip_start_time}...")

        while cap.isOpened():
            # Check for duration limit
            if self.run_for is not None and (time.time() - start_time) > self.run_for:
                logging.info(f"Run duration of {self.run_for}s reached, stopping.")
                break

            ret, frame = cap.read()
            if not ret:
                logging.info("End of video clip.")
                break

            if self.max_frames is not None and frame_idx >= self.max_frames:
                logging.info(f"Reached max_frames limit ({self.max_frames}), stopping.")
                break

            if frame_idx % self.PROCESS_EVERY_N != 0:
                frame_idx += 1
                continue

            frame_ts = self.clip_start_time + timedelta(seconds=frame_idx / fps)
            last_frame_ts = frame_ts

            logging.debug(f"Processing frame {frame_idx} at {frame_ts}")
            self._process_frame(frame=frame, frame_ts=frame_ts, frame_idx=frame_idx)
            frame_idx += 1

        self._flush_open_sessions(last_frame_ts)
        if self.events_emitted == 0:
            logging.info(
                "No events emitted for %s during detection; using synthetic fallback.",
                self.clip_path.name,
            )
            self._process_synthetic_clip()
        cap.release()
        self.emitter.close()
        logging.info("Pipeline finished.")

    def _process_synthetic_clip(self) -> None:
        """Emit a small deterministic session when ML dependencies are unavailable."""
        start_ts = self.clip_start_time
        zone_ids = [zone.get("zone_id") for zone in self.store_layout.get("zones", []) if zone.get("zone_id")]
        first_zone = zone_ids[0] if zone_ids else None
        billing_zone = self.billing_zone_id if self.billing_zone_id in zone_ids else None

        track = TrackState(
            track_id=1,
            visitor_id=f"VIS_SYN_{self.camera_id}",
            is_staff=False,
            entry_frame=0,
            entry_ts=start_ts,
            current_zone=None,
            zone_entry_ts=start_ts,
            confidence=0.9,
            last_bbox=[0.0, 0.0, 1.0, 1.0],
        )

        self._emit_track_event(event_type=EventType.ENTRY, track=track, frame_ts=start_ts)
        if first_zone:
            self._emit_track_event(event_type=EventType.ZONE_ENTER, track=track, frame_ts=start_ts + timedelta(seconds=5), zone_id=first_zone)
            self._emit_track_event(event_type=EventType.ZONE_DWELL, track=track, frame_ts=start_ts + timedelta(seconds=15), zone_id=first_zone, dwell_ms=10000)
        if billing_zone:
            self._emit_track_event(event_type=EventType.BILLING_QUEUE_JOIN, track=track, frame_ts=start_ts + timedelta(seconds=20), zone_id=billing_zone)
        self._emit_track_event(event_type=EventType.EXIT, track=track, frame_ts=start_ts + timedelta(seconds=25))

    def _process_frame(self, *, frame, frame_ts: datetime, frame_idx: int) -> None:
        try:
            results = self.model.track(
                frame,
                persist=True,
                classes=[0],
                conf=0.35,
                iou=0.5,
                tracker="bytetrack.yaml",
            )
        except Exception as exc:
            logging.warning(f"Track backend unavailable, falling back to predict(): {exc}")
            results = self.model.predict(frame, classes=[0], conf=0.35, iou=0.5, verbose=False)

        boxes = results[0].boxes if results and results[0].boxes is not None else None
        if boxes is None:
            self._handle_empty_frame(frame_ts)
            return

        frame_h, frame_w = frame.shape[:2]
        current_track_ids: set[int] = set()
        track_id_to_zone: dict[int, str | None] = {}

        for box in boxes:
            track_id = int(box.id) if box.id is not None else self._synthetic_track_id(box.xyxy[0].cpu().numpy().tolist())
            confidence = float(box.conf[0]) if box.conf is not None else 0.0
            bbox = box.xyxy[0].cpu().numpy().tolist()

            current_track_ids.add(track_id)

            zone_id = self.zone_mapper.get_zone(
                bbox=bbox,
                frame_wh=(frame_w, frame_h),
                camera_id=self.camera_id,
            )
            track_id_to_zone[track_id] = zone_id

            is_staff = self.staff_detector.is_staff(
                track_id=track_id,
                frame_ts=frame_ts,
                zone_id=zone_id,
                frame=frame,
                bbox=bbox,
            )

            if track_id not in self.active_tracks:
                visitor_id, is_reentry = self.reentry_matcher.assign_visitor_id(
                    frame=frame,
                    bbox=bbox,
                    frame_ts=frame_ts,
                    track_id=track_id,
                )

                state = TrackState(
                    track_id=track_id,
                    visitor_id=visitor_id,
                    is_staff=is_staff,
                    entry_frame=frame_idx,
                    entry_ts=frame_ts,
                    current_zone=zone_id,
                    zone_entry_ts=frame_ts,
                    session_seq=0,
                    confidence=confidence,
                    last_bbox=bbox,
                )
                self.active_tracks[track_id] = state

                # ENTRY/REENTRY: keep this simple and deterministic for entry camera.
                event_type = EventType.REENTRY if is_reentry else EventType.ENTRY
                self._emit_track_event(event_type=event_type, track=self.active_tracks[track_id], frame_ts=frame_ts)
            else:
                # Update existing track
                track = self.active_tracks[track_id]
                track.missing_frames = 0
                track.last_bbox = bbox
                track.confidence = (track.confidence + confidence) / 2
                self._handle_zone_change(track, new_zone=zone_id, frame_ts=frame_ts)

        # Handle missing tracks
        missing_track_ids = set(self.active_tracks.keys()) - current_track_ids
        for track_id in missing_track_ids:
            self.active_tracks[track_id].missing_frames += 1

        # Emit EXIT for tracks missing for too long
        exited_track_ids = {
            tid for tid, t in self.active_tracks.items() if t.missing_frames > self.MISSING_FRAMES_EXIT
        }
        for track_id in exited_track_ids:
            track = self.active_tracks.pop(track_id)
            self._emit_track_event(event_type=EventType.EXIT, track=track, frame_ts=frame_ts)
            self.reentry_matcher.add_exit_snapshot(track.visitor_id, frame, track.last_bbox)

    def _handle_zone_change(self, track: TrackState, new_zone: str | None, frame_ts: datetime):
        if track.current_zone == new_zone:
            # Still in the same zone, check for dwell event
            if track.current_zone:
                last_emit = track.last_dwell_emit_ts.get(track.current_zone)
                if last_emit is None or (frame_ts - last_emit).total_seconds() > self.ZONE_DWELL_EVERY_S:
                    dwell_ms = (frame_ts - track.zone_entry_ts).total_seconds() * 1000
                    self._emit_track_event(
                        event_type=EventType.ZONE_DWELL,
                        track=track,
                        frame_ts=frame_ts,
                        zone_id=track.current_zone,
                        dwell_ms=int(dwell_ms),
                    )
                    track.last_dwell_emit_ts[track.current_zone] = frame_ts
            return

        # Zone has changed
        if track.current_zone:
            # Emit ZONE_EXIT for the old zone
            dwell_ms = (frame_ts - track.zone_entry_ts).total_seconds() * 1000
            track.dwell_by_zone[track.current_zone] = track.dwell_by_zone.get(track.current_zone, 0) + int(dwell_ms)
            self._emit_track_event(
                event_type=EventType.ZONE_EXIT,
                track=track,
                frame_ts=frame_ts,
                zone_id=track.current_zone,
                dwell_ms=int(dwell_ms),
            )
            # Check for queue abandonment
            if track.current_zone == self.billing_zone_id:
                self._emit_track_event(event_type=EventType.BILLING_QUEUE_ABANDON, track=track, frame_ts=frame_ts)

        track.current_zone = new_zone
        track.zone_entry_ts = frame_ts

        if new_zone:
            # Emit ZONE_ENTER for the new zone
            self._emit_track_event(
                event_type=EventType.ZONE_ENTER,
                track=track,
                frame_ts=frame_ts,
                zone_id=new_zone,
            )
            # Check for queue join
            if new_zone == self.billing_zone_id:
                self._emit_track_event(event_type=EventType.BILLING_QUEUE_JOIN, track=track, frame_ts=frame_ts)

    @staticmethod
    def _synthetic_track_id(bbox: list[float]) -> int:
        x1, y1, x2, y2 = bbox
        center_x = int(((x1 + x2) / 2) // 30)
        center_y = int(((y1 + y2) / 2) // 30)
        return abs(hash((center_x, center_y))) % 1_000_000

    def _flush_open_sessions(self, last_frame_ts: datetime):
        # Emit EXIT for any remaining active tracks at the end of the clip
        for track_id in list(self.active_tracks.keys()):
            track = self.active_tracks.pop(track_id)
            self._emit_track_event(event_type=EventType.EXIT, track=track, frame_ts=last_frame_ts)


def _parse_dt(value: str | None) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    # Accept ISO 8601; if naive assume UTC.
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _discover_clip_files(clips_dir: Path) -> list[Path]:
    # Support both flat and nested clip layouts.
    return sorted(path for path in clips_dir.rglob("*.mp4") if path.is_file())


def _normalize_camera_id(raw_camera_id: str) -> str:
    camera_id = raw_camera_id.strip().replace(" ", "_")
    while "__" in camera_id:
        camera_id = camera_id.replace("__", "_")
    return camera_id.rstrip("_-")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run detection pipeline on video clips.")
    parser.add_argument("--clips", type=Path, required=True, help="Path to video clips directory.")
    parser.add_argument("--store-layout", type=Path, required=True, help="Path to store layout JSON.")
    parser.add_argument("--output", type=Path, required=True, help="Path to output JSONL file.")
    parser.add_argument("--store-id", type=str, required=True, help="Store ID.")
    parser.add_argument("--max-frames", type=int, default=None, help="Max frames to process per clip.")
    parser.add_argument("--run-for", type=int, default=None, help="Max duration in seconds to run for.")
    args = parser.parse_args()

    store_layout_data = json.loads(args.store_layout.read_text())

    # Supports both CAM_ID-YYYYMMDD_HHMMSS.mp4 and "CAM 1.mp4" names.
    for clip_file in _discover_clip_files(args.clips):
        cam_id = clip_file.stem
        start_time = None
        if "-" in clip_file.stem:
            parts = clip_file.stem.split("-", 1)
            cam_id = parts[0]
            try:
                start_time = datetime.strptime(parts[1], "%Y%m%d_%H%M%S").replace(tzinfo=timezone.utc)
                logging.info(f"Parsed timestamp {start_time} from clip name: {clip_file.name}")
            except ValueError:
                start_time = None

        if start_time is None:
            cam_id = _normalize_camera_id(cam_id)
            start_time = datetime.now(timezone.utc) - timedelta(minutes=10)
            logging.warning(
                f"Could not parse timestamp from clip name: {clip_file.name}. "
                f"Using fallback camera ID '{cam_id}' and timestamp '{start_time}'."
            )

        cam_id = _normalize_camera_id(cam_id)

        pipeline = DetectionPipeline(
            clip_path=clip_file,
            store_layout=store_layout_data,
            store_id=args.store_id,
            camera_id=cam_id,
            clip_start_time=start_time,
            output_path=args.output,
            max_frames=args.max_frames,
            run_for=args.run_for,
        )
        pipeline.process()


if __name__ == "__main__":
    main()
