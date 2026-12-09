"""Head-to-head list: one domain per TLD, 500 TLDs: every ccTLD, every legacy gTLD, new gTLDs fill the rest."""
from wfbench.sample import SampleRow, per_tld


def rows():
    out = []
    for i in range(30):
        out += [SampleRow(f"a{i}.cc{i}", f"cc{i}", "cctld", "tranco"), SampleRow(f"b{i}.cc{i}", f"cc{i}", "cctld", "tranco")]
    for t in ("com", "net", "org"):
        out += [SampleRow(f"x.{t}", t, "legacy_gtld", "tranco"), SampleRow(f"y.{t}", t, "legacy_gtld", "tranco")]
    for i in range(40):
        out.append(SampleRow(f"n.g{i}", f"g{i}", "new_gtld", "tranco"))
    out.append(SampleRow("bbc.co.uk", "co.uk", "sld", "tranco"))
    return out


def test_one_domain_per_tld_all_cctlds_and_legacy_then_new_gtlds():
    s = per_tld(rows(), answered=set(), n=50)
    assert len(s) == 50 and len({r.suffix for r in s}) == 50
    assert {r.suffix for r in s if r.group == "cctld"} == {f"cc{i}" for i in range(30)}
    assert {r.suffix for r in s if r.group == "legacy_gtld"} == {"com", "net", "org"}
    assert sum(r.group == "new_gtld" for r in s) == 17 and not any(r.group == "sld" for r in s)


def test_prefers_a_domain_the_registry_answered():
    s = per_tld(rows(), answered={"b3.cc3", "y.net", "n.g39"}, n=50)
    picked = {r.suffix: r.domain for r in s}
    assert picked["cc3"] == "b3.cc3" and picked["net"] == "y.net" and picked.get("g39") == "n.g39"


def test_same_seed_same_list():
    assert per_tld(rows(), answered=set(), n=50) == per_tld(rows(), answered=set(), n=50)


def test_cli_writes_head_to_head_list(tmp_path):
    import json
    from wfbench.__main__ import main
    from wfbench.sample import read, write
    (tmp_path / "results").mkdir()
    (tmp_path / "data").mkdir()
    write(rows(), tmp_path / "results/domains.csv")
    (tmp_path / "data/truth_A.jsonl").write_text(json.dumps({"domain": "b3.cc3", "source": "rdap", "status": "ok"}) + "\n")
    assert main(["head-to-head-list", "--n", "50"], root=tmp_path) == 0
    out = read(tmp_path / "results/head-to-head-domains.csv")
    assert len(out) == 50 and "b3.cc3" in {r.domain for r in out}
