from datetime import date

from wfbench.schema import Record
from wfbench.score import compare


def rec(domain="uchar.uz", source="rdap", **kw):
    base = dict(domain=domain, source=source, status="ok", registrar="uzinfocom",
                created=date(2016, 2, 16), expires=date(2027, 5, 3), nameservers=frozenset({"ns1.example.uz"}),
                statuses=frozenset({"ok"}))
    base.update(kw)
    return Record(**base)


def test_far_future_registry_expiry_is_not_counted():
    # .uz RDAP gives 2100-01-01 for reserved domains; its port 43 WHOIS shows "Expiration Date: -"
    s = compare(rec(expires=date(2100, 1, 1)), rec(source="p", expires=None))
    assert s.fields["expires"].present is None and s.fields["expires"].match is None


def test_far_future_provider_expiry_is_not_counted():
    s = compare(rec(), rec(source="p", expires=date(9999, 12, 31)))
    assert s.fields["expires"].present is False and s.fields["expires"].match is None


def test_real_expiry_still_scored():
    s = compare(rec(expires=date(2099, 12, 31)), rec(source="p", expires=date(2099, 12, 31)))
    assert s.fields["expires"].match is True


def test_uz_reserved_matches_rdap_inactive():
    # the .uz registry reports the same reserved domain as "inactive" over RDAP and "RESERVED" over port 43
    t = rec(statuses=frozenset({"inactive"}))
    g = rec(source="p", statuses=frozenset({"reserved"}))
    assert compare(t, g).fields["statuses"].match is True


def test_reserved_does_not_match_inactive_elsewhere():
    t = rec(domain="example.com", statuses=frozenset({"inactive"}))
    g = rec(domain="example.com", source="p", statuses=frozenset({"reserved"}))
    assert compare(t, g).fields["statuses"].match is False


def test_uz_reserved_domain_scores_fresh():
    t = rec(expires=date(2100, 1, 1), updated=date(2026, 2, 26), statuses=frozenset({"inactive"}))
    g = rec(source="p", expires=None, updated=date(2026, 2, 26), statuses=frozenset({"reserved"}))
    assert compare(t, g).fresh is True
