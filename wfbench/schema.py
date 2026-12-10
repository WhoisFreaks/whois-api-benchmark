"""One shape for every WHOIS answer: registry ground truth and provider results."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from datetime import date
from typing import Literal

Status = Literal["ok", "no_answer", "error", "not_run"]
_DATE_FIELDS = ("created", "updated", "expires")
_SET_FIELDS = ("nameservers", "statuses", "alt_statuses", "registrar_aliases")


@dataclass(frozen=True)
class Record:
    domain: str
    source: str
    status: Status
    http_status: int | None = None
    cached: bool | None = None
    registrar: str | None = None
    registrar_aliases: frozenset[str] = field(default_factory=frozenset)  # other forms the registry gives
    registrar_iana: str | None = None
    created: date | None = None
    updated: date | None = None
    expires: date | None = None
    nameservers: frozenset[str] = field(default_factory=frozenset)
    statuses: frozenset[str] = field(default_factory=frozenset)
    alt_statuses: frozenset[str] = field(default_factory=frozenset)  # registry's port 43 statuses when RDAP is the source
    registrant_country: str | None = None
    registrant_org_present: bool | None = None
    latency_ms: int | None = None
    error: str | None = None
    fetched_at: str | None = None

    @classmethod
    def empty(cls, domain: str, source: str, status: Status = "no_answer", **kw) -> "Record":
        return cls(domain=domain, source=source, status=status, **kw)

    def has_data(self) -> bool:
        return bool(self.registrar or self.created or self.expires or self.nameservers)

    def to_json(self) -> str:
        d = asdict(self)
        for k in _DATE_FIELDS:
            d[k] = d[k].isoformat() if d[k] else None
        for k in _SET_FIELDS:
            d[k] = sorted(d[k])
        return json.dumps(d, sort_keys=True)

    @classmethod
    def from_json(cls, line: str) -> "Record":
        d = json.loads(line)
        for k in _DATE_FIELDS:
            d[k] = date.fromisoformat(d[k]) if d.get(k) else None
        for k in _SET_FIELDS:
            d[k] = frozenset(d.get(k) or ())
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in known})
