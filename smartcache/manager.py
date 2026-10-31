"""The cache manager: lookups, background caching, cleanup, recovery.

Nothing here may break playback: every public coroutine catches its own
failures, logs them with a ``[cache:...]`` tag and degrades to "miss".
"""

import asyncio
import contextlib
import logging
import math
import os
import re
import time
import uuid

from . import store as S
from .cleanup import rank_for_eviction
from .errors import (ChannelUnavailable, FloodWaitError,
                     MessageMissing, StorageError)
from .locks import MongoLock, RequestCoordinator
from .normalize import build_identity, message_tag, same_recording, split_artist_title
from .policy import check_policy

log = logging.getLogger("smartcache")

_SAFE = re.compile(r"[^0-9A-Za-z_.-]+")


def _over(count, size, cfg, scale=1.0):
    """Over the limit?  ``scale`` < 1 is the low-watermark cleanup target.

    The track target is rounded *up*, so small limits are never over-evicted
    (a limit of 1 keeps 1).  ``max_bytes`` of 0 means no size limit;
    ``max_tracks`` is always enforced (the owner command refuses 0).
    """
    if count > math.ceil(cfg["max_tracks"] * scale):
        return True
    return bool(cfg["max_bytes"]) and size > math.floor(cfg["max_bytes"] * scale)


class CacheManager:
    def __init__(self, *, store, storage, registry, settings, acquire,
                 locks=None, stage_dir=None, clock=time.time, sleep=asyncio.sleep):
        self.store, self.storage = store, storage
        self.registry, self.settings, self.acquire = registry, settings, acquire
        self.locks = locks
        self.stage_dir = stage_dir
        self.clock, self.sleep = clock, sleep
        self.owner = f"{os.getpid()}:{uuid.uuid4().hex[:8]}"
        self.coordinator = RequestCoordinator()
        self._tasks = set()
        self._workers = []
        self._cleanup_lock = asyncio.Lock()
        self._closed = False

    # ==================================================================
    # cache hit path
    # ==================================================================
    async def fetch(self, meta, dest_dir):
        """Local copy of a cached track, or None.  Never raises."""
        try:
            cfg = await self.settings.get()
            if not cfg["enabled"] or self._closed:
                return None
            ident = build_identity(meta)
            doc = await self.store.get(ident.track_key)
            if not doc or doc.get("status") != S.READY:
                log.info("[cache:miss] %s", ident.track_key)
                return None
            name = _SAFE.sub("_", meta.source_id or doc["track_key"])
            dest = os.path.join(dest_dir, name + (doc.get("ext") or ""))
            return await self.coordinator.run(
                ("fetch", doc["track_key"]), lambda: self._fetch(doc, dest, cfg)
            )
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("[cache:fail] lookup failed; playing from source")
            return None

    async def _fetch(self, doc, dest, cfg):
        key = doc["track_key"]
        tag = message_tag(key)
        await self.store.lease(key, self.clock() + cfg["lease_seconds"])
        attempts = [("primary", doc["channel_id"], doc["message_id"])]
        backup = doc.get("backup")
        if backup and backup.get("verified_at"):
            attempts.append(("backup", backup["channel_id"], backup["message_id"]))
        missing = set()
        for which, channel, mid in attempts:
            if not await self.registry.usable(channel):
                log.info("[cache:skip] %s channel %s on cooldown", key, channel)
                continue
            try:
                msg = await self.storage.get(channel, mid, tag)
                path = await self.storage.download(msg, dest)
            except MessageMissing as e:
                log.warning("[cache:recover] %s %s copy is gone: %s", key, which, e)
                missing.add(which)
                continue
            except ChannelUnavailable as e:
                await self.registry.mark_unavailable(channel, e)
                continue
            except (StorageError, OSError) as e:
                log.warning("[cache:fail] %s %s fetch failed (transient): %s", key, which, e)
                continue
            if which == "backup" and "primary" in missing:
                if await self.store.promote_backup(key, doc["message_id"], self.clock()):
                    log.info("[cache:recover] %s restored from backup", key)
            log.info("[cache:hit] %s from %s %s/%s", key, which, channel, mid)
            return path
        if "primary" in missing and (not backup or "backup" in missing):
            if await self.store.mark_invalid(key, doc["message_id"], "message missing", self.clock()):
                log.warning("[cache:recover] %s marked invalid; will rebuild on next play", key)
        return None

    # ==================================================================
    # after playback started
    # ==================================================================
    def played(self, meta):
        """Call once playback of ``meta`` has actually started.  Non-blocking."""
        if self._closed:
            return None
        try:
            task = asyncio.ensure_future(self._after_play(meta))
        except RuntimeError:
            return None
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def drain(self):
        """Wait for background caching started so far (tests / shutdown)."""
        while self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)

    async def _after_play(self, meta):
        try:
            cfg = await self.settings.get()
            if not cfg["enabled"]:
                return
            ident = build_identity(meta)
            doc = await self.store.get(ident.track_key)
            if doc:
                await self.store.record_play(doc["track_key"], self.clock())
                if doc.get("status") == S.READY:
                    return
            decision = check_policy(meta, cfg)
            if not decision.allowed:
                log.info("[cache:skip] %s not cached: %s", ident.track_key, decision.reason)
                return
            await self.coordinator.run(
                ("cache", ident.track_key), lambda: self._cache_track(meta, ident, cfg)
            )
            if not doc:  # first ever play: the entry (or its alias target) exists only now
                created = await self.store.get(ident.track_key)
                if created:
                    await self.store.record_play(created["track_key"], self.clock())
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("[cache:fail] background caching crashed for %s", getattr(meta, "source_id", "?"))

    # ==================================================================
    # background caching
    # ==================================================================
    def _lock_key(self, ident):
        if ident.norm_title and ident.norm_artist:  # same recording, any source id
            return "rec:%s|%s|%s" % (ident.norm_artist, ident.norm_title, ",".join(ident.tags))
        return "track:" + ident.track_key

    async def _cache_track(self, meta, ident, cfg):
        if self.locks is None:
            return await self._cache_locked(meta, ident, cfg)
        async with self.locks.hold(self._lock_key(ident), self.owner, ttl=cfg["lease_seconds"]) as got:
            if not got:
                log.info("[cache:dedupe] %s is already being cached by another worker", ident.track_key)
                return "busy"
            return await self._cache_locked(meta, ident, cfg)

    async def _find_duplicate(self, ident):
        for cand in await self.store.find_candidates(ident.norm_title, ident.norm_artist):
            if cand["track_key"] != ident.track_key and same_recording(cand, ident):
                return cand
        return None

    async def _cache_locked(self, meta, ident, cfg):
        key = ident.track_key
        doc = await self.store.get(key)
        if doc and doc.get("status") in S.OCCUPIED:
            log.info("[cache:dedupe] %s already cached/being cached", key)
            return "exists"
        dup = await self._find_duplicate(ident)
        if dup:
            await self.store.add_alias(dup["track_key"], key)
            log.info("[cache:dedupe] %s is the same recording as %s; alias added, nothing uploaded",
                     key, dup["track_key"])
            return "duplicate"
        try:
            path = await self.acquire(meta)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.warning("[cache:fail] could not acquire audio for %s: %s", key, e)
            return "acquire_failed"
        if not path or not os.path.isfile(path) or os.path.getsize(path) <= 0:
            log.warning("[cache:fail] no usable audio file for %s", key)
            return "acquire_failed"
        size = os.path.getsize(path)
        if size > cfg["max_file_bytes"]:
            log.info("[cache:skip] %s is %d bytes, over the file limit", key, size)
            return "too_large"
        # the download may have taken long: look again before committing
        doc = await self.store.get(key)
        if doc and doc.get("status") in S.OCCUPIED:
            log.info("[cache:dedupe] %s appeared while downloading", key)
            return "exists"
        staged = self._stage(path)
        try:
            return await self._store_file(meta, ident, staged, size, cfg)
        finally:
            if staged != path:
                with contextlib.suppress(OSError):
                    os.remove(staged)

    def _stage(self, path):
        """Hard-link the file so cleanup of ``downloads/`` cannot pull it away."""
        if not self.stage_dir:
            return path
        try:
            os.makedirs(self.stage_dir, exist_ok=True)
            link = os.path.join(self.stage_dir, uuid.uuid4().hex + os.path.splitext(path)[1])
            os.link(path, link)
            return link
        except OSError:
            return path

    async def _store_file(self, meta, ident, path, size, cfg):
        key, tag = ident.track_key, message_tag(ident.track_key)
        artist, _title = split_artist_title(meta.title, meta.artist)
        tried = set()
        for _ in range(cfg["upload_attempts"]):
            channel = await self.registry.pick(size=size, exclude=tried)
            if channel is None:
                log.warning("[cache:fail] no storage channel available for %s", key)
                return "no_channel"
            token = uuid.uuid4().hex
            if not await self.store.reserve(
                ident, size=size, channel_id=channel, token=token, now=self.clock(),
                ext=os.path.splitext(path)[1],
            ):
                log.info("[cache:dedupe] %s reserved by someone else", key)
                return "exists"
            if not await self._make_room(cfg, key):
                await self.store.fail_upload(key, token, "cache full")
                log.warning("[cache:limit] %s not cached: limit reached and nothing evictable", key)
                return "limit"
            try:
                ref = await self.storage.upload(
                    channel, path, caption=f"{tag}\n{(meta.title or '')[:180]}",
                    title=(meta.title or None), performer=(artist or None),
                    duration=meta.duration or 0,
                )
            except asyncio.CancelledError:
                await asyncio.shield(self.store.fail_upload(key, token, "cancelled"))
                raise
            except ChannelUnavailable as e:
                await self.store.fail_upload(key, token, e)
                await self.registry.mark_unavailable(channel, e)
                tried.add(channel)
                continue
            except FloodWaitError as e:
                await self.store.fail_upload(key, token, e)
                log.warning("[cache:fail] upload of %s postponed: %s", key, e)
                return "flood"
            except Exception as e:
                await self.store.fail_upload(key, token, e)
                log.warning("[cache:fail] upload of %s failed: %s", key, e)
                return "upload_failed"
            if not await self.store.commit(key, token, ref, self.clock()):
                log.warning("[cache:fail] %s lost its reservation; removing the upload", key)
                with contextlib.suppress(Exception):
                    await self.storage.delete(ref.channel_id, ref.message_id, tag)
                return "lost"
            await self.registry.mark_ok(channel)
            log.info("[cache:upload] %s -> channel %s msg %s (%d bytes)", key, channel, ref.message_id, size)
            await self._make_room(cfg, key)      # catches overshoot by concurrent uploads
            await self._backup(key, cfg)
            return "cached"
        return "no_channel"

    # ==================================================================
    # limits & cleanup
    # ==================================================================
    async def _make_room(self, cfg, protect_key):
        count, size = await self.store.usage(include_evicting=False)
        if not _over(count, size, cfg):
            return True
        await self.cleanup(cfg, protect=(protect_key,))
        count, size = await self.store.usage(include_evicting=False)
        return not _over(count, size, cfg)

    async def cleanup(self, cfg=None, protect=(), force=False):
        """Evict until usage is under the low watermark.  Returns #evicted.

        ``force`` ignores the trigger (owner command) but still honours
        every protection rule.  Usage is re-read after every step and entries
        another process is already evicting do not count, so concurrent
        cleanups never evict more than needed.  A failed Telegram deletion
        ends the pass (the problem is usually rights, not this one track).
        """
        cfg = cfg or await self.settings.get()
        async with self._cleanup_lock:
            count, size = await self.store.usage(include_evicting=False)
            if not force and not _over(count, size, cfg):
                return 0
            now = self.clock()
            ranked = rank_for_eviction(await self.store.ready_entries(), now, cfg, protect)
            scale = cfg["low_watermark"]
            evicted = 0
            for doc in ranked:
                count, size = await self.store.usage(include_evicting=False)
                if not _over(count, size, cfg, scale):
                    break
                outcome = await self._evict(doc, cfg)
                if outcome == "evicted":
                    evicted += 1
                elif outcome == "failed":
                    break
            if evicted:
                count, _size = await self.store.usage(include_evicting=False)
                log.info("[cache:cleanup] evicted %d track(s); now %d tracks", evicted, count)
            return evicted

    async def _delete_refs(self, doc):
        """Delete the managed message(s).  Raises StorageError on failure."""
        tag = message_tag(doc["track_key"])
        refs = [(doc.get("channel_id"), doc.get("message_id"))]
        if doc.get("backup"):
            refs.append((doc["backup"]["channel_id"], doc["backup"]["message_id"]))
        for channel, mid in refs:
            if channel is None or mid is None:
                continue
            try:
                await self.storage.delete(channel, mid, tag)
            except MessageMissing:
                # gone, or not carrying our marker: either way we must not touch it
                continue

    async def _evict(self, doc, cfg):
        """"evicted", "skipped" (leased / claimed by someone else) or "failed"."""
        key = doc["track_key"]
        claimed = await self.store.begin_evict(key, self.clock())
        if not claimed:
            return "skipped"
        try:
            await self._delete_refs(claimed)
        except asyncio.CancelledError:
            await asyncio.shield(self.store.fail_evict(key, "cancelled"))
            raise
        except Exception as e:
            await self.store.fail_evict(key, e)
            log.warning("[cache:fail] could not delete the Telegram message of %s: %s (will reconcile)", key, e)
            return "failed"
        await self.store.finish_evict(key, self.clock())
        log.info("[cache:cleanup] evicted %s", key)
        return "evicted"

    # ==================================================================
    # backup
    # ==================================================================
    async def _backup(self, key, cfg):
        target = cfg.get("backup_channel")
        if not target:
            return False
        doc = await self.store.get(key)
        if not doc or doc.get("status") != S.READY or doc.get("backup"):
            return False
        if doc["channel_id"] == target or not await self.registry.usable(target):
            return False
        try:
            ref = await self.storage.copy(doc["channel_id"], doc["message_id"], target, message_tag(doc["track_key"]))
        except ChannelUnavailable as e:
            await self.registry.mark_unavailable(target, e)
            return False
        except Exception as e:
            log.warning("[cache:fail] backup of %s failed: %s", key, e)
            return False
        ok = await self.store.set_backup(doc["track_key"], doc["message_id"], ref, self.clock())
        if ok:
            log.info("[cache:backup] %s verified in channel %s", key, target)
        else:  # entry changed under us: do not leave an unreferenced copy
            with contextlib.suppress(Exception):
                await self.storage.delete(ref.channel_id, ref.message_id, message_tag(doc["track_key"]))
        return ok

    # ==================================================================
    # maintenance worker
    # ==================================================================
    async def maintain_once(self):
        """One pass: reconcile, verify, enforce limits, backups, channel health."""
        cfg = await self.settings.get()
        if not cfg["enabled"]:
            return
        now = self.clock()
        for doc in await self.store.with_status(S.UPLOADING, "upload_started_at", now - cfg["stale_upload_seconds"]):
            if await self.store.fail_upload(doc["track_key"], doc.get("upload_token"), "stale upload"):
                log.warning("[cache:recover] stale upload of %s reset", doc["track_key"])
        for status, field, before in (
            (S.EVICTING, "evict_started_at", now - cfg["evict_retry_seconds"]),
            (S.EVICT_FAILED, None, None),
        ):
            for doc in await self.store.with_status(status, field, before):
                await self._retry_evict(doc, cfg)
        for cid in await self.registry.due_for_recheck():
            try:
                await self.storage.check_channel(cid)
                await self.registry.mark_ok(cid)
                log.info("[cache:channel] %s is available again", cid)
            except Exception as e:
                await self.registry.mark_unavailable(cid, e)
        await self._verify_sample(cfg)
        await self.cleanup(cfg)
        for doc in await self.store.missing_backup(cfg["backup_batch"]):
            await self._backup(doc["track_key"], cfg)

    async def _retry_evict(self, doc, cfg):
        key = doc["track_key"]
        try:
            await self._delete_refs(doc)
        except Exception as e:
            await self.store.fail_evict(key, e)
            if int(doc.get("evict_failures") or 0) + 1 >= cfg["evict_max_failures"]:
                await self.store.revert_evict(key, self.clock() + cfg["evict_block_seconds"], e)
                log.error("[cache:fail] %s message cannot be deleted; entry restored to ready", key)
            return False
        await self.store.finish_evict(key, self.clock())
        log.info("[cache:cleanup] reconciled eviction of %s", key)
        return True

    async def _verify_sample(self, cfg):
        for doc in await self.store.oldest_verified(cfg["verify_batch"]):
            key, tag = doc["track_key"], message_tag(doc["track_key"])
            if not await self.registry.usable(doc["channel_id"]):
                continue
            try:
                await self.storage.get(doc["channel_id"], doc["message_id"], tag)
                await self.store.touch_verified(key, self.clock())
            except MessageMissing:
                b = doc.get("backup")
                if b and b.get("verified_at") and await self.store.promote_backup(key, doc["message_id"], self.clock()):
                    log.warning("[cache:recover] %s primary missing; promoted backup", key)
                else:
                    await self.store.mark_invalid(key, doc["message_id"], "verification: message missing", self.clock())
                    log.warning("[cache:recover] %s invalid (message missing)", key)
            except ChannelUnavailable as e:
                await self.registry.mark_unavailable(doc["channel_id"], e)
            except Exception as e:
                log.warning("[cache:fail] verify of %s failed: %s", key, e)

    async def _worker(self):
        while not self._closed:
            cfg = await self.settings.get()
            try:
                if self.locks is None:
                    await self.maintain_once()
                else:
                    async with self.locks.hold("maintenance", self.owner, ttl=max(120, cfg["maintenance_interval"] * 2)) as got:
                        if got:
                            await self.maintain_once()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("[cache:fail] maintenance pass failed")
            await self.sleep(cfg["maintenance_interval"])

    def start_workers(self):
        if not self._workers:
            self._workers.append(asyncio.ensure_future(self._worker()))

    async def stop(self):
        """Cancel workers and in-flight caching; leaves reservations to reconcile."""
        self._closed = True
        for t in self._workers + list(self._tasks):
            t.cancel()
        await asyncio.gather(*self._workers, *self._tasks, return_exceptions=True)
        await self.coordinator.cancel_all()
        self._workers.clear()

    # ==================================================================
    # status for the owner command
    # ==================================================================
    async def status(self):
        cfg = await self.settings.get()
        count, size = await self.store.usage()
        return {
            "cfg": cfg, "tracks": count, "bytes": size,
            "by_status": await self.store.counts_by_status(),
            "channels": await self.registry.all(),
            "by_channel": await self.store.usage_by_channel(),
        }
