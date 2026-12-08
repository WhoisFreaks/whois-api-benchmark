import hashlib
from collections import Counter
from pathlib import Path

import pytest

from wfbench.sample import QUOTAS, build, freeze, read_tranco, subset
from wfbench.tlds import group, suffix

FIX = Path(__file__).parent / "fixtures"


def tranco():
    return read_tranco((FIX / "tranco_sample.txt").read_text().splitlines())


def crtsh():
    return (FIX / "crtsh_sample.txt").read_text().split()


def test_group():
    assert group("github.com") == "legacy_gtld"
    assert group("socket.io") == "cctld"
    assert group("bbc.co.uk") == "sld"
    assert group("example.xyz") == "new_gtld"
    assert group("xn--80ak6aa92e.xn--p1ai") == "cctld"


def test_suffix():
    assert suffix("www.bbc.co.uk") == "co.uk" and suffix("a.b.github.com") == "com"


@pytest.fixture(scope="module")
def rows():
    return build(tranco(), crtsh(), seed=1)


def test_build_respects_quotas_and_caps(rows):
    by_group = Counter(r.group for r in rows)
    for g, q in QUOTAS.items():
        assert by_group[g] <= q
    assert max(Counter(r.suffix for r in rows if r.group == "cctld").values()) <= 30
    assert max(Counter(r.suffix for r in rows if r.group == "new_gtld").values()) <= 10
    assert len({r.domain for r in rows}) == len(rows)


def test_build_registrable_only(rows):
    ds = {r.domain for r in rows}
    assert "deep.example.de" not in ds and not any(d.startswith("*") for d in ds)


def test_crtsh_fills_missing_suffixes(rows):
    assert any(r.source == "crtsh" and r.suffix == "ee" for r in rows)


def test_deterministic():
    assert build(tranco(), crtsh(), seed=1) == build(tranco(), crtsh(), seed=1)


def test_subset_covers_groups(rows):
    s = subset(rows, n=500)
    assert len(s) == 500 and {r.group for r in s} == {"legacy_gtld", "new_gtld", "cctld", "sld"}


def test_freeze_hash(tmp_path):
    p = tmp_path / "d.csv"
    p.write_text("domain\nexample.com\n")
    out = tmp_path / "domains.sha256"
    assert freeze(p, out) == hashlib.sha256(p.read_bytes()).hexdigest()
    assert out.read_text().split()[0] == hashlib.sha256(p.read_bytes()).hexdigest()


def test_group_counts_for_meta(rows):
    c = __import__("wfbench.sample", fromlist=["group_counts"]).group_counts(rows)
    assert sum(c.values()) == len(rows) and set(c) <= {"legacy_gtld", "new_gtld", "cctld", "sld"}
