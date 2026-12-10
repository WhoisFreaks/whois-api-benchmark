"""Compare one provider answer with the registry's answer for the same domain."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from .schema import Record

FIELDS = ("registrar", "created", "updated", "expires", "nameservers", "statuses", "registrant_country")
ACCURACY_FIELDS = ("registrar", "created", "nameservers")  # a cache cannot make these stale
FRESH_FIELDS = ("expires", "updated", "statuses")


@dataclass(frozen=True)
class FieldScore:
    present: bool | None  # None: registry has no value, so the field is not counted
    match: bool | None    # None: not comparable (either side missing, or no registry source)


@dataclass(frozen=True)
class DomainScore:
    domain: str
    provider: str
    bucket: str           # "official" | "no_official" | "truth_failed"
    ran: bool
    answered: bool
    cached: bool | None
    latency_ms: int | None
    fields: dict[str, FieldScore] = field(default_factory=dict)
    fresh: bool | None = None


def _has(v) -> bool:
    return bool(v) if isinstance(v, (frozenset, set)) else v is not None


DATE_FIELDS = ("created", "updated", "expires")


_LEGAL = {"inc", "llc", "ltd", "limited", "gmbh", "sa", "sas", "srl", "bv", "ag", "co", "corp", "corporation",
          "plc", "pty", "ab", "as", "oy", "kk", "spa", "sl", "sro", "doo", "llp", "lp", "nv", "sarl", "kft"}
_GENERIC = {"domain", "domains", "com", "net", "reg", "registrar", "registration", "name", "names", "company",
            "the", "and", "of"}


def _words(name: str) -> list[str]:
    text = unicodedata.normalize("NFKD", name.replace("ı", "i")).casefold()
    words = re.sub(r"[^\w\s]|_", " ", "".join(c for c in text if not unicodedata.combining(c))).split()
    for cut in ("https", "http", "www"):  # "namecheap inc https www namecheap com"
        if cut in words:
            words = words[:words.index(cut)]
    return words


def registrar_match(a: str, b: str) -> bool:
    """Same registrar written differently: equal once spacing, accents, legal suffixes, URLs and generic words
    are set aside, or one name is the other plus extra words. Applied the same way to every API."""
    if a == b:
        return True
    wa, wb = _words(a), _words(b)
    if wa and "".join(wa) == "".join(wb):  # "t h nic" and "thnic"
        return True
    ta = {w for w in wa if len(w) > 1 and w not in _LEGAL | _GENERIC}
    tb = {w for w in wb if len(w) > 1 and w not in _LEGAL | _GENERIC}
    ja = "".join(w for w in wa if w not in _LEGAL | _GENERIC)
    if ja and ja == "".join(w for w in wb if w not in _LEGAL | _GENERIC):  # "a k i s gmbh" and "a k i s"
        return True
    if not ta or not tb:  # nothing but generic words left: no basis to call them the same
        return False
    small, big = sorted((ta, tb), key=len)
    return small <= big


_RESERVED_IANA = {"9994", "9995", "9996", "9997", "9998", "9999"}  # registry operator / reserved IDs


def same_registrar(truth: Record, got: Record) -> bool:
    """Any form the registry gives (name, handle, org, port 43 name line) matches, or the IANA IDs agree."""
    if truth.registrar_iana and truth.registrar_iana == got.registrar_iana and truth.registrar_iana not in _RESERVED_IANA:
        return True
    return any(registrar_match(form, got.registrar) for form in {truth.registrar, *truth.registrar_aliases} if form)


_PLACEHOLDER_YEAR = 2100  # .uz RDAP gives 2100-01-01 for reserved domains whose port 43 WHOIS shows no expiry

# The same registry reports one state under two names: .uz RDAP "inactive" is port 43 "RESERVED".
_REGISTRY_STATUS_EQUIV = {"uz": {"reserved": "inactive"}}


def _value(name: str, rec: Record):
    v = getattr(rec, name)
    if name in DATE_FIELDS and v is not None and v.year >= _PLACEHOLDER_YEAR:
        return None
    if name in ("statuses", "alt_statuses") and v:
        equiv = _REGISTRY_STATUS_EQUIV.get(rec.domain.rsplit(".", 1)[-1], {})
        return frozenset(equiv.get(s, s) for s in v)
    return v


def _match(name: str, truth, got) -> bool:
    if name == "statuses":
        return truth <= got
    if name in DATE_FIELDS:  # registries publish dates in local time; allow one calendar day
        return abs((truth - got).days) <= 1
    return truth == got


def compare(truth: Record, got: Record) -> DomainScore:
    ran = got.status != "not_run"
    answered = got.status == "ok" and got.has_data()
    if truth.source == "none":
        bucket = "no_official"
    elif truth.status != "ok":
        bucket = "truth_failed"
    else:
        bucket = "official"
    fields = {}
    for name in FIELDS:
        tv, gv = _value(name, truth), _value(name, got)
        if bucket == "official":
            present = None if not _has(tv) else (_has(gv) if answered else False)
            comparable = _has(tv) and _has(gv) and answered
            if name == "registrar":
                match = same_registrar(truth, got) if comparable else None
            elif name == "statuses" and comparable:
                alt = _value("alt_statuses", truth)
                match = _match(name, tv, gv) or bool(alt and _match(name, alt, gv))
            else:
                match = _match(name, tv, gv) if comparable else None
        elif bucket == "no_official":
            present, match = (_has(gv) if answered else False), None
        else:
            present, match = None, None
        fields[name] = FieldScore(present, match)
    comparable = [fields[f].match for f in FRESH_FIELDS if fields[f].match is not None]
    fresh = all(comparable) if comparable else None
    return DomainScore(truth.domain, got.source, bucket, ran, answered, got.cached, got.latency_ms,
                       fields, fresh)
