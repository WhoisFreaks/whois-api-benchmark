"""Ground truth: the registry's own answer for a domain (RDAP if published, else port 43)."""
from __future__ import annotations

import asyncio
import dataclasses
import json
import time
from datetime import datetime, timezone

import httpx

from .. import rawstore
from ..ratelimit import HostLimiter
from ..schema import Record
from ..tlds import suffix
from . import port43, rdap


_IANA_LOCKS: dict[str, asyncio.Lock] = {}


async def whois_server(tld: str, whois_servers: dict, limiter: HostLimiter) -> str | None:
    """Ask IANA once per TLD; cache only real answers, never a network error."""
    if tld in whois_servers:
        return whois_servers[tld]
    lock = _IANA_LOCKS.setdefault(tld, asyncio.Lock())
    async with lock:
        if tld in whois_servers:
            return whois_servers[tld]
        async with limiter.slot("whois.iana.org"):
            try:
                text = await port43.query("whois.iana.org", tld)
            except (OSError, TimeoutError):
                return None
        whois_servers[tld] = port43.parse_iana_referral(text)
        return whois_servers[tld]


async def _rdap_get(client: httpx.AsyncClient, url: str, limiter: HostLimiter):
    host = httpx.URL(url).host
    async with limiter.slot(host):
        r = await client.get(url, headers={"Accept": "application/rdap+json"}, timeout=30,
                             follow_redirects=True)
    return r


async def _with_port43_statuses(rec: Record, tld: str, whois_servers: dict, limiter: HostLimiter,
                                run_id: str) -> Record:
    """Add the registry's port 43 statuses, which count as correct too. Best effort: a port 43
    failure keeps the RDAP answer as it is."""
    try:
        host = await whois_server(tld, whois_servers, limiter)
        if not host:
            return rec
        async with limiter.slot(host):
            text = await port43.query(host, rec.domain)
        rawstore.save(run_id, "truth-port43-status", rec.domain, text.encode())
        return dataclasses.replace(rec, alt_statuses=port43.parse(rec.domain, text).statuses)
    except Exception:  # noqa: BLE001 - any port 43 problem leaves the RDAP record unchanged
        return rec


async def fetch(domain: str, *, client: httpx.AsyncClient, bootstrap: rdap.Bootstrap,
                limiter: HostLimiter, whois_servers: dict, run_id: str,
                follow_registrar: bool = False) -> Record:
    tld = suffix(domain).rsplit(".", 1)[-1]
    t0 = time.monotonic()
    fetched = datetime.now(timezone.utc).isoformat(timespec="seconds")
    base = bootstrap.server_for(tld)
    try:
        if base:
            r = await _rdap_get(client, base.rstrip("/") + "/domain/" + domain, limiter)
            rawstore.save(run_id, "truth-rdap", domain, r.content)
            if r.status_code == 404:
                return Record.empty(domain, "rdap", http_status=404, fetched_at=fetched)
            if r.status_code != 200:
                return Record.empty(domain, "rdap", status="error", http_status=r.status_code,
                                    error=f"http {r.status_code}", fetched_at=fetched)
            body = r.json()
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
            if rec.status == "ok":
                rec = await _with_port43_statuses(rec, tld, whois_servers, limiter, run_id)
        else:
            host = await whois_server(tld, whois_servers, limiter)
            if not host:
                if tld in whois_servers:  # IANA answered: no WHOIS server for this TLD
                    return Record.empty(domain, "none", fetched_at=fetched)
                return Record.empty(domain, "port43", status="error", error="iana lookup failed",
                                    fetched_at=fetched)
            async with limiter.slot(host):
                text = await port43.query(host, domain)
            rawstore.save(run_id, "truth-port43", domain, text.encode())
            rec = port43.parse(domain, text)
    except (httpx.HTTPError, OSError, TimeoutError, json.JSONDecodeError) as e:
        src = "rdap" if base else "port43"
        return Record.empty(domain, src, status="error", error=type(e).__name__, fetched_at=fetched)
    except Exception as e:  # unexpected registry reply shape must not stop the run
        src = "rdap" if base else "port43"
        return Record.empty(domain, src, status="error", error=f"parse:{type(e).__name__}",
                            fetched_at=fetched)
    return dataclasses.replace(rec, latency_ms=int((time.monotonic() - t0) * 1000), fetched_at=fetched)


async def add_port43_statuses(path, whois_servers: dict, limiter: HostLimiter, run_id: str,
                              concurrency: int = 32) -> int:
    """Add the registry's port 43 statuses to stored RDAP answers that don't have them yet.
    Returns how many records gained port 43 statuses; the file is rewritten in place."""
    from pathlib import Path
    path = Path(path)
    recs = [Record.from_json(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    sem = asyncio.Semaphore(concurrency)

    async def one(rec: Record) -> Record:
        if rec.status != "ok" or not rec.source.startswith("rdap") or rec.alt_statuses:
            return rec
        async with sem:
            tld = suffix(rec.domain).rsplit(".", 1)[-1]
            return await _with_port43_statuses(rec, tld, whois_servers, limiter, run_id)

    out = await asyncio.gather(*(one(r) for r in recs))
    tmp = path.with_suffix(".tmp")
    tmp.write_text("".join(r.to_json() + "\n" for r in out), encoding="utf-8")
    tmp.replace(path)
    return sum(1 for a, b in zip(recs, out) if a.alt_statuses != b.alt_statuses)
