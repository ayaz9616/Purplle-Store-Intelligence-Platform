"""Admin and reviewer support endpoints.

Provides:
- Debug APIs for inspecting recent events and pipeline state.
- Demo data seeding for dashboard demonstrations.
- Background pipeline execution with progress tracking.
- Task status and log retrieval endpoints.

These utilities are intended for evaluation, testing, and reviewer
visibility rather than core production analytics workflows.
"""

from __future__ import annotations

import json
import logging
import subprocess
import uuid
import time
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import count_low_confidence_events, fetch_recent_events
from app.db import get_db_session
from app.ingestion import ingest_events
from app.models import EventMetadata, EventType, IngestRequest, IngestResponse, StoreEvent


# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

router = APIRouter(prefix="/admin", tags=["admin"])

# In-memory task store
tasks = {}


def _resolve_sample_events_path() -> Path | None:
    candidates = [
        Path("data/sample_eventsbe42122.jsonl"),
        Path("/app/data/sample_eventsbe42122.jsonl"),
        Path("data/sample_events.jsonl"),
        Path("/app/data/sample_events.jsonl"),
    ]
    for path in candidates:
        if path.exists():
            return path
    return None

class TaskStatus(BaseModel):
    status: Literal["pending", "running", "completed", "failed"] = "pending"
    message: str = ""
    stage: str | None = None
    progress_pct: int | None = None
    eta_seconds: int | None = None
    result: dict | None = None
    log_file: Path | None = None


def _update_task(
    task_id: str,
    *,
    status: Literal["pending", "running", "completed", "failed"] | None = None,
    message: str | None = None,
    stage: str | None = None,
    progress_pct: int | None = None,
    eta_seconds: int | None = None,
) -> None:
    task = tasks.setdefault(task_id, TaskStatus().model_dump())
    if status is not None:
        task["status"] = status
    if message is not None:
        task["message"] = message
    if stage is not None:
        task["stage"] = stage
    if progress_pct is not None:
        task["progress_pct"] = progress_pct
    if eta_seconds is not None:
        task["eta_seconds"] = eta_seconds


def _latest_pipeline_run() -> dict | None:
    if not tasks:
        return None

    latest_task_id = next(reversed(tasks))
    latest_task = tasks.get(latest_task_id, {})
    result = latest_task.get("result") or {}
    return {
        "task_id": latest_task_id,
        "status": latest_task.get("status", "pending"),
        "message": latest_task.get("message", ""),
        "stage": latest_task.get("stage"),
        "progress_pct": latest_task.get("progress_pct"),
        "eta_seconds": latest_task.get("eta_seconds"),
        "events_generated": result.get("events_generated"),
        "source": result.get("source", "CCTV Processing"),
        "output_artifact": result.get("output_artifact"),
        "elapsed_seconds": result.get("elapsed_seconds"),
        "events_per_second": result.get("events_per_second"),
    }


@router.get("/debug")
async def admin_debug(
    store_id: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db_session),
) -> dict:
    try:
        recent_events = await fetch_recent_events(db, store_id=store_id, limit=50)
        low_confidence_count = await count_low_confidence_events(db, store_id=store_id)
        return {
            "store_id": store_id,
            "recent_events": recent_events,
            "low_confidence_count": low_confidence_count,
            "latest_pipeline_run": _latest_pipeline_run(),
            "event_validation_errors": [],
            "artifacts": {
                "debug_video_path": "artifacts/debug_video.mp4",
                "events_jsonl_path": "data/events.jsonl",
            },
        }
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail={"error": "ADMIN_DEBUG_FAILED", "message": str(exc)},
        ) from exc


def run_pipeline_and_ingest(task_id: str, run_for: int | None = None):
    """Helper to run detection pipeline and ingest results, with status updates."""
    project_root = Path(__file__).parent.parent
    log_dir = project_root / "logs"
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / f"task-{task_id}.log"
    run_started_at = time.monotonic()

    _update_task(
        task_id,
        status="running",
        message="Preparing video clips and analytics workspace...",
        stage="Preparing inputs",
        progress_pct=5,
        eta_seconds=run_for or 120,
    )
    tasks[task_id]["log_file"] = log_file

    with open(log_file, "w") as f:
        f.write(f"Task {task_id} started at {datetime.now(timezone.utc).isoformat()}\n")
        f.write(f"Run duration limit: {run_for} seconds\n")

        try:
            # Define paths relative to the project root
            clips_path = project_root / "data" / "clips"
            layout_path = project_root / "data" / "store_layout.json"
            artifacts_dir = project_root / "artifacts"
            artifacts_dir.mkdir(exist_ok=True)

            output_path = artifacts_dir / "events.jsonl"
            store_id = "ST1008"

            f.write("Building pipeline command...\n")
            command = [
                "python",
                "-m",
                "pipeline.detect",
                "--clips", str(clips_path),
                "--store-layout", str(layout_path),
                "--output", str(output_path),
                "--store-id", store_id,
            ]
            if run_for:
                command.extend(["--run-for", str(run_for)])

            f.write(f"Command: {' '.join(command)}\n")

            # Clear previous events file so the artifact reflects the latest pipeline run.
            if output_path.exists():
                output_path.unlink()
                f.write(f"Removed existing output file: {output_path}\n")

            # Run the detection pipeline
            _update_task(
                task_id,
                message="Processing CCTV clips and mapping visitor movement...",
                stage="Analyzing camera feeds",
                progress_pct=30,
                eta_seconds=max(15, run_for // 2) if run_for else 90,
            )
            f.write("Running detection pipeline...\n")
            process = subprocess.run(
                command,
                check=True,
                cwd=project_root,
                capture_output=True,
                text=True,
            )
            f.write("--- Pipeline STDOUT ---\n")
            f.write(process.stdout)
            f.write("--- Pipeline STDERR ---\n")
            f.write(process.stderr)
            f.write("--- End Pipeline Output ---\n")
            f.write("Pipeline completed successfully.\n")

            # Ingest the newly generated events
            _update_task(
                task_id,
                message="Building journeys, funnel, heatmap, and anomaly dataset...",
                stage="Generating analytics",
                progress_pct=72,
                eta_seconds=12,
            )
            f.write("Ingesting events...\n")
            ingest_command = [
                "python",
                "scripts/ingest_events.py",
                "--file", str(output_path),
            ]
            ingest_process = subprocess.run(
                ingest_command,
                check=True,
                cwd=project_root,
                capture_output=True,
                text=True,
            )
            f.write("--- Ingestion STDOUT ---\n")
            f.write(ingest_process.stdout)
            f.write("--- Ingestion STDERR ---\n")
            f.write(ingest_process.stderr)
            f.write("--- End Ingestion Output ---\n")
            f.write("Ingestion completed.\n")

            events_generated = 0
            if output_path.exists():
                with output_path.open("r", encoding="utf-8") as events_file:
                    events_generated = sum(1 for line in events_file if line.strip())

            elapsed_seconds = max(0.001, time.monotonic() - run_started_at)
            events_per_second = round(events_generated / elapsed_seconds, 2)

            _update_task(
                task_id,
                status="completed",
                message=f"Pipeline run finished successfully. {events_generated} events generated and analytics refreshed.",
                stage="Completed",
                progress_pct=100,
                eta_seconds=0,
            )
            tasks[task_id]["result"] = {
                "events_generated": events_generated,
                "source": "CCTV Processing",
                "output_artifact": str(output_path),
                "elapsed_seconds": round(elapsed_seconds, 2),
                "events_per_second": events_per_second,
            }
            f.write("Task marked as completed.\n")

        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            error_message = f"Pipeline execution failed: {e}"
            stderr = e.stderr if isinstance(e, subprocess.CalledProcessError) else "N/A"
            f.write(f"ERROR: {error_message}\n")
            f.write(f"STDERR: {stderr}\n")
            _update_task(task_id, status="failed", message=error_message, stage="Failed", progress_pct=100, eta_seconds=0)
            tasks[task_id]["result"] = {
                "events_generated": 0,
                "source": "CCTV Processing",
                "output_artifact": str(output_path) if 'output_path' in locals() else None,
                "elapsed_seconds": round(max(0.001, time.monotonic() - run_started_at), 2),
                "events_per_second": 0.0,
            }
        except Exception as e:
            error_message = f"An unexpected error occurred: {e}"
            f.write(f"CRITICAL ERROR: {error_message}\n")
            _update_task(task_id, status="failed", message=error_message, stage="Failed", progress_pct=100, eta_seconds=0)
            tasks[task_id]["result"] = {
                "events_generated": 0,
                "source": "CCTV Processing",
                "output_artifact": str(output_path) if 'output_path' in locals() else None,
                "elapsed_seconds": round(max(0.001, time.monotonic() - run_started_at), 2),
                "events_per_second": 0.0,
            }


@router.post("/run-pipeline/quick")
async def run_quick_demo(background_tasks: BackgroundTasks, db: AsyncSession = Depends(get_db_session)):
    """Triggers a quick run of the pipeline (30s)."""
    await db.execute(text("TRUNCATE TABLE events, visitor_sessions, pos_transactions RESTART IDENTITY"))
    await db.commit()

    task_id = str(uuid.uuid4())
    tasks[task_id] = TaskStatus(status="pending", message="Quick pipeline run initiated.").model_dump()
    background_tasks.add_task(run_pipeline_and_ingest, task_id=task_id, run_for=30)
    return {"message": "Quick pipeline run initiated.", "task_id": task_id}


@router.post("/run-pipeline/full")
async def run_full_demo(background_tasks: BackgroundTasks, db: AsyncSession = Depends(get_db_session)):
    """Triggers a full run of the pipeline on all video data."""
    await db.execute(text("TRUNCATE TABLE events, visitor_sessions, pos_transactions RESTART IDENTITY"))
    await db.commit()

    task_id = str(uuid.uuid4())
    tasks[task_id] = TaskStatus(status="pending", message="Full pipeline run initiated.").model_dump()
    background_tasks.add_task(run_pipeline_and_ingest, task_id=task_id, run_for=None)
    return {"message": "Full pipeline run started.", "task_id": task_id}


@router.get("/task-status/{task_id}", response_model=TaskStatus)
async def get_task_status(task_id: str):
    """Retrieves the status of a background task."""
    task = tasks.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.get("/task-log/{task_id}")
async def get_task_log(task_id: str):
    """Retrieves the log file for a background task."""
    task = tasks.get(task_id)
    if not task or not task.get("log_file"):
        raise HTTPException(status_code=404, detail="Log file not found for this task")
    
    log_file_path = Path(task["log_file"])
    if not log_file_path.is_file():
        raise HTTPException(status_code=404, detail="Log file does not exist.")

    return FileResponse(log_file_path, media_type="text/plain", filename=log_file_path.name)


def _demo_event(
    *,
    store_id: str,
    camera_id: str,
    visitor_id: str,
    event_type: EventType,
    timestamp: datetime,
    zone_id: str | None = None,
    dwell_ms: int = 0,
    confidence: float = 0.9,
    queue_depth: int | None = None,
) -> StoreEvent:
    metadata = EventMetadata(
        queue_depth=queue_depth,
        sku_zone=zone_id,
    )
    event_key = f"{store_id}:{camera_id}:{visitor_id}:{event_type.value}:{timestamp.isoformat()}:{zone_id or 'NA'}"
    return StoreEvent(
        # StoreEvent.event_id is UUID4; uuid5() produces UUID v5 and fails validation.
        event_id=uuid.uuid4(),
        store_id=store_id,
        camera_id=camera_id,
        visitor_id=visitor_id,
        event_type=event_type,
        timestamp=timestamp,
        zone_id=zone_id,
        dwell_ms=dwell_ms,
        is_staff=False,
        confidence=confidence,
        metadata=metadata,
    )


def _extend_story(events: list[StoreEvent], additions: Iterable[StoreEvent]) -> None:
    events.extend(additions)


def _build_demo_story_events(store_id: str = "ST1008") -> list[StoreEvent]:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    story: list[StoreEvent] = []

    visitor_paths = [
        ("VIS-001", 82, [("ENTRANCE_A", 0, 0), ("MAKEUP", 4, 52000), ("HAIRCARE", 11, 86000), ("CASH_COUNTER", 20, 64000)], True, False, 0.96),
        ("VIS-002", 76, [("ENTRANCE_A", 0, 0), ("SKINCARE", 5, 47000), ("FRAGRANCE", 12, 53000), ("CASH_COUNTER", 19, 58000)], True, False, 0.91),
        ("VIS-003", 69, [("ENTRANCE_B", 0, 0), ("HAIRCARE", 6, 78000), ("FOH_WAIT", 17, 42000)], False, True, 0.88),
        ("VIS-004", 61, [("ENTRANCE_A", 0, 0), ("MAKEUP", 5, 66000), ("TRYON_1", 13, 72000), ("CASH_COUNTER", 22, 46000)], True, False, 0.86),
        ("VIS-005", 54, [("ENTRANCE_B", 0, 0), ("SKINCARE", 6, 39000), ("FOH_WAIT", 16, 33000)], False, False, 0.83),
        ("VIS-006", 47, [("ENTRANCE_A", 0, 0), ("FRAGRANCE", 5, 44000), ("MAKEUP", 13, 51000), ("CASH_COUNTER", 21, 50000)], True, False, 0.79),
        ("VIS-007", 38, [("ENTRANCE_B", 0, 0), ("HAIRCARE", 7, 98000), ("FOH_WAIT", 18, 45000)], False, False, 0.71),
        ("VIS-008", 31, [("ENTRANCE_A", 0, 0), ("MAKEUP", 6, 54000), ("TRYON_2", 14, 62000)], False, False, 0.77),
        ("VIS-009", 22, [("ENTRANCE_A", 0, 0), ("SKINCARE", 5, 35000), ("CASH_COUNTER", 16, 41000)], True, False, 0.67),
        ("VIS-010", 12, [("ENTRANCE_B", 0, 0), ("HAIRCARE", 5, 113000), ("FOH_WAIT", 12, 38000)], False, False, 0.62),
    ]

    for visitor_id, minutes_ago, path, converted, abandoned_queue, confidence in visitor_paths:
        entry_time = now - timedelta(minutes=minutes_ago)
        entrance_zone, _, _ = path[0]
        camera_for_zone = {
            "ENTRANCE_A": "CAM_1",
            "ENTRANCE_B": "CAM_2",
            "MAKEUP": "CAM_5",
            "HAIRCARE": "CAM_5",
            "SKINCARE": "CAM_4",
            "FRAGRANCE": "CAM_4",
            "TRYON_1": "CAM_2",
            "TRYON_2": "CAM_2",
            "FOH_WAIT": "CAM_1",
            "CASH_COUNTER": "CAM_3",
        }

        _extend_story(
            story,
            [
                _demo_event(
                    store_id=store_id,
                    camera_id=camera_for_zone[entrance_zone],
                    visitor_id=visitor_id,
                    event_type=EventType.ENTRY,
                    timestamp=entry_time,
                    zone_id=entrance_zone,
                    confidence=min(0.99, confidence + 0.03),
                )
            ],
        )

        for zone_id, minute_offset, dwell_ms in path[1:]:
            zone_time = entry_time + timedelta(minutes=minute_offset)
            _extend_story(
                story,
                [
                    _demo_event(
                        store_id=store_id,
                        camera_id=camera_for_zone[zone_id],
                        visitor_id=visitor_id,
                        event_type=EventType.ZONE_ENTER,
                        timestamp=zone_time,
                        zone_id=zone_id,
                        confidence=confidence,
                    ),
                    _demo_event(
                        store_id=store_id,
                        camera_id=camera_for_zone[zone_id],
                        visitor_id=visitor_id,
                        event_type=EventType.ZONE_DWELL,
                        timestamp=zone_time + timedelta(seconds=45),
                        zone_id=zone_id,
                        dwell_ms=dwell_ms,
                        confidence=max(0.58, confidence - 0.02),
                    ),
                ],
            )

            if zone_id == "CASH_COUNTER":
                _extend_story(
                    story,
                    [
                        _demo_event(
                            store_id=store_id,
                            camera_id="CAM_3",
                            visitor_id=visitor_id,
                            event_type=EventType.BILLING_QUEUE_JOIN,
                            timestamp=zone_time + timedelta(seconds=15),
                            zone_id=zone_id,
                            confidence=confidence,
                            queue_depth=3 if entry_time < now - timedelta(minutes=15) else 5,
                        )
                    ],
                )
                if abandoned_queue:
                    _extend_story(
                        story,
                        [
                            _demo_event(
                                store_id=store_id,
                                camera_id="CAM_3",
                                visitor_id=visitor_id,
                                event_type=EventType.BILLING_QUEUE_ABANDON,
                                timestamp=zone_time + timedelta(minutes=3),
                                zone_id=zone_id,
                                confidence=max(0.58, confidence - 0.05),
                            )
                        ],
                    )

        exit_time = entry_time + timedelta(minutes=path[-1][1] + 6)
        _extend_story(
            story,
            [
                _demo_event(
                    store_id=store_id,
                    camera_id="CAM_3" if converted else camera_for_zone[path[-1][0]],
                    visitor_id=visitor_id,
                    event_type=EventType.EXIT,
                    timestamp=exit_time,
                    zone_id=path[-1][0],
                    confidence=max(0.55, confidence - 0.04),
                )
            ],
        )

    # Two active shoppers keep the live queue and freshness metrics believable.
    live_entry = now - timedelta(minutes=4)
    _extend_story(
        story,
        [
            _demo_event(store_id=store_id, camera_id="CAM_1", visitor_id="VIS-011", event_type=EventType.ENTRY, timestamp=live_entry, zone_id="ENTRANCE_A", confidence=0.84),
            _demo_event(store_id=store_id, camera_id="CAM_5", visitor_id="VIS-011", event_type=EventType.ZONE_ENTER, timestamp=live_entry + timedelta(minutes=1), zone_id="MAKEUP", confidence=0.82),
            _demo_event(store_id=store_id, camera_id="CAM_5", visitor_id="VIS-011", event_type=EventType.ZONE_DWELL, timestamp=live_entry + timedelta(minutes=2), zone_id="MAKEUP", dwell_ms=92000, confidence=0.8),
            _demo_event(store_id=store_id, camera_id="CAM_1", visitor_id="VIS-012", event_type=EventType.ENTRY, timestamp=now - timedelta(minutes=3), zone_id="ENTRANCE_B", confidence=0.74),
            _demo_event(store_id=store_id, camera_id="CAM_3", visitor_id="VIS-012", event_type=EventType.ZONE_ENTER, timestamp=now - timedelta(minutes=2), zone_id="CASH_COUNTER", confidence=0.69),
            _demo_event(store_id=store_id, camera_id="CAM_3", visitor_id="VIS-012", event_type=EventType.BILLING_QUEUE_JOIN, timestamp=now - timedelta(seconds=80), zone_id="CASH_COUNTER", confidence=0.67, queue_depth=4),
        ],
    )

    return sorted(story, key=lambda event: event.timestamp)


async def _apply_demo_conversions(db: AsyncSession, store_id: str, converted_visitors: list[str]) -> None:
    for index, visitor_id in enumerate(converted_visitors, start=1):
        transaction_id = f"DEMO-TXN-{index:03d}"
        await db.execute(
            text(
                """
                UPDATE visitor_sessions
                SET is_converted = TRUE,
                    conversion_ts = COALESCE(conversion_ts, exit_ts, NOW())
                WHERE id = (
                    SELECT id
                    FROM visitor_sessions
                    WHERE store_id = :store_id
                      AND visitor_id = :visitor_id
                      AND is_staff = FALSE
                    ORDER BY entry_ts DESC
                    LIMIT 1
                )
                """
            ),
            {"store_id": store_id, "visitor_id": visitor_id},
        )
        await db.execute(
            text(
                """
                INSERT INTO pos_transactions (
                    store_id, transaction_id, timestamp, basket_value,
                    order_date, brand_name, dep_name, sub_category, correlated_session_id
                )
                VALUES (
                    :store_id,
                    :transaction_id,
                    NOW() - (:index * INTERVAL '3 minutes'),
                    :basket_value,
                    CURRENT_DATE,
                    :brand_name,
                    :dep_name,
                    :sub_category,
                    (
                        SELECT session_id
                        FROM visitor_sessions
                        WHERE store_id = :store_id
                          AND visitor_id = :visitor_id
                        ORDER BY entry_ts DESC
                        LIMIT 1
                    )
                )
                ON CONFLICT (transaction_id) DO NOTHING
                """
            ),
            {
                "store_id": store_id,
                "transaction_id": transaction_id,
                "index": index,
                "basket_value": 799 + index * 125,
                "brand_name": "Lakme" if index % 2 else "Maybelline",
                "dep_name": "makeup" if index % 2 else "haircare",
                "sub_category": "lipstick" if index % 2 else "serum",
                "visitor_id": visitor_id,
            },
        )


async def _seed_from_sample_file(db: AsyncSession):
    """Helper to seed database from the sample events file, anchoring timestamps to now."""
    # Clear existing data first
    await db.execute(text("TRUNCATE TABLE events, visitor_sessions, pos_transactions RESTART IDENTITY"))
    await db.commit()

    # Ingest from sample file
    sample_path = _resolve_sample_events_path()
    if sample_path is None:
        raise FileNotFoundError("sample_events file not found")

    events_data = [json.loads(line) for line in sample_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    # Anchor event timestamps to the present time for demo purposes
    now = datetime.now(timezone.utc)
    if events_data:
        last_ts_str = max(e["timestamp"] for e in events_data)
        last_ts = datetime.fromisoformat(last_ts_str.replace("Z", "+00:00"))
        offset = now - last_ts
        for e in events_data:
            original_ts = datetime.fromisoformat(e["timestamp"].replace("Z", "+00:00"))
            e["timestamp"] = (original_ts + offset).isoformat()

    ingest_payload = IngestRequest(events=[StoreEvent.model_validate(e) for e in events_data])
    
    # Directly call the ingestion logic
    return await ingest_events(payload=ingest_payload, db=db)


async def _seed_demo_story(db: AsyncSession, store_id: str = "ST1008") -> IngestResponse:
    await db.execute(text("TRUNCATE TABLE events, visitor_sessions, pos_transactions RESTART IDENTITY"))
    await db.commit()

    events = _build_demo_story_events(store_id=store_id)
    response = await ingest_events(IngestRequest(events=events), db=db)
    await _apply_demo_conversions(db, store_id, ["VIS-001", "VIS-002", "VIS-004", "VIS-006", "VIS-009"])
    await db.commit()
    return response


@router.post("/seed-database", response_model=IngestResponse)
async def seed_database(db: AsyncSession = Depends(get_db_session)):
    """Seeds the database with a deterministic demo story."""
    try:
        ingest_response = await _seed_demo_story(db)
        return ingest_response
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail={"error": "SEEDING_FAILED", "message": str(e)},
        )


@router.post("/seed-demo", response_model=IngestResponse)
async def seed_demo_events(
    db: AsyncSession = Depends(get_db_session),
) -> IngestResponse:
    try:
        return await _seed_demo_story(db)
    except Exception as e:
        raise HTTPException(status_code=500, detail={"error": "DEMO_SEED_FAILED", "message": str(e)}) from e


def _shift_events_to_today(events: list[StoreEvent]) -> list[StoreEvent]:
    if not events:
        return []

    events_sorted = sorted(events, key=lambda item: item.timestamp)
    base_ts = events_sorted[0].timestamp
    now = datetime.now(timezone.utc).replace(microsecond=0)

    shifted: list[StoreEvent] = []
    for event in events_sorted:
        shifted_ts = now + (event.timestamp - base_ts)
        shifted.append(event.model_copy(update={"timestamp": shifted_ts}))
    return shifted
