"""Raw responses live outside the repo and are deleted after 30 days."""
from __future__ import annotations

import os
import re
import shutil
import time
from pathlib import Path


def root() -> Path:
    return Path(os.environ.get("WFBENCH_RAW_DIR", Path.home() / ".wfbench" / "raw"))


def save(run_id: str, source: str, domain: str, body: bytes) -> Path:
    safe = re.sub(r"[^a-z0-9.+_-]", "_", domain.lower())
    d = root() / run_id / re.sub(r"[^a-z0-9.+_-]", "_", source)
    d.mkdir(parents=True, exist_ok=True)
    p = d / safe
    p.write_bytes(body)
    return p


def purge(older_than_days: int = 30) -> int:
    base = root()
    if not base.exists():
        return 0
    cutoff = time.time() - older_than_days * 86400
    removed = 0
    for run in base.iterdir():
        if run.is_dir() and run.stat().st_mtime < cutoff:
            shutil.rmtree(run)
            removed += 1
    return removed
