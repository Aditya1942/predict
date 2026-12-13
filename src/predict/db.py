"""db: the one Postgres database (Supabase) behind the Prediction History, Upcoming Matches and Paper Betting.

Schema lives in `supabase/migrations/`, never created at runtime. Every connection runs in UTC, so timestamps come
back as UTC-aware datetimes. Thread-safe: a small pool, one connection per `with db.connect()`.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache
from pathlib import Path

import psycopg
from psycopg_pool import ConnectionPool

MIGRATIONS = Path(__file__).resolve().parents[2] / "supabase" / "migrations"


def _configure(conn: psycopg.Connection) -> None:
    conn.execute("SET TIME ZONE 'UTC'")
    conn.commit()


class Database:
    def __init__(self, url: str, *, max_size: int = 4) -> None:
        # one plain attempt first: a wrong password fails here, once, instead of the pool retrying it in the
        # background (Supabase's pooler blocks a client after repeated authentication failures)
        try:
            psycopg.connect(url, connect_timeout=15).close()
        except psycopg.OperationalError as exc:
            from predict.errors import Stop

            raise Stop(f"can't reach the database (DATABASE_URL): {str(exc).strip().splitlines()[-1]}") from exc
        self._pool = ConnectionPool(
            url, min_size=1, max_size=max_size, configure=_configure, open=True, kwargs={"autocommit": False}
        )

    @contextmanager
    def connect(self) -> Iterator[psycopg.Connection]:
        """One transaction: committed when the block ends, rolled back if it raises."""
        with self._pool.connection() as conn:
            yield conn

    def close(self) -> None:
        self._pool.close()


@cache
def shared_database() -> Database:
    """The process's one Database, named by DATABASE_URL (a Stop when it is unset); its pool is shared by every
    store and every `build`."""
    from predict.config import load_database_url

    return Database(load_database_url())
