"""CLI: python -m wfbench sample | truth | port43-statuses | run | report | ns-check | purge"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx

from . import rawstore, runner, sample
from .providers import build
from .tlds import idn_cctlds
from .truth.rdap import BOOTSTRAP_URL, Bootstrap


TEST_PARTS = {"coverage": "A", "head-to-head": "B"}


def _rows(root: Path, part: str):
    return sample.read(root / ("results/domains.csv" if part == "A" else "results/head-to-head-domains.csv"))


def _domains(root: Path, part: str, limit: int | None, cap: int | None = None) -> list[str]:
    return runner.select(_rows(root, part), limit, cap)


def _run_id(part: str) -> str:
    return f"{part}-{datetime.now(timezone.utc):%Y%m%d}"


def cmd_sample(a, root: Path) -> int:
    tranco = sample.fetch_tranco(a.tranco_id)
    first = sample.build(tranco, [])
    have = {r.suffix for r in first}
    iana = httpx.get("https://data.iana.org/TLD/tlds-alpha-by-domain.txt", timeout=60).text
    cctlds = [t.lower() for t in iana.split() if not t.startswith("#")
              and ((len(t) == 2 and t.isalpha()) or t.lower() in idn_cctlds())]
    want = [t for t in cctlds if t not in have][: a.crtsh_tlds]
    crt = []
    for t in want:
        crt.extend(sample.fetch_crtsh(t, limit=sample.CAPS["cctld"]))
    rows = sample.build(tranco, crt)
    if a.limit:
        rows = runner.spread(rows, a.limit)
    sample.write(rows, root / "results/domains.csv")
    sub = sample.subset(rows, n=min(500, len(rows)))
    sample.write(sub, root / "results/head-to-head-domains.csv")
    meta = {"tranco_list_id": a.tranco_id, "seed": sample.SEED, "crtsh_tlds": len(want),
            "groups_coverage": sample.group_counts(rows), "groups_head_to_head": sample.group_counts(sub),
            "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "domains": len(rows)}
    (root / "results/sample_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(runner.freeze_lists(root), end="")
    print("Now commit results/ before running truth or providers.")
    return 0


def cmd_replace_invalid(a, root: Path) -> int:
    """Swap sample rows that are not registered domains (www.gt) for the next seeded Tranco candidate."""
    path = root / "results/domains.csv"
    rows, swaps = sample.replace_invalid(sample.read(path), sample.fetch_tranco(a.tranco_id))
    if not swaps:
        print("nothing to replace")
        return 0
    sample.write(rows, path)
    meta_path = root / "results/sample_meta.json"
    meta = json.loads(meta_path.read_text())
    meta["replaced"] = meta.get("replaced", []) + [
        {"removed": old.domain, "added": new.domain, "reason": sample.excluded_reason(old.domain, old.suffix),
         "at": datetime.now(timezone.utc).isoformat(timespec="seconds")} for old, new in swaps]
    meta_path.write_text(json.dumps(meta, indent=2) + "\n")
    for old, new in swaps:
        print(f"{old.domain} -> {new.domain}")
    print(runner.freeze_lists(root), end="")
    print("Commit results/, then run truth and providers for the new rows.")
    return 0


def cmd_head_to_head_list(a, root: Path) -> int:
    """One domain per TLD from the frozen sample: every ccTLD and legacy gTLD, new gTLDs up to --n."""
    answered = set()
    truth = root / "data/truth_A.jsonl"
    if truth.exists():
        for line in truth.read_text(encoding="utf-8").splitlines():
            d = json.loads(line)
            if d.get("status") == "ok":
                answered.add(d["domain"])
    rows = sample.per_tld(sample.read(root / "results/domains.csv"), answered, n=a.n)
    sample.write(rows, root / "results/head-to-head-domains.csv")
    counts = {g: sum(r.group == g for r in rows) for g in sorted({r.group for r in rows})}
    print(f"{len(rows)} TLDs, one domain each: {counts}")
    if (root / "results/domains.sha256").exists():
        print(runner.freeze_lists(root), end="")
    print("Commit results/, then run truth and providers for the head-to-head test.")
    return 0


async def _truth(a, root: Path) -> int:
    runner.check_frozen(root)
    ds = _domains(root, a.part, a.limit)
    cache = root / "data/whois-servers.json"
    servers = json.loads(cache.read_text()) if cache.exists() else {}
    async with httpx.AsyncClient(headers={"User-Agent": "wfbench (WHOIS/RDAP benchmark)"}) as c:
        boot = Bootstrap.load((await c.get(BOOTSTRAP_URL, timeout=60)).json())
        counts = await runner.run_truth(ds, root / f"data/truth_{a.part}.jsonl", c, boot, servers,
                                        _run_id(a.part), follow_registrar=a.part == "B")
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(servers, indent=1, sort_keys=True))
    print(dict(counts))
    return 0


async def _run(a, root: Path) -> int:
    runner.check_frozen(root)
    env = {**runner.load_env(root / ".env"), **{k: v for k, v in os.environ.items() if k.endswith("_KEY")}}
    providers = [p for p in build(a.part, env) if not a.provider or p.name == a.provider]
    if not providers:
        print("no provider keys found in .env", file=sys.stderr)
        return 2
    rows = _rows(root, a.part)
    async with httpx.AsyncClient(headers={"User-Agent": "wfbench (WHOIS/RDAP benchmark)"}) as c:
        results = await asyncio.gather(*(
            runner.run_provider(p, runner.select(rows, a.limit, p.max_domains),
                                root / f"data/results_{a.part}_{p.name}.jsonl", c, _run_id(a.part),
                                concurrency=max(4, p.rpm // 10))
            for p in providers))
    for p, counts in zip(providers, results):
        print(p.name, dict(counts))
    return 0


async def _port43_statuses(a, root: Path) -> int:
    from .ratelimit import HostLimiter
    from .truth import add_port43_statuses
    servers_path = root / "data/whois-servers.json"
    servers = json.loads(servers_path.read_text()) if servers_path.exists() else {}
    n = await add_port43_statuses(root / f"data/truth_{a.part}.jsonl", servers, HostLimiter(3.0),
                                  run_id=f"port43-statuses-{a.part}")
    servers_path.write_text(json.dumps(servers, indent=1, sort_keys=True))
    print(f"added port 43 statuses to {n} RDAP answers")
    return 0


def main(argv=None, root: Path | None = None) -> int:
    root = root or Path.cwd()
    ap = argparse.ArgumentParser(prog="wfbench")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample")
    s.add_argument("--tranco-id", required=True)
    s.add_argument("--crtsh-tlds", type=int, default=300)
    s.add_argument("--limit", type=int)
    hl = sub.add_parser("head-to-head-list")
    hl.add_argument("--n", type=int, default=500)
    ri = sub.add_parser("replace-invalid")
    ri.add_argument("--tranco-id", required=True)
    for name in ("truth", "run"):
        p = sub.add_parser(name)
        p.add_argument("--test", choices=list(TEST_PARTS), required=True)
        p.add_argument("--limit", type=int)
        if name == "run":
            p.add_argument("--provider")
    r = sub.add_parser("report")
    r.add_argument("--test", choices=list(TEST_PARTS), required=True)
    n = sub.add_parser("ns-check")
    n.add_argument("--test", choices=list(TEST_PARTS), required=True)
    s43 = sub.add_parser("port43-statuses", help="add the registry's port 43 statuses to stored RDAP truth")
    s43.add_argument("--test", choices=list(TEST_PARTS), required=True)
    sub.add_parser("purge")
    a = ap.parse_args(argv)
    if getattr(a, "test", None):
        a.part = TEST_PARTS[a.test]  # data/ files and run ids keep the internal letter
    try:
        if a.cmd == "sample":
            return cmd_sample(a, root)
        if a.cmd == "head-to-head-list":
            return cmd_head_to_head_list(a, root)
        if a.cmd == "replace-invalid":
            return cmd_replace_invalid(a, root)
        if a.cmd == "truth":
            return asyncio.run(_truth(a, root))
        if a.cmd == "run":
            return asyncio.run(_run(a, root))
        if a.cmd == "report":
            from .report import write_report
            write_report(root, a.part)
            return 0
        if a.cmd == "ns-check":
            from . import nscheck
            print(nscheck.write_check(root, a.part, resolve=nscheck.resolve_ns))
            return 0
        if a.cmd == "port43-statuses":
            return asyncio.run(_port43_statuses(a, root))
        if a.cmd == "purge":
            print(f"removed {rawstore.purge(root=root)} raw folders and data files older than 30 days")
            return 0
    except runner.NotFrozen as e:
        print(str(e), file=sys.stderr)
        return 2
    return 1


if __name__ == "__main__":
    sys.exit(main())
