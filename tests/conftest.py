from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class FakeResult:
    scalar_value: Any = None
    scalar_or_none: Any = None
    rows: list[Any] | None = None

    def scalar_one(self):
        return self.scalar_value

    def scalar_one_or_none(self):
        return self.scalar_or_none

    def fetchall(self):
        return list(self.rows or [])

    def fetchone(self):
        rows = self.rows or []
        return rows[0] if rows else None


class FakeAsyncSession:
    def __init__(self, results: list[FakeResult] | None = None, exception: Exception | None = None):
        self._results = list(results or [])
        self._exception = exception
        self.executed: list[tuple[str, dict[str, Any] | None]] = []
        self.committed = False
        self.rolled_back = False

    async def execute(self, statement, params=None):
        self.executed.append((str(statement), params))
        if self._exception is not None:
            raise self._exception
        if not self._results:
            return FakeResult()
        return self._results.pop(0)

    async def commit(self):
        self.committed = True

    async def rollback(self):
        self.rolled_back = True
