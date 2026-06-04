"""Lightweight in-memory event bus.

Provides event publishing, subscription, and recent-event buffering
for real-time dashboard updates, streaming endpoints, and debugging
utilities within a single application instance.
"""

from __future__ import annotations

import asyncio
from collections import deque
from typing import Any


class EventBus:
    def __init__(self, max_recent: int = 200, queue_size: int = 200):
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()
        self._recent: deque[dict[str, Any]] = deque(maxlen=max_recent)
        self._queue_size = queue_size

    def publish(self, event: dict[str, Any]) -> None:
        self._recent.append(event)
        dead: list[asyncio.Queue[dict[str, Any]]] = []
        for queue in self._subscribers:
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                dead.append(queue)
        for queue in dead:
            self._subscribers.discard(queue)

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=self._queue_size)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        self._subscribers.discard(queue)

    def recent_events(self, *, store_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        events = list(self._recent)
        if store_id:
            events = [event for event in events if event.get("store_id") == store_id]
        return events[-limit:]


event_bus = EventBus()
