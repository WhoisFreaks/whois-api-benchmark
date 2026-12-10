"""Registry statuses: when RDAP is the source, the registry's port 43 statuses count as correct too."""
import json
from datetime import date

import httpx
import respx

from wfbench.ratelimit import HostLimiter
from wfbench.schema import Record
from wfbench.score import compare
from wfbench.truth import fetch, port43
from wfbench.truth.rdap import Bootstrap

BOOT = Bootstrap.load({"services": [[["ht"], ["https://rdap.nic.ht/"]]]})
RDAP = {
    "objectClassName": "domain", "ldhName": "fullbrig.ht",
    "status": ["client transfer prohibited", "ds automation disabled", "ns automation disabled"],
    "events": [{"eventAction": "registration", "eventDate": "2020-01-02T00:00:00Z"},
               {"eventAction": "expiration", "eventDate": "2027-01-02T00:00:00Z"}],
    "nameservers": [{"objectClassName": "nameserver", "ldhName": "ns1.example.net"}],
}
PORT43 = "Domain Name: fullbrig.ht\nDomain Status: active\nDomain Status: clientTransferProhibited\n"


def rec(**kw):
    base = dict(domain="fullbrig.ht", source="rdap", status="ok", created=date(2020, 1, 2),
                expires=date(2027, 1, 2), nameservers=frozenset({"ns1.example.net"}))
    return Record(**{**base, **kw})


RDAP_SET = frozenset({"clienttransferprohibited", "dsautomationdisabled", "nsautomationdisabled"})


def test_alt_statuses_round_trip():
    r = rec(alt_statuses=frozenset({"ok", "clienttransferprohibited"}))
    assert Record.from_json(r.to_json()).alt_statuses == r.alt_statuses


def test_old_truth_files_without_alt_statuses_still_load():
    line = json.dumps({"domain": "a.ht", "source": "rdap", "status": "ok", "statuses": ["ok"]})
    assert Record.from_json(line).alt_statuses == frozenset()


def test_statuses_match_port43_when_rdap_adds_flags():
    truth = rec(statuses=RDAP_SET, alt_statuses=frozenset({"ok", "clienttransferprohibited"}))
    got = rec(source="whoisfreaks", statuses=frozenset({"ok", "clienttransferprohibited"}))
    assert compare(truth, got).fields["statuses"].match is True
    assert compare(truth, got).fresh is True


def test_statuses_still_match_rdap():
    truth = rec(statuses=RDAP_SET, alt_statuses=frozenset({"ok", "clienttransferprohibited"}))
    got = rec(source="p", statuses=RDAP_SET)
    assert compare(truth, got).fields["statuses"].match is True


def test_statuses_matching_neither_source_fail():
    truth = rec(statuses=RDAP_SET, alt_statuses=frozenset({"ok", "clienttransferprohibited"}))
    got = rec(source="p", statuses=frozenset({"ok"}))
    assert compare(truth, got).fields["statuses"].match is False


def test_without_port43_statuses_rdap_alone_decides():
    truth = rec(statuses=RDAP_SET)
    got = rec(source="p", statuses=frozenset({"ok", "clienttransferprohibited"}))
    assert compare(truth, got).fields["statuses"].match is False


@respx.mock
async def test_fetch_adds_port43_statuses_to_rdap_truth(tmp_path, monkeypatch):
    monkeypatch.setenv("WFBENCH_RAW_DIR", str(tmp_path))
    respx.get("https://rdap.nic.ht/domain/fullbrig.ht").mock(return_value=httpx.Response(200, json=RDAP))
    asked = []

    async def fake_query(host, domain, timeout=15.0):
        asked.append((host, domain))
        return PORT43

    monkeypatch.setattr(port43, "query", fake_query)
    async with httpx.AsyncClient() as c:
        r = await fetch("fullbrig.ht", client=c, bootstrap=BOOT, limiter=HostLimiter(0),
                        whois_servers={"ht": "whois.nic.ht"}, run_id="t")
    assert r.source == "rdap" and r.statuses == RDAP_SET
    assert r.alt_statuses == frozenset({"ok", "clienttransferprohibited"})
    assert asked == [("whois.nic.ht", "fullbrig.ht")]


@respx.mock
async def test_fetch_keeps_rdap_answer_when_port43_fails(tmp_path, monkeypatch):
    monkeypatch.setenv("WFBENCH_RAW_DIR", str(tmp_path))
    respx.get("https://rdap.nic.ht/domain/fullbrig.ht").mock(return_value=httpx.Response(200, json=RDAP))

    async def down(host, domain, timeout=15.0):
        raise TimeoutError

    monkeypatch.setattr(port43, "query", down)
    async with httpx.AsyncClient() as c:
        r = await fetch("fullbrig.ht", client=c, bootstrap=BOOT, limiter=HostLimiter(0),
                        whois_servers={"ht": "whois.nic.ht"}, run_id="t")
    assert r.status == "ok" and r.statuses == RDAP_SET and r.alt_statuses == frozenset()


async def test_backfill_adds_port43_statuses_to_stored_rdap_truth(tmp_path, monkeypatch):
    from wfbench.truth import add_port43_statuses
    monkeypatch.setenv("WFBENCH_RAW_DIR", str(tmp_path / "raw"))
    path = tmp_path / "truth_B.jsonl"
    rows = [rec(statuses=RDAP_SET),
            rec(domain="a.zz", source="port43", statuses=frozenset({"ok"})),
            rec(domain="b.ht", status="error", statuses=frozenset())]
    path.write_text("".join(r.to_json() + "\n" for r in rows))
    asked = []

    async def fake_query(host, domain, timeout=15.0):
        asked.append(domain)
        return PORT43

    monkeypatch.setattr(port43, "query", fake_query)
    n = await add_port43_statuses(path, {"ht": "whois.nic.ht", "zz": "whois.nic.zz"}, HostLimiter(0), "t")
    out = [Record.from_json(line) for line in path.read_text().splitlines()]
    assert n == 1 and asked == ["fullbrig.ht"]  # only the RDAP answer that worked
    assert out[0].alt_statuses == frozenset({"ok", "clienttransferprohibited"})
    assert out[0].statuses == RDAP_SET and out[1] == rows[1] and out[2] == rows[2]


def test_cli_port43_statuses_updates_the_truth_file(tmp_path, monkeypatch):
    from wfbench.__main__ import main
    monkeypatch.setenv("WFBENCH_RAW_DIR", str(tmp_path / "raw"))
    (tmp_path / "data").mkdir()
    path = tmp_path / "data/truth_B.jsonl"
    path.write_text(rec(statuses=RDAP_SET).to_json() + "\n")
    (tmp_path / "data/whois-servers.json").write_text(json.dumps({"ht": "whois.nic.ht"}))

    async def fake_query(host, domain, timeout=15.0):
        return PORT43

    monkeypatch.setattr(port43, "query", fake_query)
    assert main(["port43-statuses", "--test", "head-to-head"], root=tmp_path) == 0
    assert Record.from_json(path.read_text()).alt_statuses == frozenset({"ok", "clienttransferprohibited"})
