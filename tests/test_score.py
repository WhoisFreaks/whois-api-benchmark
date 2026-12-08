from datetime import date

from wfbench.report import aggregate
from wfbench.schema import Record
from wfbench.score import compare


def rec(source="rdap", status="ok", **kw):
    base = dict(domain="x.com", source=source, status=status, registrar="markmonitor",
                created=date(2007, 10, 9), expires=date(2028, 10, 9), nameservers=frozenset({"a.ns"}),
                statuses=frozenset({"clienttransferprohibited"}))
    base.update(kw)
    return Record(**base)


def test_field_absent_in_truth_not_counted():
    s = compare(rec(expires=None), rec(source="p", expires=date(2030, 1, 1)))
    assert s.fields["expires"].match is None and s.fields["expires"].present is None


def test_missing_in_provider_hurts_completeness_not_accuracy():
    s = compare(rec(), rec(source="p", registrar=None))
    assert s.fields["registrar"].present is False and s.fields["registrar"].match is None


def test_status_subset_match():
    t = rec(statuses=frozenset({"clienttransferprohibited"}))
    g = rec(source="p", statuses=frozenset({"clienttransferprohibited", "clientdeleteprohibited"}))
    assert compare(t, g).fields["statuses"].match is True
    assert compare(g, t).fields["statuses"].match is False


def test_fresh():
    assert compare(rec(), rec(source="p")).fresh is True
    assert compare(rec(), rec(source="p", expires=date(2027, 10, 9))).fresh is False


def test_no_official_source_bucket():
    s = compare(Record.empty("x.zz", "none"), rec(source="p"))
    assert s.bucket == "no_official" and s.answered and s.fields["registrar"].match is None
    assert s.fields["registrar"].present is True


def test_not_run_excluded():
    assert compare(rec(), Record.empty("x.com", "p", status="not_run")).ran is False


def _scores(counts):
    out = []
    for sfx, n in counts.items():
        for i in range(n):
            d = f"d{i}.{sfx}"
            out.append(compare(rec(domain=d), rec(domain=d, source="p", cached=(i % 2 == 0))))
    return out


def test_small_tld_hidden():
    rows = aggregate("p", _scores({"io": 12, "tv": 9}), {f"d{i}.{s}": ("cctld", s) for s in ("io", "tv") for i in range(12)})
    assert {r.key for r in rows if r.level == "tld"} == {"io"}


def test_cached_share_reported():
    rows = aggregate("p", _scores({"io": 10}), {f"d{i}.io": ("cctld", "io") for i in range(10)})
    top = next(r for r in rows if r.level == "all")
    assert top.n == 10 and top.cached_share == 0.5 and top.answer_rate == 1.0
