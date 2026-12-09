"""'www' directly under a public suffix is a hostname, not a registered domain: such sample rows are replaced."""
import json

from wfbench import sample
from wfbench.report import write_report
from wfbench.schema import Record

R = sample.SampleRow


def test_www_directly_under_a_suffix_is_invalid():
    assert sample.excluded_reason("www.gt", "gt")
    assert sample.excluded_reason("www.co.uk", "co.uk")
    assert sample.excluded_reason("www-x.gt", "gt") is None
    assert sample.excluded_reason("example.gt", "gt") is None


def test_build_never_picks_www_under_a_suffix():
    rows = sample.build(["www.gt", "a.gt"], [], quotas={"cctld": 5})
    assert [r.domain for r in rows] == ["a.gt"]


def test_replace_invalid_takes_same_suffix_in_seeded_order():
    tranco = ["www.gt", "a.gt", "b.gt", "c.gt", "x.mo", "y.mo"]
    rows = [R("www.gt", "gt", "cctld", "tranco"), R("a.gt", "gt", "cctld", "tranco"), R("x.mo", "mo", "cctld", "tranco")]
    new, swaps = sample.replace_invalid(rows, tranco)
    assert len(new) == 3 and "www.gt" not in {r.domain for r in new}
    (old, rep), = swaps
    assert old.domain == "www.gt" and rep.suffix == "gt" and rep.domain in {"b.gt", "c.gt"}
    assert sample.replace_invalid(rows, tranco) == (new, swaps)  # deterministic


def test_replace_invalid_falls_back_to_same_group():
    tranco = ["www.va", "x.mo", "y.mo", "z.com"]
    rows = [R("www.va", "va", "cctld", "tranco"), R("x.mo", "mo", "cctld", "tranco")]
    new, swaps = sample.replace_invalid(rows, tranco)
    assert [r.domain for r in new] == ["x.mo", "y.mo"]
    assert swaps[0][1].group == "cctld"


def test_report_scores_only_domains_in_the_sample(tmp_path):
    (tmp_path / "results").mkdir()
    (tmp_path / "data").mkdir()
    (tmp_path / "results/domains.csv").write_text("domain,suffix,group,source\na.gt,gt,cctld,tranco\n")
    ts = "2026-12-08T00:00:00+00:00"
    truth = [Record(domain=d, source="none", status="no_answer", fetched_at=ts) for d in ("a.gt", "www.gt")]
    (tmp_path / "data/truth_A.jsonl").write_text("".join(r.to_json() + "\n" for r in truth))
    got = [Record(domain="a.gt", source="whoisfreaks", status="ok", registrar="x", fetched_at=ts),
           Record(domain="www.gt", source="whoisfreaks", status="no_answer", fetched_at=ts)]
    (tmp_path / "data/results_A_whoisfreaks.jsonl").write_text("".join(r.to_json() + "\n" for r in got))
    write_report(tmp_path, "A")
    meta = json.loads((tmp_path / "results/coverage-meta.json").read_text())
    assert meta["truth_sources"] == {"none:no_answer": 1}
    assert meta["providers"]["whoisfreaks"]["n"] == 1
