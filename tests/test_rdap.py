import json
from datetime import date
from pathlib import Path

from wfbench.truth import rdap

FIX = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIX / name).read_text())


def test_rdap_parse_thin():
    r = rdap.parse("github.com", load("rdap_github_com.json"))
    assert r.status == "ok" and r.source == "rdap"
    assert r.registrar == "markmonitor" and r.created == date(2007, 10, 9)
    assert r.expires is not None and r.nameservers and "clienttransferprohibited" in r.statuses
    assert r.registrant_country is None and r.registrant_org_present is None


def test_rdap_registrar_link():
    assert rdap.registrar_link(load("rdap_github_com.json")).startswith("https://rdap.markmonitor.com/")


def test_rdap_registrant_from_registrar():
    r = rdap.parse("github.com", load("rdap_registrar_markmonitor.json"), source="rdap+registrar")
    assert r.registrant_country == "US"
    assert r.registrant_org_present is False  # "REDACTED FOR PRIVACY" is not an org


def test_bootstrap():
    b = rdap.Bootstrap.load({"services": [[["com", "net"], ["https://rdap.verisign.com/com/v1/"]]]})
    assert b.server_for("com") == "https://rdap.verisign.com/com/v1/" and b.server_for("de") is None


def test_rdap_not_found_body():
    assert rdap.parse("x.com", {"errorCode": 404, "title": "Not Found"}).status == "no_answer"
