import csv

from wfbench.nscheck import classify, write_check
from wfbench.schema import Record


def test_classify_compares_with_live_dns_then_tld_servers():
    live, tld = {"ns1.site.io", "ns2.site.io"}, {"a.nic.io", "b.nic.io"}
    assert classify({"ns1.site.io"}, live, tld) == "match"
    assert classify({"a.nic.io", "b.nic.io"}, live, tld) == "tld_servers"
    assert classify({"ns9.other.net"}, live, tld) == "other"
    assert classify(set(), live, tld) is None  # no nameservers in the answer
    assert classify({"ns1.site.io"}, set(), tld) is None  # nothing live to compare with


def _setup(tmp_path):
    (tmp_path / "results").mkdir()
    (tmp_path / "data").mkdir()
    truth = [Record(domain="a.io", source="none", status="no_answer"),
             Record(domain="b.io", source="none", status="no_answer"),
             Record(domain="c.io", source="none", status="no_answer"),
             Record(domain="d.io", source="rdap", status="ok", registrar="r")]
    got = [Record(domain="a.io", source="x", status="ok", nameservers=frozenset({"NS1.A.IO."})),
           Record(domain="b.io", source="x", status="ok", nameservers=frozenset({"a.nic.io"})),
           Record(domain="c.io", source="x", status="error"),
           Record(domain="d.io", source="x", status="ok", nameservers=frozenset({"zzz.net"}))]
    (tmp_path / "data/truth_B.jsonl").write_text("\n".join(r.to_json() for r in truth) + "\n")
    (tmp_path / "data/results_B_x.jsonl").write_text("\n".join(r.to_json() for r in got) + "\n")


def fake_resolve(name):
    return {"a.io": {"ns1.a.io"}, "b.io": {"ns1.b.io"}, "c.io": {"ns1.c.io"}, "io": {"a.nic.io"}}.get(name, set())


def test_write_check_counts_only_no_official_source_domains(tmp_path):
    _setup(tmp_path)
    path = write_check(tmp_path, "B", resolve=fake_resolve, checked_at="2026-12-09T16:00:00+00:00")
    rows = list(csv.DictReader(path.open()))
    assert len(rows) == 1
    r = rows[0]
    assert r["provider"] == "x" and r["domains"] == "3"
    assert r["answered"] == "2" and r["checkable"] == "2"
    assert r["match_live_dns"] == "1" and r["tld_servers"] == "1" and r["other"] == "0"
    assert r["checked_at"] == "2026-12-09T16:00:00+00:00"


def test_write_check_publishes_no_domain_names(tmp_path):
    _setup(tmp_path)
    text = write_check(tmp_path, "B", resolve=fake_resolve, checked_at="t").read_text()
    assert "a.io" not in text and "b.io" not in text and "ns1" not in text


def test_cli_ns_check_writes_the_csv(tmp_path, monkeypatch):
    import wfbench.nscheck as nscheck
    from wfbench.__main__ import main
    _setup(tmp_path)
    monkeypatch.setattr(nscheck, "resolve_ns", fake_resolve)
    assert main(["ns-check", "--test", "head-to-head"], root=tmp_path) == 0
    assert (tmp_path / "results/head-to-head-no-official-ns-check.csv").exists()
