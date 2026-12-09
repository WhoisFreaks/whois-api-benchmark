"""Registry RDAP: bootstrap from IANA and parse responses into a Record."""
from __future__ import annotations

from dataclasses import dataclass

from .. import normalize as n
from ..schema import Record

BOOTSTRAP_URL = "https://data.iana.org/rdap/dns.json"
_REDACTED = ("redacted", "privacy", "not disclosed", "data protected", "withheld", "non-public")


@dataclass
class Bootstrap:
    servers: dict[str, str]

    @classmethod
    def load(cls, data: dict) -> "Bootstrap":
        servers = {}
        for tlds, urls in data.get("services", []):
            https = [u for u in urls if u.startswith("https://")] or urls
            for t in tlds:
                servers[t.lower()] = https[0]
        return cls(servers)

    def server_for(self, tld: str) -> str | None:
        return self.servers.get(tld.lower())


def _entities(body: dict):
    stack = list(body.get("entities") or [])
    while stack:
        e = stack.pop(0)
        yield e
        if isinstance(e, dict):
            stack.extend(e.get("entities") or [])


def _vcard(entity: dict) -> list:
    va = entity.get("vcardArray") or []
    return va[1] if len(va) > 1 and isinstance(va[1], list) else []


def _vfield(card: list, name: str):
    for item in card:
        if isinstance(item, list) and item and item[0] == name:
            return item
    return None


def _is_real(value) -> bool:
    if not value:
        return False
    v = str(value).strip().casefold()
    return bool(v) and not any(m in v for m in _REDACTED)


def _text(val) -> str | None:
    return " ".join(map(str, val)) if isinstance(val, list) else (str(val) if val else None)


def iana_id(value) -> str | None:
    v = str(value or "").strip()
    return v if v.isdigit() else None


def parse(domain: str, body: dict, source: str = "rdap") -> Record:
    if not isinstance(body, dict) or "errorCode" in body or body.get("objectClassName") != "domain":
        return Record.empty(domain, source)
    ldh = str(body.get("ldhName") or "").strip().rstrip(".").casefold()
    if ldh and ldh != domain.strip().rstrip(".").casefold():
        # some registries (registro.br) answer a name they do not hold with the parent's record
        return Record.empty(domain, source)
    registrar = None
    forms: list[str] = []
    iana = None
    reg_country = None
    reg_org = None
    for e in _entities(body):
        if not isinstance(e, dict):
            continue
        roles = e.get("roles", [])
        card = _vcard(e)
        if "registrar" in roles and registrar is None:
            fn = _vfield(card, "fn") or _vfield(card, "org")
            registrar = _text(fn[3]) if fn and len(fn) > 3 else None
            org = _vfield(card, "org")
            forms = [e.get("handle"), _text(org[3]) if org and len(org) > 3 else None]
            for pid in e.get("publicIds") or []:
                if isinstance(pid, dict) and "iana" in str(pid.get("type", "")).casefold():
                    iana = iana_id(pid.get("identifier"))
        if "registrant" in roles and reg_country is None:
            adr = _vfield(card, "adr")
            if adr:
                params = adr[1] if len(adr) > 1 and isinstance(adr[1], dict) else {}
                cc = params.get("cc")
                parts = adr[3] if len(adr) > 3 else None
                if not cc and isinstance(parts, list) and parts:
                    cc = parts[-1]
                reg_country = n.country(cc) if isinstance(cc, str) else None
            org = _vfield(card, "org")
            reg_org = _is_real(org[3]) if org and len(org) > 3 else False
    events = {ev.get("eventAction"): ev.get("eventDate") for ev in (body.get("events") or [])
              if isinstance(ev, dict)}
    return Record(
        domain=domain, source=source, status="ok",
        registrar=n.registrar(registrar),
        registrar_aliases=frozenset(a for a in map(n.registrar, forms) if a and a != n.registrar(registrar)),
        registrar_iana=iana,
        created=n.parse_date(events.get("registration")),
        updated=n.parse_date(events.get("last changed")),
        expires=n.parse_date(events.get("expiration")),
        nameservers=n.nameservers([ns.get("ldhName", "") for ns in (body.get("nameservers") or [])
                                   if isinstance(ns, dict)]),
        statuses=n.statuses(body.get("status")),
        registrant_country=reg_country,
        registrant_org_present=reg_org,
    )


def registrar_link(body: dict) -> str | None:
    for link in body.get("links", []):
        if link.get("rel") == "related" and "rdap" in (link.get("type") or "application/rdap+json"):
            href = link.get("href") or ""
            if href.startswith("https://") and "/domain/" in href:
                return href
    return None
