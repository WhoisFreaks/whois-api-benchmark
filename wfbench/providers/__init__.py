"""Provider registry: which adapters run in the coverage (A) and head-to-head (B) tests, with which keys and rates."""
from __future__ import annotations

from typing import Literal, Mapping

from .adapters import IP2Whois, ViewDNS, WhoisFreaks, WhoisJSON, WhoisXML, Whoxy
from .base import AuthError, BaseProvider, QuotaExhausted

_CLASSES = {c.name: c for c in (WhoisFreaks, WhoisXML, WhoisJSON, Whoxy, IP2Whois, ViewDNS)}
ALL = list(_CLASSES)
ENV_KEYS = {"whoisxml": "WHOISXML_KEY", "whoisjson": "WHOISJSON_KEY", "whoxy": "WHOXY_KEY",
            "ip2whois": "IP2WHOIS_KEY", "viewdns": "VIEWDNS_KEY"}

__all__ = ["ALL", "AuthError", "BaseProvider", "QuotaExhausted", "build", "get"]


def get(name: str, key: str = "", **kw) -> BaseProvider:
    return _CLASSES[name](key=key, **kw)


def build(part: Literal["A", "B"], env: Mapping[str, str]) -> list[BaseProvider]:
    if part == "A":
        key = env.get("WHOISFREAKS_KEY")
        return [get("whoisfreaks", key=key, rpm=int(env.get("WHOISFREAKS_RPM") or 35))] if key else []
    out = []
    if env.get("WHOISFREAKS_FREE_KEY"):
        out.append(get("whoisfreaks", key=env["WHOISFREAKS_FREE_KEY"], rpm=10))
    for name, var in ENV_KEYS.items():
        if env.get(var):
            out.append(get(name, key=env[var]))
    return out
