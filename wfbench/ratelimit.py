"""Minimum spacing between requests to the same host, so registries are queried politely."""
from __future__ import annotations

import asyncio
import time
from collections import defaultdict
from contextlib import asynccontextmanager


class HostLimiter:
    def __init__(self, min_interval_s: float):
        self.min_interval_s = min_interval_s
        self._locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._last: dict[str, float] = {}

    @asynccontextmanager
    async def slot(self, host: str):
        async with self._locks[host]:
            wait = self._last.get(host, -1e9) + self.min_interval_s - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            self._last[host] = time.monotonic()
        yield
