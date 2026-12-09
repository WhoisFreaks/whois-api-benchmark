"""Normalizers so registry data and every provider's output compare on equal terms."""
from __future__ import annotations

import csv
import re
from datetime import date, datetime, timezone
from functools import cache
from importlib import resources
from typing import Iterable

import idna

_DATE_FORMATS = (
    "%Y-%m-%d", "%d-%b-%Y", "%d-%B-%Y", "%Y.%m.%d", "%d.%m.%Y", "%d/%m/%Y", "%Y/%m/%d",
    "%Y%m%d", "%d %b %Y", "%b %d %Y", "%a %b %d %Y",
)
_SUFFIXES = {"inc", "llc", "ltd", "limited", "gmbh", "sa", "sas", "srl", "bv", "ag", "co", "corp",
             "corporation", "plc", "pty", "ab", "as", "oy", "kk", "spa", "sl", "sro"}
_STATUS_ALIASES = {"active": "ok"}  # RFC 8056: EPP "ok" is RDAP "active"
_IP = re.compile(r"^[0-9a-f.:]+$", re.I)


def to_alabel(domain: str) -> str:
    d = domain.strip().strip(".").lower()
    if d.isascii():
        return d
    return idna.encode(d, uts46=True).decode("ascii")


def parse_date(value: str | None) -> date | None:
    if not value:
        return None
    s = value.strip()
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc).date() if dt.tzinfo else dt.date()
    except ValueError:
        pass
    # drop a trailing time and timezone part, keep the date token(s)
    head = re.split(r"[ T](?=\d{1,2}:\d{2})", s, maxsplit=1)[0].strip()
    head = re.sub(r"\s*\(.*\)$", "", head)
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(head, fmt).date()
        except ValueError:
            continue
    return None


def registrar(value: str | None) -> str | None:
    if not value:
        return None
    words = re.sub(r"[^\w\s]", " ", value.casefold()).split()
    while words and words[-1] in _SUFFIXES:
        words.pop()
    out = " ".join(words)
    return out or None


def _items(values) -> list:
    if values is None:
        return []
    if isinstance(values, str):
        return [values]
    try:
        return [v for v in values if isinstance(v, str)]
    except TypeError:
        return []


_NS_PLACEHOLDERS = {"not.defined", "not.set", "none", "n/a", "na"}


def nameservers(values: Iterable[str] | str | None) -> frozenset[str]:
    out = set()
    for v in _items(values):
        parts = v.strip().split()
        if not parts:
            continue
        host = parts[0].strip(".").lower()
        if not host or _IP.match(host) or host in _NS_PLACEHOLDERS:
            continue
        try:
            out.add(to_alabel(host))
        except (UnicodeError, idna.IDNAError, ValueError):
            continue
    return frozenset(out)


def statuses(values: Iterable[str] | None) -> frozenset[str]:
    out = set()
    for v in _items(values):
        for piece in v.split(","):
            if not piece.strip():
                continue
            code = re.split(r"\s+(?:https?://|\()", piece.strip(), maxsplit=1)[0]
            code = re.sub(r"[\s_-]+", "", code).lower()
            if code:
                out.add(_STATUS_ALIASES.get(code, code))
    return frozenset(out)


@cache
def _countries() -> dict[str, str]:
    table = {}
    with resources.files("wfbench").joinpath("data/countries.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            table[row["code"].upper()] = row["code"].upper()
            table[row["name"].casefold()] = row["code"].upper()
    return table


def country(value: str | None) -> str | None:
    if not value:
        return None
    v = value.strip()
    t = _countries()
    if len(v) == 2 and v.upper() in t:
        return v.upper()
    return t.get(v.casefold())
