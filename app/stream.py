"""
Real-time event streaming endpoint.

Provides an optional Server-Sent Events (SSE) stream for
live dashboard updates, event monitoring, and debugging
without requiring external messaging infrastructure.
"""

from __future__ import annotations

import asyncio
import json
from typing import AsyncIterator

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from app.event_bus import event_bus


router = APIRouter(prefix="/events", tags=["stream"])


async def _event_generator(store_id: str | None) -> AsyncIterator[str]:
    queue = event_bus.subscribe()
    try:
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=15)
            except asyncio.TimeoutError:
                yield ": keep-alive\n\n"
                continue
            if store_id and event.get("store_id") != store_id:
                continue
            yield f"data: {json.dumps(event)}\n\n"
    finally:
        event_bus.unsubscribe(queue)


@router.get("/stream")
async def event_stream(store_id: str | None = Query(default=None)) -> StreamingResponse:
    return StreamingResponse(_event_generator(store_id), media_type="text/event-stream")
