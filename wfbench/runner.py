"""Run steps: freeze check, registry truth pass, provider passes. Resumable JSONL outputs."""
from __future__ import annotations

import asyncio
import hashlib
import random
import subprocess
from collections import Counter
from pathlib import Path

import httpx

from . import sample
from .providers import AuthError, QuotaExhausted
from .ratelimit import HostLimiter
from .schema import Record
from .truth import fetch
from .truth.rdap import Bootstrap

LISTS = ("results/domains.csv", "results/head-to-head-domains.csv")
HASH_FILE = "results/domains.sha256"


class NotFrozen(Exception):
    pass


def run_order(domains: list[str], seed: int = 20261208) -> list[str]:
    """Seeded shuffle, so a provider that stops early is not missing one whole group."""
    out = list(domains)
    random.Random(seed).shuffle(out)
    return out


def spread(items: list, n: int | None) -> list:
    """n evenly spaced items across the list (for dry runs and adapter checks)."""
    if not n or n >= len(items):
        return list(items)
    step = len(items) / n
    return [items[int(i * step)] for i in range(n)]


def select(rows: list, limit: int | None, cap: int | None) -> list[str]:
    """Domains for one provider: a stratified slice when its free allowance is capped, then the
    --limit spread, then the seeded run order. The same cap always gives the same slice."""
    if cap and cap < len(rows):
        rows = sample.subset(rows, n=cap)
    return run_order(spread([r.domain for r in rows], limit))


def load_env(path: Path) -> dict[str, str]:
    env = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if v.strip():
                env[k.strip()] = v.strip()
    return env


def freeze_lists(root: Path) -> str:
    lines = []
    for rel in LISTS:
        digest = hashlib.sha256((root / rel).read_bytes()).hexdigest()
        lines.append(f"{digest}  {Path(rel).name}")
    text = "\n".join(lines) + "\n"
    (root / HASH_FILE).write_text(text, encoding="utf-8")
    return text


def check_frozen(root: Path) -> None:
    hf = root / HASH_FILE
    if not hf.exists():
        raise NotFrozen("domain list not frozen: run 'sample', then commit results/")
    expected = dict(reversed(line.split("  ", 1)) for line in hf.read_text().splitlines() if line)
    for rel in LISTS:
        p = root / rel
        if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != expected.get(p.name):
            raise NotFrozen(f"domain list not frozen: {rel} does not match {HASH_FILE}")
    paths = [HASH_FILE, *LISTS]
    tracked = subprocess.run(["git", "-C", str(root), "ls-files", "--error-unmatch", *paths],
                             capture_output=True)
    clean = subprocess.run(["git", "-C", str(root), "diff", "--quiet", "HEAD", "--", *paths],
                           capture_output=True)
    if tracked.returncode != 0 or clean.returncode != 0:
        raise NotFrozen("domain list not frozen: commit results/ before running lookups")


def _done(out: Path) -> set[str]:
    """Domains whose latest row is final (ok or no_answer); errors and not_run are retried."""
    if not out.exists():
        return set()
    last = {}
    for line in out.read_text(encoding="utf-8").splitlines():
        if line:
            r = Record.from_json(line)
            last[r.domain] = r.status
    return {d for d, st in last.items() if st in ("ok", "no_answer")}


def _append(out: Path, rec: Record) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("a", encoding="utf-8") as f:
        f.write(rec.to_json() + "\n")


async def run_provider(provider, domains: list[str], out: Path, client: httpx.AsyncClient,
                       run_id: str, concurrency: int = 1) -> Counter:
    """Look up every unfinished domain with a few workers. The provider's own limiter still caps
    requests per minute; workers only stop slow responses from holding the run below that cap."""
    done = _done(out)
    todo = list(reversed([d for d in domains if d not in done]))  # pop() keeps the run order
    counts: Counter = Counter()
    stop: list[str] = []

    def write(rec: Record) -> None:
        _append(out, rec)
        counts[rec.status] += 1

    async def worker():
        while todo and not stop:
            d = todo.pop()
            key = getattr(provider, "key", None)
            try:
                rec = await provider.lookup(client, d, run_id=run_id)
            except QuotaExhausted:
                if hasattr(provider, "rotate") and provider.rotate(key):
                    todo.append(d)  # retry this domain on the next account
                    continue
                if not stop:
                    stop.append("quota exhausted")
                write(Record.empty(d, provider.name, status="not_run", error=stop[-1]))
                continue
            except AuthError as e:
                if not stop and isinstance(e, AuthError):
                    print(f"{provider.name}: API key rejected, provider stopped", flush=True)
                stop.append("auth" if isinstance(e, AuthError) else "quota exhausted")
                write(Record.empty(d, provider.name, status="not_run", error=stop[-1]))
                continue
            write(rec)

    await asyncio.gather(*(worker() for _ in range(max(1, concurrency))))
    while todo:
        write(Record.empty(todo.pop(), provider.name, status="not_run", error=stop[0]))
    return counts


async def run_truth(domains: list[str], out: Path, client: httpx.AsyncClient, bootstrap: Bootstrap,
                    whois_servers: dict, run_id: str, follow_registrar: bool,
                    limiter: HostLimiter | None = None, concurrency: int = 32) -> Counter:
    limiter = limiter or HostLimiter(3.0)
    done = _done(out)
    todo = [d for d in domains if d not in done]
    counts: Counter = Counter()
    sem = asyncio.Semaphore(concurrency)
    lock = asyncio.Lock()

    async def one(d):
        async with sem:
            rec = await fetch(d, client=client, bootstrap=bootstrap, limiter=limiter,
                              whois_servers=whois_servers, run_id=run_id,
                              follow_registrar=follow_registrar)
        async with lock:
            _append(out, rec)
            counts[rec.source + ":" + rec.status] += 1

    await asyncio.gather(*(one(d) for d in todo))
    return counts
