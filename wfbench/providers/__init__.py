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


def _keys(env: Mapping[str, str], var: str) -> list[str]:
    """VAR (comma-separated keys allowed), then VAR_2, VAR_3, ...: one key per free account, used in order."""
    numbered = sorted((int(k.rsplit("_", 1)[1]), v) for k, v in env.items()
                      if k.startswith(var + "_") and k.rsplit("_", 1)[1].isdigit() and v)
    values = ([env[var]] if env.get(var) else []) + [v for _, v in numbered]
    return [k.strip() for v in values for k in v.split(",") if k.strip()]  # "k1,k2,k3" works too


def build(part: Literal["A", "B"], env: Mapping[str, str]) -> list[BaseProvider]:
    if part == "A":
        key = env.get("WHOISFREAKS_KEY")
        return [get("whoisfreaks", key=key, rpm=int(env.get("WHOISFREAKS_RPM") or 35))] if key else []
    out = []
    if keys := _keys(env, "WHOISFREAKS_FREE_KEY"):
        out.append(get("whoisfreaks", keys=keys, rpm=10))
    for name, var in ENV_KEYS.items():
        if keys := _keys(env, var):
            out.append(get(name, keys=keys))
    return out
