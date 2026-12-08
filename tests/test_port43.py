from datetime import date
from pathlib import Path

from wfbench.truth import port43

FIX = Path(__file__).parent / "fixtures"


def load_text(name):
    return (FIX / name).read_text(encoding="utf-8", errors="replace")


def test_port43_de_no_dates():
    r = port43.parse("spiegel.de", load_text("port43_spiegel_de.txt"))
    assert r.status == "ok" and r.expires is None and r.created is None
    assert r.nameservers == frozenset({f"pns10{i}.cloudns.net" for i in range(1, 5)})
    assert r.updated == date(2021, 7, 26) and r.statuses == frozenset({"connect"})


def test_port43_uk_blocks():
    r = port43.parse("bbc.co.uk", load_text("port43_bbc_co_uk.txt"))
    assert r.registrar == "british broadcasting"
    assert r.created is None  # Nominet says "before Aug-1996", not a date
    assert r.expires == date(2034, 12, 13) and r.updated == date(2025, 10, 29)
    assert "dns0.bbc.co.uk" in r.nameservers and len(r.nameservers) == 8


def test_port43_icann_style():
    r = port43.parse("socket.io", load_text("port43_socket_io.txt"))
    assert r.registrar == "markmonitor" and r.created == date(2010, 4, 18)
    assert r.expires == date(2027, 4, 18) and r.registrant_country == "US"
    assert r.registrant_org_present is True and "clienttransferprohibited" in r.statuses


def test_port43_notfound():
    assert port43.parse("nope.io", load_text("port43_notfound.txt")).status == "no_answer"


def test_iana_referral():
    assert port43.parse_iana_referral("refer:        whois.nic.io\n\ndomain: IO\n") == "whois.nic.io"
    assert port43.parse_iana_referral("domain: XX\n") is None
