"""Check nameservers on TLDs with no free official source against live DNS.

With no registry answer to score against, an API's answer on these TLDs can only be
counted, not checked. Live DNS is the one public reference left: a domain's delegated
nameservers. An answer that lists the TLD's own nameservers instead describes the
TLD, not the domain.
"""
from __future__ import annotations

import csv
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import httpx

from .report import _read

DOH_URL = "https://dns.google/resolve"
COLUMNS = ("provider", "domains", "answered", "checkable", "match_live_dns", "tld_servers", "other", "checked_at")


def _norm(names) -> set[str]:
    return {n.strip().lower().rstrip(".") for n in names if n and n.strip()}


def classify(got: set[str], live: set[str], tld: set[str]) -> str | None:
    """match: shares a nameserver with live DNS; tld_servers: lists the TLD's own; other: neither."""
    got, live, tld = _norm(got), _norm(live), _norm(tld)
    if not got or not live:
        return None
    if got & live:
        return "match"
    if got & tld:
        return "tld_servers"
    return "other"


def resolve_ns(name: str) -> set[str]:
    """NS records for a name over DNS-over-HTTPS; empty if none are delegated."""
    r = httpx.get(DOH_URL, params={"name": name, "type": "NS"}, timeout=20)
    r.raise_for_status()
    return _norm(a["data"] for a in r.json().get("Answer", []) if a.get("type") == 2)


def write_check(root: Path, part: str, resolve: Callable[[str], set[str]] = resolve_ns,
                checked_at: str | None = None) -> Path:
    checked_at = checked_at or datetime.now(timezone.utc).isoformat(timespec="seconds")
    truth = _read(root / f"data/truth_{part}.jsonl")
    domains = sorted(d for d, t in truth.items() if t.source == "none")
    tlds = sorted({d.rsplit(".", 1)[-1] for d in domains})
    with ThreadPoolExecutor(max_workers=16) as pool:  # lookups are independent; run them side by side
        answers = dict(zip(domains + tlds, pool.map(resolve, domains + tlds)))
    live = {d: answers[d] for d in domains}
    tld_ns = {t: answers[t] for t in tlds}
    rows = []
    for path in sorted((root / "data").glob(f"results_{part}_*.jsonl")):
        provider = path.stem.removeprefix(f"results_{part}_")
        got = _read(path)
        counts = dict.fromkeys(("answered", "checkable", "match", "tld_servers", "other"), 0)
        for d in domains:
            r = got.get(d)
            if r is None or r.status != "ok" or not r.has_data():
                continue
            counts["answered"] += 1
            c = classify(set(r.nameservers), live[d], tld_ns[d.rsplit(".", 1)[-1]])
            if c:
                counts["checkable"] += 1
                counts[c] += 1
        rows.append({"provider": provider, "domains": len(domains), "answered": counts["answered"],
                     "checkable": counts["checkable"], "match_live_dns": counts["match"],
                     "tld_servers": counts["tld_servers"], "other": counts["other"], "checked_at": checked_at})
    name = "head-to-head" if part == "B" else "coverage"
    out = root / f"results/{name}-no-official-ns-check.csv"
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    return out
