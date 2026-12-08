import json
from pathlib import Path

import httpx
import pytest
import respx

from wfbench.providers import ALL, QuotaExhausted, build, get

FIX = Path(__file__).parent / "fixtures"


def fixture_bytes(name):
    return (FIX / f"provider_{name}.json").read_bytes()


@pytest.mark.parametrize("name", ALL)
def test_parse_example(name):
    r = get(name).parse("example-from-fixture.com", 200, fixture_bytes(name))
    assert r.status == "ok" and r.source == name
    assert r.registrar and r.created and r.nameservers and r.statuses


def test_whoisxml_status_string_split():
    r = get("whoisxml").parse("x.com", 200, fixture_bytes("whoisxml"))
    assert r.statuses == frozenset({"clientupdateprohibited", "clienttransferprohibited"})
    assert r.registrant_country == "US" and r.registrant_org_present is True


def test_whoisfreaks_210_is_cached():
    assert get("whoisfreaks").parse("x.com", 210, fixture_bytes("whoisfreaks")).cached is True
    assert get("whoisfreaks").parse("x.com", 200, fixture_bytes("whoisfreaks")).cached is False


@pytest.mark.parametrize("name", ALL)
def test_empty_200_is_no_answer(name):
    assert get(name).parse("x.com", 200, b"{}").status == "no_answer"


def test_unregistered_is_no_answer():
    body = json.dumps({"status": True, "domain_registered": "no"}).encode()
    assert get("whoisfreaks").parse("x.com", 200, body).status == "no_answer"


@pytest.mark.parametrize("name,status,body", [
    ("whoisxml", 401, b'{"ErrorMessage": {"errorCode": "AUTHENTICATE_05", "msg": "no credits remaining"}}'),
    ("ip2whois", 401, b'{"error": {"error_code": 10004, "error_message": "Insufficient credits."}}'),
    ("whoxy", 200, b'{"status": 0, "status_reason": "Insufficient credits in your account"}'),
    ("whoisfreaks", 413, b'{"status": false, "error": {"message": "Insufficient credits"}}'),
])
def test_quota_error_detected(name, status, body):
    assert get(name).is_quota(status, body)


@respx.mock
async def test_429_retries_then_succeeds(tmp_path, monkeypatch):
    monkeypatch.setenv("WFBENCH_RAW_DIR", str(tmp_path))
    route = respx.get(url__startswith="https://api.whoxy.com/").mock(side_effect=[
        httpx.Response(429), httpx.Response(429), httpx.Response(200, content=fixture_bytes("whoxy"))])
    p = get("whoxy", key="k", backoff=(0, 0, 0), rpm=6000)
    async with httpx.AsyncClient() as c:
        r = await p.lookup(c, "example-from-fixture.com", run_id="t")
    assert r.status == "ok" and route.call_count == 3


@respx.mock
async def test_429_forever_is_quota(tmp_path, monkeypatch):
    monkeypatch.setenv("WFBENCH_RAW_DIR", str(tmp_path))
    respx.get(url__startswith="https://whoisjson.com/").mock(return_value=httpx.Response(429))
    p = get("whoisjson", key="k", backoff=(0, 0, 0), rpm=6000, long_wait=0)
    async with httpx.AsyncClient() as c:
        with pytest.raises(QuotaExhausted):
            await p.lookup(c, "x.com", run_id="t")


@respx.mock
async def test_key_never_in_record(tmp_path, monkeypatch):
    monkeypatch.setenv("WFBENCH_RAW_DIR", str(tmp_path))
    respx.get(url__startswith="https://api.whoxy.com/").mock(
        side_effect=httpx.ConnectError("boom https://api.whoxy.com/?key=secretkey&whois=x.com"))
    p = get("whoxy", key="secretkey", backoff=(0, 0, 0), rpm=6000)
    async with httpx.AsyncClient() as c:
        r = await p.lookup(c, "x.com", run_id="t")
    assert r.status == "error" and "secretkey" not in repr(r)


def test_build_parts():
    env = {"WHOISFREAKS_KEY": "a", "WHOISFREAKS_FREE_KEY": "b", "WHOISXML_KEY": "c",
           "WHOISJSON_KEY": "d", "WHOXY_KEY": "e", "IP2WHOIS_KEY": "f", "VIEWDNS_KEY": "g"}
    a = build("A", env)
    assert [p.name for p in a] == ["whoisfreaks"] and a[0].key == "a" and a[0].rpm == 35
    b = {p.name: p for p in build("B", env)}
    assert set(b) == set(ALL) and b["whoisfreaks"].key == "b" and b["whoisfreaks"].rpm == 10


def test_build_skips_missing_keys():
    assert [p.name for p in build("B", {"WHOXY_KEY": "e"})] == ["whoxy"]
