"""ViewDNS.info adapter (WHOIS API v2) and its 250-domain trial slice of Part B."""
import json
from datetime import date
from pathlib import Path

from wfbench import runner
from wfbench.normalize import registrar
from wfbench.providers import build, get
from wfbench.report import write_report
from wfbench.sample import SampleRow
from wfbench.schema import Record

FIX = Path(__file__).parent / "fixtures"


def _body():
    return (FIX / "provider_viewdns.json").read_bytes()


def test_viewdns_fields():
    r = get("viewdns").parse("example-from-fixture.com", 200, _body())
    assert r.status == "ok"
    assert r.registrar and r.registrar == registrar("Example Registrar, LLC")
    assert r.created == date(1994, 7, 1) and r.updated == date(2024, 1, 22) and r.expires == date(2031, 1, 7)
    assert r.nameservers == frozenset({"lee.ns.cloudflare.com", "sarah.ns.cloudflare.com"})
    assert r.statuses == frozenset({"clientdeleteprohibited", "clienttransferprohibited", "clientupdateprohibited"})
    assert r.registrant_country == "US" and r.registrant_org_present is True


def test_viewdns_request_uses_v2_endpoint_and_key_param():
    url, params, headers = get("viewdns", key="k").request("a.com")
    assert url.startswith("https://api.viewdns.info/whois/v2")
    assert params["apikey"] == "k" and params["domain"] == "a.com" and params["output"] == "json"


def test_viewdns_quota_detected_but_bad_key_is_not_quota():
    p = get("viewdns")
    assert p.is_quota(402, b'{"success":false,"error":{"code":402,"message":"Query limit reached"}}')
    assert p.is_quota(200, b'{"success":false,"error":{"code":403,"message":"You have no API credits remaining"}}')
    assert not p.is_quota(401, b'{"success":false,"error":{"code":401,"message":"Invalid API key."}}')


def test_viewdns_error_body_is_error_not_empty_answer():
    body = b'{"success":false,"error":{"code":500,"message":"Lookup failed"}}'
    r = get("viewdns").parse("a.com", 200, body)
    assert r.status == "error" and "Lookup failed" in (r.error or "")


def test_viewdns_runs_in_part_b_only_with_key():
    assert "viewdns" in [p.name for p in build("B", {"VIEWDNS_KEY": "k"})]
    assert "viewdns" not in [p.name for p in build("B", {})]
    assert "viewdns" not in [p.name for p in build("A", {"VIEWDNS_KEY": "k", "WHOISFREAKS_KEY": "k"})]


def test_capped_provider_gets_a_stratified_slice():
    rows = []
    for g, n in (("legacy_gtld", 100), ("new_gtld", 100), ("cctld", 250), ("sld", 50)):
        rows += [SampleRow(f"d{i}.{g}{i % 25}", f"{g}{i % 25}", g, "tranco") for i in range(n)]
    full = runner.select(rows, limit=None, cap=None)
    capped = runner.select(rows, limit=None, cap=250)
    assert len(full) == 500 and len(capped) == 250 and set(capped) <= set(full)
    by = {r.domain: r.group for r in rows}
    assert sorted(by[d] for d in capped).count("cctld") == 125
    assert runner.select(rows, limit=None, cap=250) == capped  # deterministic
    assert set(runner.select(rows, limit=5, cap=250)) <= set(capped)  # the 5-domain check spends no extra credits


def _rec(d, src):
    return Record(domain=d, source=src, status="ok", registrar="x", created=date(2020, 1, 1),
                  nameservers=frozenset({"ns1.x.com"}), fetched_at="2026-12-08T00:00:00+00:00")


def test_common_row_is_not_shrunk_by_the_capped_provider(tmp_path):
    (tmp_path / "results").mkdir()
    (tmp_path / "data").mkdir()
    lines = ["domain,suffix,group,source"] + [f"d{i}.io,io,cctld,tranco" for i in range(12)]
    (tmp_path / "results/head-to-head-domains.csv").write_text("\n".join(lines) + "\n")
    truth = [_rec(f"d{i}.io", "port43") for i in range(12)]
    (tmp_path / "data/truth_B.jsonl").write_text("\n".join(r.to_json() for r in truth) + "\n")
    for name in ("whoxy", "ip2whois"):
        recs = [_rec(f"d{i}.io", name) for i in range(12)]
        (tmp_path / f"data/results_B_{name}.jsonl").write_text("\n".join(r.to_json() for r in recs) + "\n")
    v = [_rec(f"d{i}.io", "viewdns") for i in range(6)]
    (tmp_path / "data/results_B_viewdns.jsonl").write_text("\n".join(r.to_json() for r in v) + "\n")
    write_report(tmp_path, "B")
    rows = (tmp_path / "results/head-to-head-by-type.csv").read_text().splitlines()
    full = [r for r in rows if ",common,common domains," in r]
    sliced = [r for r in rows if ",common,common domains (trial slice)," in r]
    assert len(full) == 2 and all(",12," in r for r in full)  # whoxy + ip2whois on all 12
    assert len(sliced) == 3 and all(",6," in r for r in sliced)  # everyone on viewdns's 6
    meta = json.loads((tmp_path / "results/head-to-head-meta.json").read_text())
    assert meta["providers"]["viewdns"]["cap"] == 250
