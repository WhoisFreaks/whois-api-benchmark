import json
from datetime import date
from pathlib import Path

from wfbench.report import write_report
from wfbench.schema import Record


def test_outputs_have_no_domain_names(tmp_path):
    (tmp_path / "results").mkdir()
    (tmp_path / "data").mkdir()
    rows = ["domain,suffix,group,source"] + [f"site{i}.io,io,cctld,tranco" for i in range(12)]
    (tmp_path / "results/subset_b.csv").write_text("\n".join(rows) + "\n")
    t = [Record(domain=f"site{i}.io", source="port43", status="ok", registrar="r", created=date(2020, 1, 1))
         for i in range(12)]
    g = [Record(domain=f"site{i}.io", source="whoxy", status="ok", registrar="r", created=date(2020, 1, 1),
                registrant_country="US", latency_ms=100 + i) for i in range(12)]
    (tmp_path / "data/truth_B.jsonl").write_text("\n".join(r.to_json() for r in t) + "\n")
    (tmp_path / "data/results_B_whoxy.jsonl").write_text("\n".join(r.to_json() for r in g) + "\n")
    write_report(tmp_path, "B")
    out = tmp_path / "results/part_B"
    names = {p.name for p in out.iterdir()}
    assert {"summary.md", "by_group.csv", "by_tld.csv", "meta.json"} <= names
    for f in out.iterdir():
        text = f.read_text()
        assert "site1.io" not in text and "site11" not in text
    meta = json.loads((out / "meta.json").read_text())
    assert meta["providers"]["whoxy"]["n"] == 12
    assert "—" not in (out / "summary.md").read_text()
