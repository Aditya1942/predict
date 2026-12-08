"""The data snapshot hash: one hash over the content hashes of every raw file."""

import hashlib
from pathlib import Path

SNAPSHOT_LENGTH = 12


def snapshot_hash(raw: Path) -> str:
    """Same raw files (by relative path and content) -> same hash, whatever their mtime or location."""
    files = sorted(p for p in raw.rglob("*") if p.is_file() and not p.name.endswith(".part"))
    if not files:
        raise FileNotFoundError(f"no raw files under {raw}; run `kevfit fetch` first")
    outer = hashlib.sha256()
    for path in files:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        outer.update(f"{path.relative_to(raw).as_posix()}\0{digest}\n".encode())
    return outer.hexdigest()[:SNAPSHOT_LENGTH]
