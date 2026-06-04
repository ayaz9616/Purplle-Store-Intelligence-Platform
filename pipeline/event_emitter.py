"""
Compatibility layer for event emission utilities.

This module re-exports the canonical event schema and emission
implementations from the primary event processing package.

The compatibility layer allows legacy imports and existing pipeline
components to reference event utilities through a stable interface
while keeping the core implementation centralized in `pipeline.emit`.

Re-exported components:

- EventEmitter: JSONL event writer
- EventType: Supported behavioral event definitions
- build_event: Standardized event construction helper
"""

from pipeline.emit import EventEmitter, EventType, build_event

__all__ = ["EventEmitter", "EventType", "build_event"]
