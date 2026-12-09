"""API runs use a few parallel workers; the provider's own rate limiter still caps requests per minute."""
import asyncio
import time
from collections import Counter

import httpx

from wfbench import runner
from wfbench.providers import QuotaExhausted
from wfbench.schema import Record


class Slow:
    name = "slow"

    def __init__(self, quota_after=None):
        self.calls = 0
        self.quota_after = quota_after

    async def lookup(self, client, domain, run_id="t"):
        self.calls += 1
        n = self.calls
        await asyncio.sleep(0.05)
        if self.quota_after is not None and n > self.quota_after:
            raise QuotaExhausted("fake")
        return Record(domain=domain, source="slow", status="ok", registrar="r")


def rows(path):
    return [Record.from_json(line) for line in path.read_text().splitlines()]


async def test_workers_overlap_slow_lookups(tmp_path):
    out = tmp_path / "r.jsonl"
    doms = [f"d{i}.com" for i in range(8)]
    t = time.monotonic()
    async with httpx.AsyncClient() as c:
        await runner.run_provider(Slow(), doms, out, c, "t", concurrency=4)
    assert time.monotonic() - t < 0.3  # 8 x 0.05 s one at a time would be 0.4 s
    assert sorted(r.domain for r in rows(out)) == sorted(doms)


async def test_quota_with_workers_gives_each_domain_one_final_row(tmp_path):
    out = tmp_path / "r.jsonl"
    doms = [f"d{i}.com" for i in range(10)]
    async with httpx.AsyncClient() as c:
        counts = await runner.run_provider(Slow(quota_after=3), doms, out, c, "t", concurrency=4)
    got = rows(out)
    assert sorted(r.domain for r in got) == sorted(doms)
    assert Counter(r.status for r in got) == {"ok": 3, "not_run": 7}
    assert counts["ok"] == 3 and counts["not_run"] == 7


def test_part_a_rate_comes_from_env_and_defaults_to_35():
    from wfbench.providers import build
    assert build("A", {"WHOISFREAKS_KEY": "k"})[0].rpm == 35
    assert build("A", {"WHOISFREAKS_KEY": "k", "WHOISFREAKS_RPM": "80"})[0].rpm == 80


def test_report_records_part_a_rate_used(tmp_path, monkeypatch):
    import json
    from wfbench.report import write_report
    (tmp_path / "results").mkdir()
    (tmp_path / "data").mkdir()
    (tmp_path / "results/domains.csv").write_text("domain,suffix,group,source\na.io,io,cctld,tranco\n")
    rec = Record(domain="a.io", source="port43", status="ok", registrar="x", fetched_at="2026-12-08T00:00:00+00:00")
    (tmp_path / "data/truth_A.jsonl").write_text(rec.to_json() + "\n")
    got = Record(domain="a.io", source="whoisfreaks", status="ok", registrar="x", fetched_at="2026-12-08T00:00:00+00:00")
    (tmp_path / "data/results_A_whoisfreaks.jsonl").write_text(got.to_json() + "\n")
    (tmp_path / ".env").write_text("WHOISFREAKS_RPM=80\n")
    write_report(tmp_path, "A")
    meta = json.loads((tmp_path / "results/coverage-meta.json").read_text())
    assert meta["providers"]["whoisfreaks"]["rpm"] == 80


async def test_whoisfreaks_unsupported_extension_is_no_answer_not_bad_key():
    import respx
    from wfbench.providers import get
    body = {"status": 403, "error": "Not Supported Domain extension", "message": "We are not providing the whois"}
    with respx.mock:
        respx.get(url__startswith="https://api.whoisfreaks.com/").mock(return_value=httpx.Response(403, json=body))
        async with httpx.AsyncClient() as c:
            r = await get("whoisfreaks", key="k", rpm=6000, backoff=(0,)).lookup(c, "www.gt", run_id="t")
    assert r.status == "no_answer" and "Not Supported" in (r.error or "")
