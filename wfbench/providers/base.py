"""Shared HTTP behavior for provider adapters: rate limit, retries, raw storage, no key leaks."""
from __future__ import annotations

import asyncio
import dataclasses
import json
import time

import httpx

from .. import rawstore
from ..ratelimit import HostLimiter
from ..schema import Record


class QuotaExhausted(Exception):
    """The vendor says the free credits or quota are used up; stop this provider."""


class BaseProvider:
    name = "base"
    default_rpm = 60
    setting = "default"

    def __init__(self, key: str = "", rpm: int | None = None, backoff=(2, 4, 8)):
        self.key = key
        self.rpm = rpm or self.default_rpm
        self.backoff = backoff
        self._limiter = HostLimiter(60.0 / self.rpm)

    def __repr__(self):  # never show the key
        return f"<{type(self).__name__} rpm={self.rpm}>"

    # adapters implement these
    def request(self, domain: str) -> tuple[str, dict, dict]:
        raise NotImplementedError

    def parse(self, domain: str, http_status: int, body: bytes) -> Record:
        raise NotImplementedError

    def is_quota(self, http_status: int, body: bytes) -> bool:
        return False

    @staticmethod
    def load(body: bytes):
        try:
            return json.loads(body or b"{}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None

    async def lookup(self, client: httpx.AsyncClient, domain: str, run_id: str = "adhoc") -> Record:
        url, params, headers = self.request(domain)
        attempts = len(self.backoff) + 1
        for i in range(attempts):
            async with self._limiter.slot(self.name):
                t0 = time.monotonic()
                try:
                    r = await client.get(url, params=params, headers=headers, timeout=30)
                except httpx.HTTPError as e:
                    if i < attempts - 1:
                        await asyncio.sleep(self.backoff[i])
                        continue
                    return Record.empty(domain, self.name, status="error", error=type(e).__name__)
                ms = int((time.monotonic() - t0) * 1000)
            if self.is_quota(r.status_code, r.content):
                raise QuotaExhausted(self.name)
            if r.status_code == 429 or r.status_code >= 500:
                if i < attempts - 1:
                    await asyncio.sleep(self.backoff[i])
                    continue
                if r.status_code == 429:
                    raise QuotaExhausted(self.name)
                return Record.empty(domain, self.name, status="error", http_status=r.status_code,
                                    error=f"http {r.status_code}", latency_ms=ms)
            rawstore.save(run_id, self.name, domain, r.content)
            rec = self.parse(domain, r.status_code, r.content)
            return dataclasses.replace(rec, latency_ms=ms, http_status=r.status_code)
        raise AssertionError("unreachable")
