"""Build the benchmark's domain sample from public sources only (Tranco, crt.sh) and freeze it."""
from __future__ import annotations

import csv
import hashlib
import random
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from .tlds import group, registrable, suffix

QUOTAS = {"legacy_gtld": 2000, "new_gtld": 2500, "cctld": 6000, "sld": 1500}
CAPS = {"new_gtld": 10, "cctld": 30, "sld": 30}
SEED = 20261208


@dataclass(frozen=True)
class SampleRow:
    domain: str
    suffix: str
    group: str
    source: str


def read_tranco(lines: Iterable[str]) -> list[str]:
    """Tranco CSV lines are 'rank,domain'."""
    out = []
    for line in lines:
        line = line.strip()
        if line:
            out.append(line.split(",", 1)[-1])
    return out


def _candidates(domains: Iterable[str], source: str) -> list[SampleRow]:
    rows, seen = [], set()
    for d in domains:
        d = d.strip()
        if not d or d.startswith("*"):
            continue
        reg = registrable(d)
        if not reg or reg in seen:
            continue
        seen.add(reg)
        rows.append(SampleRow(reg, suffix(reg), group(reg), source))
    return rows


def build(tranco_rows: Iterable[str], crtsh_rows: Iterable[str], seed: int = SEED,
          quotas: dict[str, int] | None = None) -> list[SampleRow]:
    quotas = quotas or QUOTAS
    rnd = random.Random(seed)
    pools = [_candidates(tranco_rows, "tranco"), _candidates(crtsh_rows, "crtsh")]
    for p in pools:
        rnd.shuffle(p)
    picked: list[SampleRow] = []
    taken: set[str] = set()
    per_group: Counter = Counter()
    per_suffix: Counter = Counter()
    for pool in pools:  # Tranco first, crt.sh fills what Tranco cannot
        for r in pool:
            if r.domain in taken or per_group[r.group] >= quotas.get(r.group, 0):
                continue
            cap = CAPS.get(r.group)
            if cap is not None and per_suffix[r.suffix] >= cap:
                continue
            picked.append(r)
            taken.add(r.domain)
            per_group[r.group] += 1
            per_suffix[r.suffix] += 1
    return sorted(picked, key=lambda r: (r.group, r.suffix, r.domain))


def subset(rows: list[SampleRow], n: int = 500, seed: int = SEED) -> list[SampleRow]:
    """Stratified: one per suffix first (round-robin over groups), then proportional by group."""
    rnd = random.Random(seed)
    by_suffix: dict[str, list[SampleRow]] = defaultdict(list)
    for r in rows:
        by_suffix[r.suffix].append(r)
    for v in by_suffix.values():
        rnd.shuffle(v)
    chosen: list[SampleRow] = []
    suffixes = sorted(by_suffix)
    rnd.shuffle(suffixes)
    by_group_suffixes: dict[str, list[str]] = defaultdict(list)
    for s in suffixes:
        by_group_suffixes[by_suffix[s][0].group].append(s)
    groups = sorted(by_group_suffixes)
    i = 0
    while len(chosen) < n and any(by_group_suffixes.values()):
        g = groups[i % len(groups)]
        i += 1
        if by_group_suffixes[g]:
            chosen.append(by_suffix[by_group_suffixes[g].pop()].pop())
    if len(chosen) < n:
        taken = {r.domain for r in chosen}
        rest = [r for r in rows if r.domain not in taken]
        total = Counter(r.group for r in rows)
        have = Counter(r.group for r in chosen)
        rnd.shuffle(rest)
        rest.sort(key=lambda r: have[r.group] / max(total[r.group], 1))
        for r in rest:
            if len(chosen) >= n:
                break
            chosen.append(r)
            have[r.group] += 1
    return sorted(chosen[:n], key=lambda r: (r.group, r.suffix, r.domain))


def write(rows: Iterable[SampleRow], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["domain", "suffix", "group", "source"])
        for r in rows:
            w.writerow([r.domain, r.suffix, r.group, r.source])


def read(path: Path) -> list[SampleRow]:
    with path.open(encoding="utf-8") as f:
        return [SampleRow(**row) for row in csv.DictReader(f)]


def freeze(path: Path, out: Path) -> str:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(f"{digest}  {path.name}\n", encoding="utf-8")
    return digest


def fetch_tranco(list_id: str) -> list[str]:
    import httpx
    r = httpx.get(f"https://tranco-list.eu/download/{list_id}/full", timeout=120, follow_redirects=True)
    r.raise_for_status()
    return read_tranco(r.text.splitlines())


def fetch_crtsh(sfx: str, limit: int, pause_s: float = 5.0, retries: int = 3) -> list[str]:
    import httpx
    for attempt in range(retries):
        time.sleep(pause_s)
        try:
            r = httpx.get("https://crt.sh/", params={"q": f"%.{sfx}", "output": "json"}, timeout=90)
            r.raise_for_status()
            names = []
            for entry in r.json():
                names.extend(entry.get("name_value", "").split("\n"))
            out, seen = [], set()
            for n in names:
                reg = registrable(n) if n and not n.startswith("*") else None
                if reg and reg.endswith("." + sfx) and reg not in seen:
                    seen.add(reg)
                    out.append(reg)
                if len(out) >= limit:
                    break
            return out
        except (httpx.HTTPError, ValueError):
            if attempt == retries - 1:
                return []
    return []
