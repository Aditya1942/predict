import os
import shutil
import socket
import subprocess
import tempfile
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest

from predict.db import MIGRATIONS, Database


@pytest.fixture(autouse=True)
def _no_network(request, monkeypatch):
    """pytest never touches the network, except tests marked `live` (run with `pytest -m live`)."""
    if request.node.get_closest_marker("live"):
        return

    def refuse(*args, **kwargs):
        raise RuntimeError("network access in a non-live test")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


# --- Postgres -----------------------------------------------------------------------------------------------------
# A throwaway cluster per test session (initdb into a temp dir, Unix socket only, no TCP), the Supabase migrations
# applied once, every table emptied before each test. PREDICT_TEST_DATABASE_URL points at an existing empty database
# instead. Needs Postgres 17 binaries: `brew install postgresql@17`.

_PG_BINS = (os.environ.get("PG_BINDIR"), "/opt/homebrew/opt/postgresql@17/bin", "/usr/lib/postgresql/17/bin")


def _pg_bin(name: str) -> str:
    for folder in _PG_BINS:
        if folder and (Path(folder) / name).exists():
            return str(Path(folder) / name)
    found = shutil.which(name)
    if found is None:
        pytest.exit(f"{name} not found: install Postgres 17 (brew install postgresql@17) or set PG_BINDIR")
    return found


@pytest.fixture(scope="session")
def pg_url(tmp_path_factory) -> Iterator[str]:
    url = os.environ.get("PREDICT_TEST_DATABASE_URL")
    if url:
        _migrate(url)
        yield url
        return
    data = tmp_path_factory.mktemp("pg") / "data"
    sock = Path(tempfile.mkdtemp(prefix="pg"))  # short path: Unix socket paths are capped near 100 bytes
    env = {**os.environ, "LC_ALL": "C", "LANG": "C"}  # macOS Postgres refuses to start under an unset locale
    subprocess.run([_pg_bin("initdb"), "-D", str(data), "-U", "postgres", "-A", "trust", "-E", "UTF8", "--no-locale"],
                   check=True, capture_output=True, env=env)  # fmt: skip
    opts = f"-c listen_addresses='' -k {sock} -c fsync=off -c synchronous_commit=off -c full_page_writes=off"
    subprocess.run([_pg_bin("pg_ctl"), "-D", str(data), "-o", opts, "-w", "-l", str(data / "log"), "start"],
                   check=True, capture_output=True, env=env)  # fmt: skip
    url = f"postgresql://postgres@/postgres?host={sock}"
    try:
        _migrate(url)
        yield url
    finally:
        subprocess.run([_pg_bin("pg_ctl"), "-D", str(data), "-m", "immediate", "stop"], capture_output=True, env=env)
        shutil.rmtree(sock, ignore_errors=True)


def _migrate(url: str) -> None:
    with psycopg.connect(url, autocommit=True) as conn:
        for path in sorted(MIGRATIONS.glob("*.sql")):
            conn.execute(path.read_text())


@pytest.fixture
def db(pg_url) -> Iterator[Database]:
    with psycopg.connect(pg_url, autocommit=True) as conn:
        tables = [r[0] for r in conn.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")]
        conn.execute(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE")
    database = Database(pg_url, max_size=2)
    yield database
    database.close()
