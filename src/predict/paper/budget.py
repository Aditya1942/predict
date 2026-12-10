"""Budget: how many API-Football calls the UTC day still has, by priority.

One row in `api_calls` is one call. `try_spend` records the row only when the calls left
afterwards still cover the reserves of every higher priority (see `params`). A response
whose `errors.requests` says the plan's own cap is already hit marks the day exhausted,
so later priorities stop even if our row count is short of the limit.
"""

import sqlite3
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path

from predict.paper.params import DAILY_LIMIT, PRIORITIES, RESERVES

# Not a real call: present on a day the API itself refused with errors.requests.
_EXHAUSTED = "errors.requests"


def _held_for_higher(priority: str) -> int:
    index = PRIORITIES.index(priority)
    return sum(RESERVES.get(name, 0) for name in PRIORITIES[:index])


class Budget:
    def __init__(self, db_path: Path, now: Callable[[], datetime], limit: int = DAILY_LIMIT) -> None:
        location = str(db_path)
        if location != ":memory:":
            Path(location).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(location)
        self._now = now
        self._limit = limit
        with self._conn:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS api_calls"
                " (day TEXT NOT NULL, endpoint TEXT NOT NULL, priority TEXT NOT NULL, at TEXT NOT NULL)"
            )

    def try_spend(self, priority: str, endpoint: str, calls: int = 1) -> bool:
        """Record `calls` against `endpoint` when this priority may still spend. False leaves the table unchanged."""
        if calls < 1:
            raise ValueError(f"calls must be at least 1, got {calls}")
        if not self.can_spend(priority, calls):
            return False
        day = self._today().isoformat()
        at = self._now().astimezone(UTC).isoformat()
        with self._conn:
            self._conn.executemany(
                "INSERT INTO api_calls (day, endpoint, priority, at) VALUES (?, ?, ?, ?)",
                [(day, endpoint, priority, at)] * calls,
            )
        return True

    def can_spend(self, priority: str, calls: int = 1) -> bool:
        """True when recording `calls` would still leave every higher priority's reserve for the rest of the day."""
        if priority not in PRIORITIES:
            raise ValueError(f"unknown priority {priority!r}")
        if calls < 1:
            raise ValueError(f"calls must be at least 1, got {calls}")
        return self._limit - self.used(self._today()) - calls >= _held_for_higher(priority)

    def used(self, day: date) -> int:
        rows = self._conn.execute("SELECT endpoint FROM api_calls WHERE day = ?", (day.isoformat(),)).fetchall()
        if any(row[0] == _EXHAUSTED for row in rows):
            return self._limit
        return len(rows)

    def note_requests_error(self) -> None:
        """The API answered `errors.requests`: the day is used up, whatever our own count says."""
        if self.used(self._today()) >= self._limit:
            return
        day = self._today().isoformat()
        at = self._now().astimezone(UTC).isoformat()
        with self._conn:
            self._conn.execute(
                "INSERT INTO api_calls (day, endpoint, priority, at) VALUES (?, ?, ?, ?)",
                (day, _EXHAUSTED, "live", at),
            )

    def _today(self) -> date:
        return self._now().astimezone(UTC).date()
