import json
from pathlib import Path

import httpx
import respx

from wfbench.ratelimit import HostLimiter
from wfbench.truth import fetch
from wfbench.truth.rdap import Bootstrap

FIX = Path(__file__).parent / "fixtures"
BOOT = Bootstrap.load({"services": [[["com"], ["https://rdap.verisign.com/com/v1/"]]]})


@respx.mock
async def test_fetch_follows_registrar(tmp_path, monkeypatch):
    monkeypatch.setenv("WFBENCH_RAW_DIR", str(tmp_path))
    respx.get("https://rdap.verisign.com/com/v1/domain/github.com").mock(
        return_value=httpx.Response(200, json=json.loads((FIX / "rdap_github_com.json").read_text())))
    respx.get("https://rdap.markmonitor.com/rdap/domain/GITHUB.COM").mock(
        return_value=httpx.Response(200, json=json.loads((FIX / "rdap_registrar_markmonitor.json").read_text())))
    async with httpx.AsyncClient() as c:
        r = await fetch("github.com", client=c, bootstrap=BOOT, limiter=HostLimiter(0),
                        whois_servers={"com": None},
                        run_id="t", follow_registrar=True)
    assert r.source == "rdap+registrar" and r.registrar == "markmonitor"
    assert r.registrant_country == "US"
    assert list(tmp_path.rglob("*")), "raw bodies saved outside the repo"


async def test_fetch_none_when_no_source(tmp_path, monkeypatch):
    monkeypatch.setenv("WFBENCH_RAW_DIR", str(tmp_path))
    async with httpx.AsyncClient() as c:
        r = await fetch("example.zz", client=c, bootstrap=BOOT, limiter=HostLimiter(0),
                        whois_servers={"zz": None}, run_id="t")
    assert r.source == "none" and r.status == "no_answer"
