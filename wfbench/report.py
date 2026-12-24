"""Aggregate-only reports. No per-domain rows leave this module."""
from __future__ import annotations

import csv
import json
import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, sample
from .providers import ALL, get
from .schema import Record
from .score import ACCURACY_FIELDS, FIELDS, FRESH_FIELDS, DomainScore, compare

MIN_TLD_N = 10  # coverage test; the head-to-head has one domain per TLD, so every TLD gets a row
# part letter (internal, also used for data/ file names) -> public test name, heading and domain list
TESTS = {"A": ("coverage", "Coverage test: WhoisFreaks on the full domain list", "results/domains.csv"),
         "B": ("head-to-head", "Head-to-head test: WHOIS/RDAP APIs on the same domains", "results/head-to-head-domains.csv")}
SUMMARY_COLS = ["Provider", "Scope", "n", "Answer rate", "Cached", "Has registrar", "Has created",
                "Has nameservers", "Matches registrar", "Matches created", "Matches nameservers", "Fresh", "p50 ms"]


@dataclass
class AggRow:
    provider: str
    level: str  # all | group | tld | no_official
    key: str
    n: int
    answer_rate: float | None
    cached_share: float | None
    completeness: dict[str, float | None] = field(default_factory=dict)
    accuracy: dict[str, float | None] = field(default_factory=dict)
    freshness: float | None = None
    fresh_fields: dict[str, float | None] = field(default_factory=dict)
    p50_ms: int | None = None
    p95_ms: int | None = None


def _rate(values) -> float | None:
    vals = [v for v in values if v is not None]
    return round(sum(vals) / len(vals), 4) if vals else None


def _row(provider, level, key, scores: list[DomainScore], with_accuracy=True) -> AggRow:
    lat = sorted(s.latency_ms for s in scores if s.latency_ms is not None and s.answered)
    cached = [s.cached for s in scores if s.answered]
    row = AggRow(
        provider, level, key, len(scores),
        answer_rate=_rate(s.answered for s in scores),
        cached_share=_rate(cached) if any(c is not None for c in cached) else None,
        completeness={f: _rate(s.fields[f].present for s in scores) for f in FIELDS},
        p50_ms=int(statistics.median(lat)) if lat else None,
        p95_ms=lat[min(len(lat) - 1, int(len(lat) * 0.95))] if lat else None)
    if with_accuracy:
        row.accuracy = {f: _rate(s.fields[f].match for s in scores) for f in ACCURACY_FIELDS}
        row.freshness = _rate(s.fresh for s in scores)
        row.fresh_fields = {f: _rate(s.fields[f].match for s in scores) for f in FRESH_FIELDS}
    return row


def aggregate(provider: str, scores: list[DomainScore], groups: dict[str, tuple[str, str]],
              min_tld_n: int = MIN_TLD_N) -> list[AggRow]:
    ran = [s for s in scores if s.ran]
    official = [s for s in ran if s.bucket == "official"]
    rows = [_row(provider, "all", "all", official)] if official else []
    by_group, by_tld = defaultdict(list), defaultdict(list)
    for s in official:
        g, sfx = groups.get(s.domain, ("unknown", "unknown"))
        by_group[g].append(s)
        by_tld[sfx].append(s)
    rows += [_row(provider, "group", g, v) for g, v in sorted(by_group.items())]
    rows += [_row(provider, "tld", t, v) for t, v in sorted(by_tld.items()) if len(v) >= min_tld_n]
    none = [s for s in ran if s.bucket == "no_official"]
    if none:
        rows.append(_row(provider, "no_official", "no free official source", none, with_accuracy=False))
        by_none = defaultdict(list)
        for s in none:
            by_none[groups.get(s.domain, ("unknown", "unknown"))[1]].append(s)
        rows += [_row(provider, "tld_no_official", t, v, with_accuracy=False)
                 for t, v in sorted(by_none.items()) if len(v) >= min_tld_n]
    return rows


def _read(path: Path) -> dict[str, Record]:
    if not path.exists():
        return {}
    recs = (Record.from_json(l) for l in path.read_text(encoding="utf-8").splitlines() if l)
    return {r.domain: r for r in recs}


def _pct(v):
    return "" if v is None else f"{v * 100:.1f}%"


def _flat(r: AggRow) -> dict:
    d = {"provider": r.provider, "level": r.level, "key": r.key, "n": r.n,
         "answer_rate": r.answer_rate, "cached_share": r.cached_share, "freshness": r.freshness,
         "p50_ms": r.p50_ms, "p95_ms": r.p95_ms}
    d.update({f"complete_{k}": v for k, v in r.completeness.items()})
    d.update({f"accurate_{k}": v for k, v in r.accuracy.items()})
    d.update({f"fresh_{k}": v for k, v in r.fresh_fields.items()})
    return d


def _csv(path: Path, rows: list[AggRow]) -> None:
    flat = [_flat(r) for r in rows]
    cols = list(dict.fromkeys(k for f in flat for k in f)) or ["provider"]
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        w.writerows(flat)


def write_report(root: Path, part: str) -> None:
    test_name = TESTS[part][0]
    lst = root / TESTS[part][2]
    groups = {r.domain: (r.group, r.suffix) for r in sample.read(lst)}
    truth = _read(root / f"data/truth_{part}.jsonl")
    truth = {d: r for d, r in truth.items() if d in groups}  # rows replaced in the sample keep old records
    out = root / "results"
    out.mkdir(parents=True, exist_ok=True)
    all_rows: list[AggRow] = []
    meta = {"test": test_name, "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "tool_version": __version__, "domains": len(groups),
            "truth_sources": {}, "providers": {}}
    stamps = sorted(r.fetched_at for r in truth.values() if r.fetched_at)
    meta["truth_window"] = [stamps[0], stamps[-1]] if stamps else None
    for r in truth.values():
        k = f"{r.source}:{r.status}"
        meta["truth_sources"][k] = meta["truth_sources"].get(k, 0) + 1
    sample_meta = root / "results/sample_meta.json"
    if sample_meta.exists():
        meta["sample"] = json.loads(sample_meta.read_text())
    env = root / ".env"
    a_rpm = 35
    if env.exists():
        for line in env.read_text().splitlines():
            if line.startswith("WHOISFREAKS_RPM="):
                a_rpm = int(line.split("=", 1)[1].strip() or 35)
    scored: dict[str, list[DomainScore]] = {}
    for name in ALL:
        got = _read(root / f"data/results_{part}_{name}.jsonl")
        if not got:
            continue
        scores = [compare(truth[d], g) for d, g in got.items() if d in truth and d in groups]
        scored[name] = scores
        rows = aggregate(name, scores, groups, min_tld_n=1 if part == "B" else MIN_TLD_N)
        all_rows += rows
        p = get(name)
        ts = sorted(g.fetched_at for g in got.values() if g.fetched_at)
        rpm = (a_rpm if part == "A" else 10) if name == "whoisfreaks" else p.default_rpm
        meta["providers"][name] = {"n": sum(s.ran for s in scores), "setting": p.setting,
                                   "not_run": sum(not s.ran for s in scores), "rpm": rpm,
                                   "cap": p.max_domains,
                                   "window": [ts[0], ts[-1]] if ts else None}
    _csv(out / f"{test_name}-by-tld.csv", [r for r in all_rows if r.level in ("tld", "tld_no_official")])
    (out / f"{test_name}-meta.json").write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")
    def _common(names: list[str], key: str) -> None:
        if len(names) < 2:
            return
        common = set.intersection(*({s.domain for s in scored[nm] if s.ran and s.bucket == "official"}
                                    for nm in names))
        for nm in names:
            sub = [s for s in scored[nm] if s.domain in common]
            if sub:
                all_rows.append(_row(nm, "common", key, sub))

    # a provider capped to a trial slice would shrink the shared set for everyone, so it gets its own row
    full = [nm for nm in scored if not get(nm).max_domains]
    _common(full, "common domains")
    if len(full) < len(scored):
        _common(list(scored), "common domains (trial slice)")
    _csv(out / f"{test_name}-by-type.csv", [r for r in all_rows if r.level in ("all", "group", "no_official", "common")])
    write_summary(root)


def _summary_line(d: dict) -> str:
    def pct(k):
        v = d.get(k)
        return "" if v in (None, "") else f"{float(v) * 100:.1f}%"
    return (f"| {d['provider']} | {d['key']} | {d['n']} | {pct('answer_rate')} | {pct('cached_share')} | "
            f"{pct('complete_registrar')} | {pct('complete_created')} | {pct('complete_nameservers')} | "
            f"{pct('accurate_registrar')} | {pct('accurate_created')} | {pct('accurate_nameservers')} | "
            f"{pct('freshness')} | {d.get('p50_ms') or ''} |")


def write_summary(root: Path) -> None:
    """One summary.md for both tests, rebuilt from each test's by-type table."""
    lines = ["# Results", "",
             "Aggregate scores only. \"Has\" columns are completeness (field filled in, where the registry "
             "publishes it). \"Matches\" columns are accuracy against the registry's own answer (RDAP or "
             "port 43) fetched in the same window. \"common domains\" rows use only domains every API ran; "
             "\"trial slice\" rows add APIs whose free plan covers only part of the list."]
    for name, heading, _ in TESTS.values():
        table = root / "results" / f"{name}-by-type.csv"
        if not table.exists():
            continue
        with table.open(encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        lines += ["", f"## {heading}", "", "| " + " | ".join(SUMMARY_COLS) + " |",
                  "|" + "---|" * len(SUMMARY_COLS)]
        lines += [_summary_line(d) for d in rows]
    (root / "results" / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
