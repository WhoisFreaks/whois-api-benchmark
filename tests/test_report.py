import json
from datetime import date
from pathlib import Path

from wfbench.report import write_report
from wfbench.schema import Record


def test_outputs_have_no_domain_names(tmp_path):
    (tmp_path / "results").mkdir()
    (tmp_path / "data").mkdir()
    rows = ["domain,suffix,group,source"] + [f"site{i}.io,io,cctld,tranco" for i in range(12)]
    (tmp_path / "results/head-to-head-domains.csv").write_text("\n".join(rows) + "\n")
    t = [Record(domain=f"site{i}.io", source="port43", status="ok", registrar="r", created=date(2020, 1, 1))
         for i in range(12)]
    g = [Record(domain=f"site{i}.io", source="whoxy", status="ok", registrar="r", created=date(2020, 1, 1),
                registrant_country="US", latency_ms=100 + i) for i in range(12)]
    (tmp_path / "data/truth_B.jsonl").write_text("\n".join(r.to_json() for r in t) + "\n")
    (tmp_path / "data/results_B_whoxy.jsonl").write_text("\n".join(r.to_json() for r in g) + "\n")
    write_report(tmp_path, "B")
    out = tmp_path / "results"
    names = {p.name for p in out.iterdir()}
    assert {"summary.md", "head-to-head-by-type.csv", "head-to-head-by-tld.csv", "head-to-head-meta.json"} <= names
    assert not any(p.is_dir() for p in out.iterdir())  # one flat folder, no per-test subfolders
    for f in out.iterdir():
        if f.name == "head-to-head-domains.csv":
            continue
        text = f.read_text()
        assert "site1.io" not in text and "site11" not in text
    meta = json.loads((out / "head-to-head-meta.json").read_text())
    assert meta["providers"]["whoxy"]["n"] == 12
    summary = (out / "summary.md").read_text()
    assert "—" not in summary and "Part B" not in summary and "Head-to-head test" in summary


def test_meta_gives_no_keys_or_account_counts(tmp_path):
    (tmp_path / "results").mkdir()
    (tmp_path / "data").mkdir()
    (tmp_path / "results/head-to-head-domains.csv").write_text("domain,suffix,group,source\na.io,io,cctld,tranco\n")
    (tmp_path / "data/truth_B.jsonl").write_text(Record(domain="a.io", source="port43", status="ok", registrar="r").to_json() + "\n")
    (tmp_path / "data/results_B_whoxy.jsonl").write_text(Record(domain="a.io", source="whoxy", status="ok", registrar="r").to_json() + "\n")
    (tmp_path / ".env").write_text("WHOXY_KEY=secret-1,secret-2\nWHOXY_KEY_3=secret-3\n")
    write_report(tmp_path, "B")
    text = (tmp_path / "results/head-to-head-meta.json").read_text()
    assert "account" not in text and "secret" not in text


def _one_domain_per_tld(tmp_path):
    """Head-to-head shape: one domain per TLD; .io and .de answered by the registry, .zz has no official source."""
    (tmp_path / "results").mkdir()
    (tmp_path / "data").mkdir()
    (tmp_path / "results/head-to-head-domains.csv").write_text(
        "domain,suffix,group,source\na.io,io,cctld,tranco\nb.de,de,cctld,tranco\nc.zz,zz,cctld,tranco\n")
    t = [Record(domain="a.io", source="rdap", status="ok", expires=date(2030, 1, 1), statuses=["active"]),
         Record(domain="b.de", source="port43", status="ok", expires=date(2030, 1, 1), statuses=["active"]),
         Record(domain="c.zz", source="none", status="ok")]
    g = [Record(domain="a.io", source="whoxy", status="ok", expires=date(2030, 1, 1), statuses=["active"]),
         Record(domain="b.de", source="whoxy", status="ok", expires=date(2030, 1, 1), statuses=["hold"]),
         Record(domain="c.zz", source="whoxy", status="ok", registrar="r")]
    (tmp_path / "data/truth_B.jsonl").write_text("\n".join(r.to_json() for r in t) + "\n")
    (tmp_path / "data/results_B_whoxy.jsonl").write_text("\n".join(r.to_json() for r in g) + "\n")
    write_report(tmp_path, "B")
    import csv
    return list(csv.DictReader((tmp_path / "results/head-to-head-by-tld.csv").open()))


def test_head_to_head_writes_a_row_for_every_tld(tmp_path):
    rows = _one_domain_per_tld(tmp_path)
    keys = {(r["level"], r["key"]) for r in rows}
    assert {("tld", "io"), ("tld", "de"), ("tld_no_official", "zz")} <= keys


def test_tld_rows_show_which_freshness_field_lagged(tmp_path):
    rows = {r["key"]: r for r in _one_domain_per_tld(tmp_path)}
    de = rows["de"]
    assert float(de["freshness"]) == 0.0
    assert float(de["fresh_expires"]) == 1.0 and float(de["fresh_statuses"]) == 0.0
