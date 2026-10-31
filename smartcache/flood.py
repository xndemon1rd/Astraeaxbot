"""Telegram flood-wait handling that works with pyrogram 1.x and 2.x."""

import asyncio
import logging

from .errors import FloodWaitError

log = logging.getLogger("smartcache")


def flood_wait_seconds(exc):
    """Seconds to wait if ``exc`` is a pyrogram FloodWait, else None."""
    if type(exc).__name__ != "FloodWait":
        return None
    for attr in ("value", "x"):  # 2.x uses .value, 1.x uses .x
        v = getattr(exc, attr, None)
        if isinstance(v, (int, float)):
            return v
    return 30


async def with_flood_retry(fn, *, max_wait=120, retries=3, sleep=asyncio.sleep):
    """Run ``await fn()``; sleep through short flood waits, give up on long ones."""
    for attempt in range(retries + 1):
        try:
            return await fn()
        except Exception as e:
            wait = flood_wait_seconds(e)
            if wait is None:
                raise
            if wait > max_wait or attempt == retries:
                raise FloodWaitError(wait) from e
            log.warning("[cache:flood] Telegram flood wait, sleeping %ss", wait)
            await sleep(wait + 1)
