"""MongoDB-backed lease locks and an in-process single-flight coordinator."""

import asyncio
import contextlib
import logging
import time

from .errors import is_dup_key

log = logging.getLogger("smartcache")


class MongoLock:
    """Lease lock: one document per key, ``_id`` unique, expiring by time.

    Works across processes.  A crashed holder is released by lease expiry; a
    live holder extends its lease with a heartbeat.  Only the one key is
    locked, so unrelated tracks never wait on each other.
    """

    def __init__(self, collection, ttl=900, clock=time.time):
        self.coll, self.ttl, self.clock = collection, ttl, clock

    async def acquire(self, key, owner, ttl=None) -> bool:
        ttl = ttl or self.ttl
        now = self.clock()
        try:
            await self.coll.insert_one(
                {"_id": key, "owner": owner, "expires_at": now + ttl}
            )
            return True
        except Exception as e:
            if not is_dup_key(e):
                raise
        res = await self.coll.update_one(
            {"_id": key, "expires_at": {"$lte": now}},
            {"$set": {"owner": owner, "expires_at": now + ttl}},
        )
        return res.modified_count == 1

    async def renew(self, key, owner, ttl=None) -> bool:
        res = await self.coll.update_one(
            {"_id": key, "owner": owner},
            {"$set": {"expires_at": self.clock() + (ttl or self.ttl)}},
        )
        return res.matched_count == 1

    async def release(self, key, owner):
        await self.coll.delete_one({"_id": key, "owner": owner})

    @contextlib.asynccontextmanager
    async def hold(self, key, owner, ttl=None):
        """``async with lock.hold(k, me) as got:`` - ``got`` False if busy."""
        ttl = ttl or self.ttl
        got = await self.acquire(key, owner, ttl)
        beat = None
        if got:
            async def _beat():
                while True:
                    await asyncio.sleep(max(1, ttl / 3))
                    try:
                        await self.renew(key, owner, ttl)
                    except Exception:
                        log.exception("[cache:lock] heartbeat failed for %s", key)

            beat = asyncio.ensure_future(_beat())
        try:
            yield got
        finally:
            if beat:
                beat.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await beat
            if got:
                try:
                    await self.release(key, owner)
                except Exception:
                    log.exception("[cache:lock] release failed for %s", key)


class RequestCoordinator:
    """Single-flight per key inside one process.

    Concurrent callers for the same key share ONE running task and its
    result.  A failure is delivered to the current waiters and then
    forgotten, so it never blocks later attempts.  A cancelled waiter does
    not cancel the shared work.
    """

    def __init__(self):
        self._tasks = {}

    def pending(self, key) -> bool:
        return key in self._tasks

    async def run(self, key, factory):
        task = self._tasks.get(key)
        if task is None:
            task = asyncio.ensure_future(factory())
            self._tasks[key] = task

            def _done(_t, key=key):
                if self._tasks.get(key) is _t:
                    del self._tasks[key]

            task.add_done_callback(_done)
        return await asyncio.shield(task)

    async def cancel_all(self):
        tasks = list(self._tasks.values())
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
