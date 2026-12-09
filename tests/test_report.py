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


def test_meta_lists_accounts_per_api_without_keys(tmp_path):
    (tmp_path / "results").mkdir()
    (tmp_path / "data").mkdir()
    (tmp_path / "results/head-to-head-domains.csv").write_text("domain,suffix,group,source\na.io,io,cctld,tranco\n")
    (tmp_path / "data/truth_B.jsonl").write_text(Record(domain="a.io", source="port43", status="ok", registrar="r").to_json() + "\n")
    (tmp_path / "data/results_B_whoxy.jsonl").write_text(Record(domain="a.io", source="whoxy", status="ok", registrar="r").to_json() + "\n")
    (tmp_path / ".env").write_text("WHOXY_KEY=secret-1,secret-2\nWHOXY_KEY_3=secret-3\n")
    write_report(tmp_path, "B")
    text = (tmp_path / "results/head-to-head-meta.json").read_text()
    assert json.loads(text)["providers"]["whoxy"]["accounts_available"] == 3 and "secret" not in text
