"""Compare one provider answer with the registry's answer for the same domain."""
from __future__ import annotations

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
        tv, gv = getattr(truth, name), getattr(got, name)
        if bucket == "official":
            present = None if not _has(tv) else (_has(gv) if answered else False)
            match = _match(name, tv, gv) if (_has(tv) and _has(gv) and answered) else None
        elif bucket == "no_official":
            present, match = (_has(gv) if answered else False), None
        else:
            present, match = None, None
        fields[name] = FieldScore(present, match)
    comparable = [fields[f].match for f in FRESH_FIELDS if fields[f].match is not None]
    fresh = all(comparable) if comparable else None
    return DomainScore(truth.domain, got.source, bucket, ran, answered, got.cached, got.latency_ms,
                       fields, fresh)
