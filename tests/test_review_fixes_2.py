"""Final-review fixes: transient truth errors (I4), IANA once per TLD (I8), purge (I11), run times (I10)."""
import asyncio
import json
import os
import time
from datetime import date

import httpx
import pytest
import respx

from wfbench import rawstore, runner
from wfbench.ratelimit import HostLimiter
from wfbench.report import write_report
from wfbench.schema import Record
from wfbench.truth import fetch, port43, whois_server
from wfbench.truth.rdap import Bootstrap

BOOT = Bootstrap.load({"services": [[["com"], ["https://rdap.verisign.com/com/v1/"]]]})


@pytest.fixture(autouse=True)
def raw(tmp_path, monkeypatch):
    monkeypatch.setenv("WFBENCH_RAW_DIR", str(tmp_path / "raw"))


@respx.mock
async def test_rdap_429_is_error_404_is_no_answer():
    respx.get("https://rdap.verisign.com/com/v1/domain/a.com").mock(return_value=httpx.Response(429))
    respx.get("https://rdap.verisign.com/com/v1/domain/b.com").mock(return_value=httpx.Response(404))
    async with httpx.AsyncClient() as c:
        kw = dict(client=c, bootstrap=BOOT, limiter=HostLimiter(0), whois_servers={}, run_id="t")
        assert (await fetch("a.com", **kw)).status == "error"
        assert (await fetch("b.com", **kw)).status == "no_answer"


def test_port43_throttle_text_is_error():
    assert port43.parse("x.io", "WHOIS LIMIT EXCEEDED - SEE WWW.PIR.ORG/WHOIS FOR DETAILS\n").status == "error"
    assert port43.parse("x.io", "").status == "error"


async def test_iana_asked_once_per_tld(monkeypatch):
    calls = []

    async def fake_query(host, q, timeout=15.0):
        calls.append(q)
        await asyncio.sleep(0.01)
        return "refer: whois.nic.zz\n"

    monkeypatch.setattr(port43, "query", fake_query)
    servers = {}
    lim = HostLimiter(0)
    got = await asyncio.gather(*(whois_server("zz", servers, lim) for _ in range(30)))
    assert set(got) == {"whois.nic.zz"} and calls == ["zz"]


async def test_iana_error_not_cached(monkeypatch):
    async def boom(host, q, timeout=15.0):
        raise OSError("down")

    monkeypatch.setattr(port43, "query", boom)
    servers = {}
    assert await whois_server("zz", servers, HostLimiter(0)) is None
    assert "zz" not in servers


async def test_resume_retries_error_and_not_run(tmp_path):
    out = tmp_path / "r.jsonl"
    out.write_text("\n".join([
        Record(domain="a.com", source="p", status="ok", registrar="r").to_json(),
        Record.empty("b.com", "p", status="error").to_json(),
        Record.empty("c.com", "p", status="not_run").to_json(),
        Record.empty("d.com", "p").to_json()]) + "\n")

    class P:
        name = "p"
        seen = []

        async def lookup(self, client, domain, run_id="t"):
            self.seen.append(domain)
            return Record(domain=domain, source="p", status="ok", registrar="r")

    p = P()
    async with httpx.AsyncClient() as c:
        await runner.run_provider(p, ["a.com", "b.com", "c.com", "d.com"], out, c, "t")
    assert sorted(p.seen) == ["b.com", "c.com"]


def test_purge_also_removes_parsed_data(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    old = data / "results_B_whoxy.jsonl"
    old_t = data / "truth_B.jsonl"
    new = data / "results_B_ip2whois.jsonl"
    keep = data / "whois-servers.json"
    for f in (old, old_t, new, keep):
        f.write_text("{}\n")
    past = time.time() - 31 * 86400
    for f in (old, old_t, keep):
        os.utime(f, (past, past))
    rawstore.purge(root=tmp_path)
    assert not old.exists() and not old_t.exists() and new.exists() and keep.exists()


def test_fetched_at_window_in_meta(tmp_path):
    (tmp_path / "results").mkdir()
    (tmp_path / "data").mkdir()
    (tmp_path / "results/head-to-head-domains.csv").write_text("domain,suffix,group,source\na.io,io,cctld,tranco\n")
    t = Record(domain="a.io", source="port43", status="ok", registrar="r", fetched_at="2026-12-09T01:00:00+00:00")
    g = Record(domain="a.io", source="whoxy", status="ok", registrar="r", fetched_at="2026-12-09T05:00:00+00:00")
    (tmp_path / "data/truth_B.jsonl").write_text(t.to_json() + "\n")
    (tmp_path / "data/results_B_whoxy.jsonl").write_text(g.to_json() + "\n")
    write_report(tmp_path, "B")
    meta = json.loads((tmp_path / "results/head-to-head-meta.json").read_text())
    assert meta["truth_window"] == ["2026-12-09T01:00:00+00:00", "2026-12-09T01:00:00+00:00"]
    assert meta["providers"]["whoxy"]["window"][0] == "2026-12-09T05:00:00+00:00"
    assert meta["providers"]["whoxy"]["rpm"] == 60
