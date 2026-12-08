"""Ground truth: the registry's own answer for a domain (RDAP if published, else port 43)."""
from __future__ import annotations

import dataclasses
import json
import time

import httpx

from .. import rawstore
from ..ratelimit import HostLimiter
from ..schema import Record
from ..tlds import suffix
from . import port43, rdap


async def whois_server(tld: str, whois_servers: dict, limiter: HostLimiter) -> str | None:
    if tld not in whois_servers:
        async with limiter.slot("whois.iana.org"):
            try:
                text = await port43.query("whois.iana.org", tld)
                whois_servers[tld] = port43.parse_iana_referral(text)
            except (OSError, TimeoutError):
                whois_servers[tld] = None
    return whois_servers[tld]


async def _rdap_get(client: httpx.AsyncClient, url: str, limiter: HostLimiter):
    host = httpx.URL(url).host
    async with limiter.slot(host):
        r = await client.get(url, headers={"Accept": "application/rdap+json"}, timeout=30,
                             follow_redirects=True)
    return r


async def fetch(domain: str, *, client: httpx.AsyncClient, bootstrap: rdap.Bootstrap,
                limiter: HostLimiter, whois_servers: dict, run_id: str,
                follow_registrar: bool = False) -> Record:
    tld = suffix(domain).rsplit(".", 1)[-1]
    t0 = time.monotonic()
    base = bootstrap.server_for(tld)
    try:
        if base:
            r = await _rdap_get(client, base.rstrip("/") + "/domain/" + domain, limiter)
            rawstore.save(run_id, "truth-rdap", domain, r.content)
            body = r.json() if r.status_code == 200 else {"errorCode": r.status_code}
            rec = rdap.parse(domain, body)
            link = rdap.registrar_link(body) if rec.status == "ok" else None
            if follow_registrar and link and rec.registrant_country is None:
                try:
                    r2 = await _rdap_get(client, link, limiter)
                    rawstore.save(run_id, "truth-rdap-registrar", domain, r2.content)
                    if r2.status_code == 200:
                        reg = rdap.parse(domain, r2.json(), source="rdap+registrar")
                        rec = dataclasses.replace(
                            rec, source="rdap+registrar",
                            registrant_country=reg.registrant_country,
                            registrant_org_present=reg.registrant_org_present)
                except (httpx.HTTPError, json.JSONDecodeError):
                    pass
        else:
            host = await whois_server(tld, whois_servers, limiter)
            if not host:
                return Record.empty(domain, "none")
            async with limiter.slot(host):
                text = await port43.query(host, domain)
            rawstore.save(run_id, "truth-port43", domain, text.encode())
            rec = port43.parse(domain, text)
    except (httpx.HTTPError, OSError, TimeoutError, json.JSONDecodeError) as e:
        src = "rdap" if base else "port43"
        return Record.empty(domain, src, status="error", error=type(e).__name__)
    return dataclasses.replace(rec, latency_ms=int((time.monotonic() - t0) * 1000))
