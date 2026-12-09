"""Final-review fixes: Part B group balance (I1), run order and common row (I2), statuses (I5),
UTC dates (I6), WhoisXML registry layer (I7), summary columns and latency (re-graded minors)."""
import json
from collections import Counter
from datetime import date
from pathlib import Path

from wfbench import runner
from wfbench.normalize import parse_date, statuses
from wfbench.providers import get
from wfbench.report import aggregate, write_report
from wfbench.sample import SampleRow, subset
from wfbench.schema import Record
from wfbench.score import compare


def _part_a_shape():
    rows = []
    for s in ["com", "net", "org", "info", "biz"]:
        rows += [SampleRow(f"d{i}.{s}", s, "legacy_gtld", "tranco") for i in range(400)]
    for k in range(250):
        rows += [SampleRow(f"d{i}.ng{k}", f"ng{k}", "new_gtld", "tranco") for i in range(10)]
    for k in range(200):
        rows += [SampleRow(f"d{i}.c{k}", f"c{k}", "cctld", "tranco") for i in range(30)]
    for k in range(50):
        rows += [SampleRow(f"d{i}.s{k}", f"s{k}", "sld", "tranco") for i in range(30)]
    return rows


def test_subset_is_proportional_by_group():
    rows = _part_a_shape()
    s = subset(rows, n=500)
    got = Counter(r.group for r in s)
    total = Counter(r.group for r in rows)
    assert len(s) == 500
    for g in total:
        assert abs(got[g] / 500 - total[g] / len(rows)) < 0.02, (g, got[g])


def test_run_order_is_shuffled_but_deterministic():
    ds = [f"d{i}.com" for i in range(100)]
    a, b = runner.run_order(ds), runner.run_order(ds)
    assert a == b and sorted(a) == sorted(ds) and a != ds


def test_status_active_is_ok_and_commas_split():
    assert statuses(["active"]) == statuses(["ok"]) == frozenset({"ok"})
    assert statuses(["REGISTERED, DELEGATED, VERIFIED"]) == frozenset({"registered", "delegated", "verified"})


def test_dates_converted_to_utc():
    assert parse_date("2007-10-09T01:00:00+05:00") == date(2007, 10, 8)
    assert parse_date("2027-09-30T21:00:00Z") == date(2027, 9, 30)


def test_date_match_allows_one_day():
    t = Record(domain="x.com", source="rdap", status="ok", created=date(2007, 10, 9), registrar="r")
    g1 = Record(domain="x.com", source="p", status="ok", created=date(2007, 10, 10), registrar="r")
    g2 = Record(domain="x.com", source="p", status="ok", created=date(2007, 10, 11), registrar="r")
    assert compare(t, g1).fields["created"].match is True
    assert compare(t, g2).fields["created"].match is False


def test_whoisxml_prefers_registry_layer():
    body = {"WhoisRecord": {"registrarName": "MarkMonitor Inc.", "expiresDate": "2028-10-09T18:20:50Z",
                            "updatedDate": "2024-01-01T00:00:00Z",
                            "registryData": {"expiresDate": "2028-10-09T00:00:00Z",
                                             "updatedDate": "2025-05-05T00:00:00Z",
                                             "nameServers": {"hostNames": ["ns1.a.com"]}}}}
    r = get("whoisxml").parse("x.com", 200, json.dumps(body).encode())
    assert r.updated == date(2025, 5, 5) and r.registrar == "markmonitor"


def _rec(d, src, **kw):
    base = dict(domain=d, source=src, status="ok", registrar="r", created=date(2020, 1, 1))
    base.update(kw)
    return Record(**base)


def test_latency_over_answered_only():
    t = [_rec(f"d{i}.io", "rdap") for i in range(10)]
    g = [_rec(f"d{i}.io", "p", latency_ms=1000) for i in range(5)] + \
        [Record.empty(f"d{i}.io", "p", latency_ms=5) for i in range(5, 10)]
    rows = aggregate("p", [compare(a, b) for a, b in zip(t, g)], {f"d{i}.io": ("cctld", "io") for i in range(10)})
    assert next(r for r in rows if r.level == "all").p50_ms == 1000


def test_summary_has_completeness_and_common_row(tmp_path):
    (tmp_path / "results").mkdir()
    (tmp_path / "data").mkdir()
    lines = ["domain,suffix,group,source"] + [f"d{i}.io,io,cctld,tranco" for i in range(12)]
    (tmp_path / "results/head-to-head-domains.csv").write_text("\n".join(lines) + "\n")
    truth = [_rec(f"d{i}.io", "port43") for i in range(12)]
    (tmp_path / "data/truth_B.jsonl").write_text("\n".join(r.to_json() for r in truth) + "\n")
    a = [_rec(f"d{i}.io", "whoxy") for i in range(12)]
    b = [_rec(f"d{i}.io", "ip2whois") for i in range(8)] + \
        [Record.empty(f"d{i}.io", "ip2whois", status="not_run") for i in range(8, 12)]
    (tmp_path / "data/results_B_whoxy.jsonl").write_text("\n".join(r.to_json() for r in a) + "\n")
    (tmp_path / "data/results_B_ip2whois.jsonl").write_text("\n".join(r.to_json() for r in b) + "\n")
    write_report(tmp_path, "B")
    text = (tmp_path / "results/summary.md").read_text()
    assert "Has registrar" in text and "common domains" in text
    rows = list(Path(tmp_path / "results/head-to-head-by-type.csv").read_text().splitlines())
    common = [r for r in rows if ",common," in r]
    assert len(common) == 2 and all(",8," in r for r in common)
