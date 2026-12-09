"""Registry port-43 WHOIS: server discovery via IANA and a generic key/value parser."""
from __future__ import annotations

import asyncio
import re

from .. import normalize as n
from ..schema import Record

_KEY = re.compile(r"^\s*([A-Za-z][A-Za-z /()_-]{0,60}?)\s*:\s*(.*?)\s*$")
_LABELS = {
    "registrar": {"registrar", "registrar name", "sponsoring registrar", "registrar organization"},
    "created": {"creation date", "created", "created on", "registered on", "registration date",
                "registered", "domain registration date", "created date", "registration time"},
    "updated": {"updated date", "last updated", "changed", "last modified", "modified", "last update",
                "updated"},
    "expires": {"registry expiry date", "expiry date", "expiration date", "expires", "expires on",
                "paid-till", "renewal date", "expire date", "expiration time", "free-date"},
    "nameservers": {"name server", "nserver", "nameserver", "name servers", "nameservers", "dns"},
    "statuses": {"domain status", "status", "state"},
    "registrant_country": {"registrant country", "registrant country code"},
    "registrant_org": {"registrant organization", "registrant organisation", "registrant org"},
    "registrar_iana": {"registrar iana id", "sponsoring registrar iana id", "registrar iana"},
}
_REG_BLOCK = {"name", "organization", "organisation", "org"}  # .sk: "Registrar: WEBS-0001" then "Name: ..."


def _registrar_block(text: str) -> list[str]:
    out, inside = [], False
    for raw in text.splitlines():
        m = _KEY.match(raw)
        if not raw.strip():
            inside = False
        elif m:
            key = m.group(1).strip().casefold()
            if key in _LABELS["registrar"]:
                inside = True
            elif inside and key in _REG_BLOCK and m.group(2):
                out.append(m.group(2))
    return out
_LOOKUP = {label: field for field, labels in _LABELS.items() for label in labels}
_NOT_FOUND = ("no match", "not found", "no entries found", "status: free", "no data found",
              "is available", "no object found", "nothing found", "not registered")


def parse_iana_referral(text: str) -> str | None:
    for line in text.splitlines():
        m = re.match(r"^\s*(?:refer|whois):\s*(\S+)", line, re.I)
        if m:
            return m.group(1).strip().lower()
    return None


_HEADING = re.compile(r"^\s*([A-Za-z][A-Za-z ]{0,40})\s*$")


def _pairs(text: str):
    block = heading = None
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith(("%", "#", ">>>", "*")):
            block = None
            if not line.strip():
                heading = None
            continue
        m = _KEY.match(line)
        if m:
            key, value = m.group(1).strip().casefold(), m.group(2)
            if key == "hostname" and heading in ("nameservers", "name servers"):
                key = "nameservers"  # .dk: "Nameservers" heading, then "Hostname:" lines
            if value:
                yield key, value
                block = None
            else:
                block = key
        elif block:
            yield block, line.strip()
        else:
            h = _HEADING.match(line)
            heading = h.group(1).strip().casefold() if h else None


def parse(domain: str, text: str) -> Record:
    found: dict[str, list[str]] = {}
    for key, value in _pairs(text):
        field = _LOOKUP.get(key)
        if field:
            found.setdefault(field, []).append(value)
    head = "\n".join(text.strip().splitlines()[:30]).casefold()
    not_found = bool(text.strip()) and any(p in head for p in _NOT_FOUND)
    if not found.get("nameservers") and not found.get("created") and not found.get("expires") and not_found:
        return Record.empty(domain, "port43")

    def first(field):
        vals = found.get(field)
        return vals[0] if vals else None

    reg = first("registrar")
    if reg:
        reg = re.sub(r"\[.*?\]", "", reg).strip()
    org = first("registrant_org")
    rec = Record(
        domain=domain, source="port43", status="ok",
        registrar=n.registrar(reg),
        registrar_aliases=frozenset(a for a in map(n.registrar, _registrar_block(text)) if a and a != n.registrar(reg)),
        registrar_iana=(first("registrar_iana") or "").strip() if (first("registrar_iana") or "").strip().isdigit() else None,
        created=n.parse_date(first("created")),
        updated=n.parse_date(first("updated")),
        expires=n.parse_date(first("expires")),
        nameservers=n.nameservers(v for v in found.get("nameservers", [])
                                  if v.strip().strip(".").casefold() != domain.casefold()),
        statuses=n.statuses(found.get("statuses")),
        registrant_country=n.country(first("registrant_country")),
        registrant_org_present=(org is not None and "redacted" not in org.casefold()) if org else None,
    )
    if rec.has_data() or rec.statuses:
        return rec
    # nothing parsed and no "not found" wording: throttled, blocked or an unknown format
    return Record.empty(domain, "port43", status="error", error="unparsed reply")


async def query(host: str, domain: str, timeout: float = 15.0) -> str:
    q = f"-T dn,ace {domain}" if host == "whois.denic.de" else domain
    reader, writer = await asyncio.wait_for(asyncio.open_connection(host, 43), timeout)
    try:
        writer.write(q.encode("idna" if not q.isascii() else "ascii") + b"\r\n")
        await writer.drain()
        data = await asyncio.wait_for(reader.read(-1), timeout)
    finally:
        writer.close()
    return data.decode("utf-8", errors="replace")
