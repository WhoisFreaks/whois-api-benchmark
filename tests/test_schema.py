from datetime import date

from wfbench.schema import Record


def test_has_data():
    assert not Record.empty("x.com", "p").has_data()


def test_json_roundtrip():
    r = Record(domain="x.com", source="rdap", status="ok", http_status=200, cached=None,
               registrar="markmonitor", created=date(2007, 10, 9), updated=None, expires=None,
               nameservers=frozenset({"a.ns"}), statuses=frozenset({"ok"}),
               registrant_country="US", registrant_org_present=True, latency_ms=12, error=None)
    assert Record.from_json(r.to_json()) == r and r.has_data()
