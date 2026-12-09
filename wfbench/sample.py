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


def excluded_reason(domain: str, sfx: str) -> str | None:
    """Why a frozen sample row is left out of scoring, or None. The sample file itself never changes."""
    if domain == f"www.{sfx}":
        return "www directly under a public suffix is a hostname, not a registered domain"
    return None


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
        if not reg or reg in seen or excluded_reason(reg, suffix(reg)):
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
    """Stratified: group shares match the full list; inside a group, one per suffix first (round-robin)."""
    rnd = random.Random(seed)
    if n >= len(rows):
        return sorted(rows, key=lambda r: (r.group, r.suffix, r.domain))
    total = Counter(r.group for r in rows)
    exact = {g: n * c / len(rows) for g, c in total.items()}
    quota = {g: int(v) for g, v in exact.items()}
    for g in sorted(exact, key=lambda g: exact[g] - quota[g], reverse=True)[: n - sum(quota.values())]:
        quota[g] += 1
    chosen: list[SampleRow] = []
    for g in sorted(total):
        by_suffix: dict[str, list[SampleRow]] = defaultdict(list)
        for r in rows:
            if r.group == g:
                by_suffix[r.suffix].append(r)
        order = sorted(by_suffix)
        rnd.shuffle(order)
        for v in by_suffix.values():
            rnd.shuffle(v)
        picked = 0
        while picked < quota[g] and any(by_suffix[s] for s in order):
            for sfx in order:
                if picked >= quota[g]:
                    break
                if by_suffix[sfx]:
                    chosen.append(by_suffix[sfx].pop())
                    picked += 1
    return sorted(chosen, key=lambda r: (r.group, r.suffix, r.domain))


def per_tld(rows: list[SampleRow], answered: set[str], n: int = 500, seed: int = SEED) -> list[SampleRow]:
    """Head-to-head list: one domain per TLD. Every ccTLD and legacy gTLD, then new gTLDs (seeded) up to n.
    No second-level suffixes, so the list is n TLDs. Inside a TLD, a domain the registry answered comes first,
    so the row can be scored for accuracy; ties are broken by the seed."""
    rnd = random.Random(seed)
    by_tld: dict[str, list[SampleRow]] = defaultdict(list)
    for r in rows:
        if r.group != "sld":
            by_tld[r.suffix].append(r)

    def pick(sfx: str) -> SampleRow:
        cands = sorted(by_tld[sfx], key=lambda r: r.domain)
        rnd.shuffle(cands)
        return next((r for r in cands if r.domain in answered), cands[0])

    fixed = sorted(s for s, v in by_tld.items() if v[0].group in ("cctld", "legacy_gtld"))
    new = sorted(s for s, v in by_tld.items() if v[0].group == "new_gtld")
    rnd.shuffle(new)
    new.sort(key=lambda s: not any(r.domain in answered for r in by_tld[s]))  # stable: answered TLDs first
    chosen = [pick(s) for s in fixed + new[: max(0, n - len(fixed))]]
    return sorted(chosen, key=lambda r: (r.group, r.suffix, r.domain))


def replace_invalid(rows: list[SampleRow], tranco_rows: Iterable[str], seed: int = SEED
                    ) -> tuple[list[SampleRow], list[tuple[SampleRow, SampleRow]]]:
    """Swap rows that are not registered domains for the next Tranco candidate in build()'s seeded order,
    same suffix first, else same group under the suffix cap. Every other row, and the head-to-head list, stay."""
    rnd = random.Random(seed)
    pool = _candidates(tranco_rows, "tranco")
    rnd.shuffle(pool)  # build() shuffles the Tranco pool first, so this order matches it
    keep = [r for r in rows if not excluded_reason(r.domain, r.suffix)]
    taken = {r.domain for r in keep}
    per_suffix = Counter(r.suffix for r in keep)
    swaps = []
    for bad in (r for r in rows if excluded_reason(r.domain, r.suffix)):
        free = [c for c in pool if c.domain not in taken and c.group == bad.group
                and per_suffix[c.suffix] < CAPS.get(c.group, 10**9)]
        rep = next((c for c in free if c.suffix == bad.suffix), free[0] if free else None)
        if rep is None:
            continue
        keep.append(rep)
        taken.add(rep.domain)
        per_suffix[rep.suffix] += 1
        swaps.append((bad, rep))
    return sorted(keep, key=lambda r: (r.group, r.suffix, r.domain)), swaps


def group_counts(rows: Iterable[SampleRow]) -> dict[str, int]:
    return dict(sorted(Counter(r.group for r in rows).items()))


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
