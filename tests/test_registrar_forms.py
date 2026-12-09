"""Registries publish the registrar in several forms (handle, fn, org, port 43 name line, IANA ID), and some
RDAP servers answer for a parent domain. Retest of 9 Dec: both made the benchmark score correct answers as wrong."""
import json

from wfbench.providers import get
from wfbench.schema import Record
from wfbench.score import compare
from wfbench.truth import port43, rdap


def rdap_body(name, registrar_entity):
    return {"objectClassName": "domain", "ldhName": name, "entities": [registrar_entity],
            "events": [{"eventAction": "registration", "eventDate": "2010-01-01T00:00:00Z"}],
            "nameservers": [{"ldhName": "ns1.example.net"}]}


def entity(handle=None, fn=None, org=None, iana=None):
    card = [["version", {}, "text", "4.0"]]
    if fn:
        card.append(["fn", {}, "text", fn])
    if org:
        card.append(["org", {}, "text", org])
    e = {"objectClassName": "entity", "roles": ["registrar"], "vcardArray": ["vcard", card]}
    if handle:
        e["handle"] = handle
    if iana:
        e["publicIds"] = [{"type": "IANA Registrar ID", "identifier": iana}]
    return e


# --- RDAP answer for a parent domain -------------------------------------------------------------------

def test_rdap_answer_for_parent_domain_is_not_the_domains_record():
    # registro.br answers recife.pe.gov.br with the pe.gov.br record
    body = rdap_body("pe.gov.br", entity(fn="Some Registrar"))
    assert rdap.parse("recife.pe.gov.br", body).status == "no_answer"


def test_rdap_ldhname_compared_without_case_or_trailing_dot():
    body = rdap_body("EXAMPLE.COM.", entity(fn="Some Registrar"))
    assert rdap.parse("example.com", body).status == "ok"


def test_rdap_without_ldhname_is_kept():
    body = rdap_body(None, entity(fn="Some Registrar"))
    del body["ldhName"]
    assert rdap.parse("example.com", body).status == "ok"


# --- every registrar form the registry gives -----------------------------------------------------------

def test_rdap_keeps_handle_fn_and_org_as_registrar_forms():
    # .uz: fn is a person, org is the company
    rec = rdap.parse("albatros.uz", rdap_body("albatros.uz", entity("REGISTRAR-9", "Abdullaev D.Sh.", "Arsenal-D")))
    assert rec.registrar == "abdullaev d sh"
    assert {"registrar 9", "arsenal d"} <= rec.registrar_aliases


def test_rdap_reads_iana_registrar_id():
    rec = rdap.parse("x.wang", rdap_body("x.wang", entity(fn="成都西维数码科技有限公司", iana="1556")))
    assert rec.registrar_iana == "1556"


def test_port43_keeps_name_line_of_registrar_block():
    text = ("Domain:                       cp.sk\nRegistrant:                   WEBS-XXXX\n\n"
            "Registrar:                    WEBS-0001\nName:                         WebSupport s.r.o.\n"
            "Organization:                 WebSupport s.r.o.\n\n"
            "Created:                      2000-01-01\nNameserver:                   ns1.websupport.sk\n")
    rec = port43.parse("cp.sk", text)
    assert rec.registrar == "webs 0001"
    assert "websupport s r o" in rec.registrar_aliases


def test_port43_reads_iana_id_line():
    text = ("Domain Name: X.COM\nRegistrar: GoDaddy.com, LLC\nRegistrar IANA ID: 146\n"
            "Creation Date: 2010-01-01T00:00:00Z\nName Server: NS1.X.COM\n")
    assert port43.parse("x.com", text).registrar_iana == "146"


# --- scoring --------------------------------------------------------------------------------------------

def truth(**kw):
    return Record(domain="d.test", source="rdap", status="ok", **kw)


def got(**kw):
    return Record(domain="d.test", source="api", status="ok", **kw)


def test_registrar_matches_any_registry_form():
    t = truth(registrar="abdullaev d sh", registrar_aliases=frozenset({"registrar 9", "arsenal d"}))
    assert compare(t, got(registrar="arsenal d")).fields["registrar"].match is True


def test_registrar_matches_on_same_iana_id():
    t = truth(registrar="成都西维数码科技有限公司", registrar_iana="1556")
    assert compare(t, got(registrar="chengdu west dimension digital", registrar_iana="1556")).fields["registrar"].match


def test_reserved_iana_ids_do_not_count_as_a_match():
    t = truth(registrar="registry a", registrar_iana="9999")
    assert compare(t, got(registrar="other b", registrar_iana="9999")).fields["registrar"].match is False


def test_different_registrar_still_differs():
    t = truth(registrar="porkbun", registrar_aliases=frozenset({"porkbun llc"}), registrar_iana="1861")
    s = compare(t, got(registrar="japan registry services", registrar_iana="1485"))
    assert s.fields["registrar"].match is False


def test_names_equal_once_legal_and_generic_words_go():
    from wfbench.score import registrar_match
    assert registrar_match("a k i s gmbh https nic at registrar 319", "a k i s")  # .at
    assert registrar_match("key systems", "reg keysystems")                       # .cz


# --- providers carry the IANA ID ------------------------------------------------------------------------

def test_providers_read_iana_id():
    wf = {"status": True, "domain_name": "x.com", "domain_registered": "yes",
          "registry_data": {"create_date": "2020-01-01",
                            "domain_registrar": {"iana_id": "460", "registrar_name": "WebNic"}}}
    assert get("whoisfreaks").parse("x.com", 200, json.dumps(wf).encode()).registrar_iana == "460"
    wx = {"WhoisRecord": {"registrarName": "GoDaddy.com, LLC", "registrarIANAID": "146",
                          "createdDate": "2020-01-01T00:00:00Z"}}
    assert get("whoisxml").parse("x.com", 200, json.dumps(wx).encode()).registrar_iana == "146"
    wj = {"registered": True, "registrar": {"id": "146", "name": "GoDaddy.com, LLC"}, "created": "2020-01-01"}
    assert get("whoisjson").parse("x.com", 200, json.dumps(wj).encode()).registrar_iana == "146"
    ip = {"registrar": {"iana_id": "460", "name": "WebNic"}, "create_date": "2020-01-01"}
    assert get("ip2whois").parse("x.com", 200, json.dumps(ip).encode()).registrar_iana == "460"


def test_record_round_trips_new_fields():
    r = truth(registrar="a", registrar_aliases=frozenset({"b"}), registrar_iana="146")
    assert Record.from_json(r.to_json()) == r


def test_whoisjson_list_values_take_first_entry():
    """WhoisJSON repeats some ccTLD values as lists (.mk registrar, .sn owner country)."""
    import json
    from wfbench.providers import get
    body = json.dumps({"name": "x.mk", "registered": True, "created": "2009-10-08 14:00:00",
                       "nameserver": ["a.ns.cloudflare.com"],
                       "registrar": {"id": None, "name": ["MKHOST-REG", "MKHOST-REG"]},
                       "contacts": {"owner": [{"country": ["SN", "SN"], "organization": ["Org", "Org"]}]}}).encode()
    rec = get("whoisjson").parse("x.mk", 200, body)
    assert rec.status == "ok" and rec.registrar == "mkhost reg" and rec.registrant_country == "SN"
    assert rec.registrant_org_present is True
