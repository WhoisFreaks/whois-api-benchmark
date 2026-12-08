import asyncio
import time

from wfbench.ratelimit import HostLimiter


async def test_limiter_spacing():
    lim = HostLimiter(0.2)
    stamps = {}

    async def hit(host, key):
        async with lim.slot(host):
            stamps[key] = time.monotonic()

    t0 = time.monotonic()
    await asyncio.gather(hit("a", 1), hit("a", 2), hit("b", 3))
    assert abs(stamps[2] - stamps[1]) >= 0.19
    assert stamps[3] - t0 < 0.1
