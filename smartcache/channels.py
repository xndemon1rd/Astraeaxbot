"""Storage-channel registry: selection, usage limits and health."""

import logging
import time

log = logging.getLogger("smartcache")


class ChannelRegistry:
    """Chooses where to store a file and remembers which channels are broken.

    Usage is always derived from the track collection (never a separate
    counter), so it cannot drift.  A channel that fails is put on cooldown
    and skipped until ``retry_at`` instead of being tried on every request.
    """

    def __init__(self, store, settings, clock=time.time):
        self.store, self.settings, self.clock = store, settings, clock

    async def sync(self, env_channels):
        for cid in env_channels:
            await self.store.add_channel(cid, "env")

    async def all(self):
        return await self.store.list_channels()

    def _usable(self, rec, now):
        if not rec.get("enabled", True):
            return False
        if rec.get("status") == "unavailable" and (rec.get("retry_at") or 0) > now:
            return False
        return True

    async def usable(self, channel_id) -> bool:
        """May we talk to this channel right now? (unknown ids: yes)."""
        for rec in await self.store.list_channels():
            if rec["_id"] == channel_id:
                return (
                    rec.get("status") != "unavailable"
                    or (rec.get("retry_at") or 0) <= self.clock()
                )
        return True

    async def pick(self, size=0, exclude=()):
        """Least-used healthy channel that still has room, else None."""
        cfg = await self.settings.get()
        now = self.clock()
        usage = await self.store.usage_by_channel()
        backup = cfg.get("backup_channel")
        best = None
        for rec in await self.store.list_channels():
            cid = rec["_id"]
            if cid in exclude or cid == backup or not self._usable(rec, now):
                continue
            n, b = usage.get(cid, (0, 0))
            cap_n, cap_b = cfg["channel_max_tracks"], cfg["channel_max_bytes"]
            if cap_n and n >= cap_n:
                continue
            if cap_b and b + size > cap_b:
                continue
            rank = (n, b, cid)
            if best is None or rank < best[0]:
                best = (rank, cid)
        return best[1] if best else None

    async def mark_unavailable(self, channel_id, error):
        cfg = await self.settings.get()
        rec = next((r for r in await self.store.list_channels() if r["_id"] == channel_id), None)
        fails = (rec or {}).get("fail_count", 0) + 1
        # back off: cooldown doubles per consecutive failure, capped at 1 day
        wait = min(cfg["channel_retry_seconds"] * (2 ** (fails - 1)), 86400)
        await self.store.set_channel_health(
            channel_id, status="unavailable", fail_count=fails,
            retry_at=self.clock() + wait, last_error=str(error)[:200],
        )
        log.warning("[cache:channel] %s unavailable (%s); retry in %ss",
                    channel_id, error, int(wait))

    async def mark_ok(self, channel_id):
        rec = next((r for r in await self.store.list_channels() if r["_id"] == channel_id), None)
        if rec and (rec.get("status") != "ok" or rec.get("fail_count")):
            await self.store.set_channel_health(
                channel_id, status="ok", fail_count=0, retry_at=None, last_error=None
            )

    async def due_for_recheck(self):
        now = self.clock()
        return [
            r["_id"] for r in await self.store.list_channels()
            if r.get("status") == "unavailable" and (r.get("retry_at") or 0) <= now
        ]
