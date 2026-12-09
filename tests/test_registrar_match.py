"""Registrar names match when they differ only in form: legal suffixes, URLs, generic words, spacing,
accents, or one name being the other plus extra words. Different labels stay a mismatch."""
from datetime import date

import pytest

from wfbench.schema import Record
from wfbench.score import compare, registrar_match

SAME = [
    ("tucows domains", "tucows com"),
    ("t h nic", "thnic"),
    ("csc corporate domains", "csc corporate domain"),
    ("hong kong domain name registration company", "hong kong domain registration company"),
    ("namecheap inc https www namecheap com", "namecheap"),
    ("register", "register s p a"),
    ("zoner a s", "reg zoner"),
    ("host arabia tasjeel ae", "host arabia"),
    ("japan registry services", "japan registry services co ltd jprs"),
    ("a1 telekom austria ag https nic at registrar 16", "a1 telekom austria"),
    ("turkticaret net yazilim hizmetleri sanayi ve ticaret a s",
     "turkticaret net yazılım hizmetleri sanayi ve ticaret a ş"),
    ("godaddy com llc https www godaddy com", "godaddy com"),
    ("websupport", "websupport"),
]

DIFFERENT = [
    ("internet invest", "ua imena"),
    ("abdullaev d sh", "arsenal d"),
    ("webtasy d o o", "domenca"),
    ("webs 0001", "websupport s r o"),
    ("soluciones corporativas ip", "dondominio scip"),
    ("suvanov a a", "suvan net"),
    ("network solutions", "godaddy com"),
    ("domain name registration company", "domain registration services"),  # nothing but generic words
]


@pytest.mark.parametrize("a,b", SAME)
def test_same_registrar_in_another_form_matches(a, b):
    assert registrar_match(a, b) and registrar_match(b, a)


@pytest.mark.parametrize("a,b", DIFFERENT)
def test_different_registrar_labels_do_not_match(a, b):
    assert not registrar_match(a, b) and not registrar_match(b, a)


def test_scorer_uses_the_rule_for_every_provider():
    truth = Record(domain="a.com", source="rdap", status="ok", registrar="tucows domains", created=date(2020, 1, 1))
    got = Record(domain="a.com", source="anyapi", status="ok", registrar="tucows com", created=date(2020, 1, 1))
    assert compare(truth, got).fields["registrar"].match is True
