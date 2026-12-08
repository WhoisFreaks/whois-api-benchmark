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


def purge(older_than_days: int = 30, root: Path | None = None) -> int:
    """Delete raw run folders and per-domain parsed files (data/results_*, data/truth_*) past the window."""
    cutoff = time.time() - older_than_days * 86400
    removed = 0
    base = globals()["root"]()
    if base.exists():
        for run in base.iterdir():
            if run.is_dir() and run.stat().st_mtime < cutoff:
                shutil.rmtree(run)
                removed += 1
    if root is not None and (root / "data").exists():
        for f in list((root / "data").glob("results_*.jsonl")) + list((root / "data").glob("truth_*.jsonl")):
            if f.stat().st_mtime < cutoff:
                f.unlink()
                removed += 1
    return removed
