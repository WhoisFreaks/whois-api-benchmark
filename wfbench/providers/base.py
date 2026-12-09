"""Shared HTTP behavior for provider adapters: rate limit, retries, raw storage, no key leaks."""
from __future__ import annotations

import asyncio
import dataclasses
import json
import logging
import time
from datetime import datetime, timezone

import httpx

from .. import rawstore
from ..ratelimit import HostLimiter
from ..schema import Record

# httpx logs full request URLs (some vendors take the key as a query parameter)
logging.getLogger("httpx").setLevel(logging.WARNING)


class QuotaExhausted(Exception):
    """The vendor says the free credits or quota are used up; stop this provider."""


class AuthError(Exception):
    """The vendor rejected the API key; stop this provider instead of scoring it as empty."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _retry_after(r: httpx.Response) -> float:
    try:
        return float(r.headers.get("Retry-After", 0))
    except ValueError:
        return 0.0


def _dict(x) -> dict:
    return x if isinstance(x, dict) else {}


class BaseProvider:
    name = "base"
    default_rpm = 60
    setting = "default"
    max_domains: int | None = None  # free allowance smaller than the head-to-head list: run a stratified slice

    def __init__(self, key: str = "", rpm: int | None = None, backoff=(2, 4, 8), long_wait: float = 65,
                 keys: list[str] | None = None):
        self.keys = list(keys) if keys else [key]  # one free account each; used in order
        self.key = self.keys[0]
        self.rpm = rpm or self.default_rpm
        self.backoff = tuple(backoff)
        self.long_wait = long_wait
        self._limiter = HostLimiter(60.0 / self.rpm)

    def __repr__(self):  # never show the key
        return f"<{type(self).__name__} rpm={self.rpm} accounts={len(self.keys)}>"

    def rotate(self, used_up: str) -> bool:
        """The account behind `used_up` is out of credits: move to the next one. True if a key is left."""
        if self.key != used_up:  # another worker already moved on
            return True
        i = self.keys.index(used_up)
        if i + 1 < len(self.keys):
            self.key = self.keys[i + 1]
            print(f"{self.name}: account {i + 1} used up, moving to account {i + 2} of {len(self.keys)}", flush=True)
            return True
        return False

    # adapters implement these
    def request(self, domain: str) -> tuple[str, dict, dict]:
        raise NotImplementedError

    def parse(self, domain: str, http_status: int, body: bytes) -> Record:
        raise NotImplementedError

    def is_quota(self, http_status: int, body: bytes) -> bool:
        return False

    def unsupported(self, http_status: int, body: bytes) -> str | None:
        """The provider does not cover this domain's extension: a no-answer for this domain, not a bad key."""
        return None

    @staticmethod
    def load(body: bytes):
        try:
            return json.loads(body or b"{}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None

    async def lookup(self, client: httpx.AsyncClient, domain: str, run_id: str = "adhoc") -> Record:
        url, params, headers = self.request(domain)
        tries = 0          # short backoff steps used
        long_used = False  # one long wait for a 429 rate window
        while True:
            async with self._limiter.slot(self.name):
                t0 = time.monotonic()
                fetched = _now()
                try:
                    r = await client.get(url, params=params, headers=headers, timeout=30)
                    err = None
                except httpx.HTTPError as e:
                    r, err = None, type(e).__name__
                ms = int((time.monotonic() - t0) * 1000)
            if r is None:
                if tries < len(self.backoff):
                    await asyncio.sleep(self.backoff[tries])
                    tries += 1
                    continue
                return Record.empty(domain, self.name, status="error", error=err, fetched_at=fetched)
            if self.is_quota(r.status_code, r.content):
                raise QuotaExhausted(self.name)
            unsupported = self.unsupported(r.status_code, r.content)
            if unsupported:
                return Record.empty(domain, self.name, error=unsupported, fetched_at=fetched, latency_ms=ms)
            if r.status_code in (401, 403):
                raise AuthError(f"{self.name}: HTTP {r.status_code}, check the API key")
            if r.status_code == 429 or r.status_code >= 500:
                if tries < len(self.backoff):
                    await asyncio.sleep(max(self.backoff[tries], _retry_after(r)))
                    tries += 1
                    continue
                if r.status_code == 429:
                    if not long_used:
                        long_used = True
                        await asyncio.sleep(max(self.long_wait, _retry_after(r)))
                        continue
                    raise QuotaExhausted(self.name)
                return Record.empty(domain, self.name, status="error", http_status=r.status_code,
                                    error=f"http {r.status_code}", latency_ms=ms, fetched_at=fetched)
            rawstore.save(run_id, self.name, domain, r.content)
            try:
                rec = self.parse(domain, r.status_code, r.content)
            except Exception as e:  # an unexpected response shape must not stop the run
                return Record.empty(domain, self.name, status="error", http_status=r.status_code,
                                    error=f"parse:{type(e).__name__}", latency_ms=ms, fetched_at=fetched)
            return dataclasses.replace(rec, latency_ms=ms, http_status=r.status_code, fetched_at=fetched)
