"""Final-review fixes: crash safety (C1), auth errors (I9), rate-limit handling (I3)."""
import httpx
import pytest
import respx

from wfbench import runner
from wfbench.normalize import nameservers, statuses, to_alabel
from wfbench.providers import AuthError, QuotaExhausted, get
from wfbench.truth import rdap


@pytest.fixture(autouse=True)
def raw(tmp_path, monkeypatch):
    monkeypatch.setenv("WFBENCH_RAW_DIR", str(tmp_path / "raw"))


@pytest.mark.parametrize("name,body", [
    ("whoisjson", {"registrar": "X", "created": "2020-01-01"}),
    ("ip2whois", {"registrar": "X", "create_date": "2020-01-01"}),
    ("whoisfreaks", {"domain_registrar": "X", "create_date": "2020-01-01"}),
    ("whoxy", {"status": 1, "domain_registrar": "X", "create_date": "2020-01-01"}),
    ("whoisxml", {"WhoisRecord": {"nameServers": "ns1.a.com", "createdDate": "2020-01-01"}}),
])
def test_unexpected_shapes_do_not_crash(name, body):
    import json
    r = get(name).parse("x.com", 200, json.dumps(body).encode())
    assert r.status in ("ok", "no_answer")


@respx.mock
async def test_parse_exception_becomes_error_record(monkeypatch):
    p = get("whoxy", key="k", backoff=(0,), rpm=6000)
    monkeypatch.setattr(p, "parse", lambda *a: 1 / 0)
    respx.get(url__startswith="https://api.whoxy.com/").mock(return_value=httpx.Response(200, json={}))
    async with httpx.AsyncClient() as c:
        r = await p.lookup(c, "x.com", run_id="t")
    assert r.status == "error" and r.error == "parse:ZeroDivisionError"


def test_normalizers_accept_strings_and_bad_labels():
    assert nameservers("ns1.a.com") == frozenset({"ns1.a.com"})
    assert statuses("ok") == frozenset({"ok"})
    assert nameservers(["ns1.a.com", "bad\u0000label.\udcff.com"]) == frozenset({"ns1.a.com"})


def test_rdap_odd_shapes():
    body = {"objectClassName": "domain", "events": None, "status": None, "nameservers": None,
            "entities": [{"roles": ["registrant"], "vcardArray": ["vcard", [["adr", {}, "text"]]]},
                         {"roles": ["registrar"], "vcardArray": ["vcard", [["fn", {}, "text", ["A", "B"]]]]}]}
    r = rdap.parse("x.com", body)
    assert r.status in ("ok", "no_answer") and r.registrant_country is None


@respx.mock
async def test_401_raises_auth_error():
    respx.get(url__startswith="https://api.ip2whois.com/").mock(return_value=httpx.Response(401, json={}))
    async with httpx.AsyncClient() as c:
        with pytest.raises(AuthError):
            await get("ip2whois", key="k", backoff=(0,), rpm=6000).lookup(c, "x.com", run_id="t")


async def test_auth_error_stops_provider_with_not_run(tmp_path):
    class P:
        name = "p"

        async def lookup(self, client, domain, run_id="t"):
            raise AuthError("p")

    out = tmp_path / "r.jsonl"
    async with httpx.AsyncClient() as c:
        counts = await runner.run_provider(P(), ["a.com", "b.com"], out, c, "t")
    assert counts["not_run"] == 2 and "auth" in out.read_text()


@respx.mock
async def test_429_waits_long_once_before_quota(monkeypatch):
    slept = []

    async def fake_sleep(s):
        slept.append(s)

    monkeypatch.setattr("wfbench.providers.base.asyncio.sleep", fake_sleep)
    route = respx.get(url__startswith="https://api.whoxy.com/").mock(side_effect=[
        httpx.Response(429), httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(429),
        httpx.Response(429), httpx.Response(200, json={"status": 1, "create_date": "2020-01-01",
                                                       "name_servers": ["ns1.a.com"]})])
    p = get("whoxy", key="k", backoff=(1, 2, 3), rpm=6000, long_wait=61)
    async with httpx.AsyncClient() as c:
        r = await p.lookup(c, "x.com", run_id="t")
    assert r.status == "ok" and route.call_count == 5
    assert 7 in slept and 61 in slept


@respx.mock
async def test_429_after_long_wait_is_quota(monkeypatch):
    async def fake_sleep(s):
        pass

    monkeypatch.setattr("wfbench.providers.base.asyncio.sleep", fake_sleep)
    respx.get(url__startswith="https://whoisjson.com/").mock(return_value=httpx.Response(429))
    async with httpx.AsyncClient() as c:
        with pytest.raises(QuotaExhausted):
            await get("whoisjson", key="k", backoff=(0, 0), rpm=6000, long_wait=1).lookup(c, "x.com", run_id="t")


def test_idna2008():
    assert to_alabel("straße.de") == "xn--strae-oqa.de"
