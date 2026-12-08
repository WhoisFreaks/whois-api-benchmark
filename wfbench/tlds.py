"""Classify a domain's public suffix into the benchmark's four groups (offline PSL snapshot)."""
from __future__ import annotations

import re
from functools import cache
from pathlib import Path
from typing import Literal

import tldextract

from .normalize import to_alabel

Group = Literal["legacy_gtld", "new_gtld", "cctld", "sld"]
LEGACY = frozenset({"com", "net", "org", "info", "biz"})
_IDN_CC = re.compile(r"^// (xn--[a-z0-9-]+) \(.*\) : [A-Z]{2}\b")


@cache
def _extract() -> tldextract.TLDExtract:
    return tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None)


@cache
def idn_cctlds() -> frozenset[str]:
    snap = Path(tldextract.__file__).parent / ".tld_set_snapshot"
    out = set()
    for line in snap.read_text(encoding="utf-8").splitlines():
        m = _IDN_CC.match(line)
        if m:
            out.add(m.group(1))
    return frozenset(out)


def suffix(domain: str) -> str:
    return _extract()(to_alabel(domain)).suffix


def registrable(domain: str) -> str | None:
    ext = _extract()(to_alabel(domain))
    return f"{ext.domain}.{ext.suffix}" if ext.domain and ext.suffix else None


def group(domain: str) -> Group:
    s = suffix(domain)
    if "." in s:
        return "sld"
    if s in LEGACY:
        return "legacy_gtld"
    if (len(s) == 2 and s.isalpha()) or s in idn_cctlds():
        return "cctld"
    return "new_gtld"
