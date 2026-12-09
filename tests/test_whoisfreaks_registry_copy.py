"""WhoisFreaks returns the registry's copy in registry_data. METHOD.md: when an API returns both a registry
and a registrar copy, the registry copy is used, as the WhoisXML reader already does."""
import json
from datetime import date

from wfbench.providers import get


def body(top: dict, registry: dict | None) -> bytes:
    d = {"status": True, "domain_name": "cmonbae.com", "domain_registered": "yes", **top}
    if registry is not None:
        d["registry_data"] = {"domain_name": "CMONBAE.COM", "domain_registered": "yes", **registry}
    return json.dumps(d).encode()


REGISTRY = {"create_date": "2026-01-19", "update_date": "2026-01-19", "expiry_date": "2027-01-19",
            "domain_registrar": {"iana_id": "1861", "registrar_name": "Porkbun LLC"},
            "name_servers": ["davina.ns.cloudflare.com", "coby.ns.cloudflare.com"],
            "domain_status": ["clientdeleteprohibited"]}


def test_registrar_read_from_registry_copy_when_top_level_has_none():
    rec = get("whoisfreaks").parse("cmonbae.com", 200, body({"create_date": "2026-01-19"}, REGISTRY))
    assert rec.registrar == "porkbun"


def test_registry_copy_wins_over_registrar_copy():
    top = {"create_date": "2026-01-20", "domain_registrar": {"registrar_name": "Reseller Ltd"},
           "name_servers": ["ns1.other.net"]}
    rec = get("whoisfreaks").parse("cmonbae.com", 200, body(top, REGISTRY))
    assert rec.registrar == "porkbun" and rec.created == date(2026, 1, 19)
    assert rec.nameservers == frozenset({"davina.ns.cloudflare.com", "coby.ns.cloudflare.com"})


def test_top_level_used_when_there_is_no_registry_copy():
    top = {"create_date": "2020-05-01", "domain_registrar": {"registrar_name": "DENIC eG"}}
    rec = get("whoisfreaks").parse("x.de", 200, body(top, None))
    assert rec.registrar == "denic eg" and rec.created == date(2020, 5, 1)


def test_contacts_still_come_from_the_top_level():
    top = {"registrant_contact": {"country_code": "US", "company": "Private by Design, LLC"}}
    rec = get("whoisfreaks").parse("cmonbae.com", 200, body(top, REGISTRY))
    assert rec.registrant_country == "US"
