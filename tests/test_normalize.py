from datetime import date

from wfbench.normalize import country, nameservers, parse_date, registrar, statuses, to_alabel


def test_alabel():
    assert to_alabel("Bücher.DE.") == "xn--bcher-kva.de"


def test_alabel_ascii_passthrough():
    assert to_alabel(" Example.COM ") == "example.com"


def test_dates():
    for s in ["2007-10-09T18:20:50Z", "2007-10-09", "09-Oct-2007", "2007.10.09",
              "09/10/2007 18:20:50", "2007-10-09 18:20:50+00:00"]:
        assert parse_date(s) == date(2007, 10, 9), s


def test_dates_empty():
    assert parse_date("") is None and parse_date(None) is None and parse_date("n/a") is None


def test_registrar():
    assert registrar("MarkMonitor, Inc.") == registrar("markmonitor inc") == "markmonitor"


def test_ns():
    assert nameservers(["NS1.Example.COM.", "ns2.example.com 192.0.2.1"]) == frozenset(
        {"ns1.example.com", "ns2.example.com"})


def test_status():
    assert statuses(["clientTransferProhibited https://icann.org/epp#clientTransferProhibited",
                     "client transfer prohibited"]) == frozenset({"clienttransferprohibited"})


def test_country():
    assert country("United States") == "US" and country("de") == "DE"
    assert country("REDACTED FOR PRIVACY") is None
