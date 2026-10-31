"""Astraea glue: builds the cache from Astraea's config / MongoDB / bot client.

Everything the player calls is safe: when the cache is not configured or
anything inside it fails, the functions below return "nothing" and playback
carries on exactly as before.
"""

import logging
import os

from .channels import ChannelRegistry
from .locks import MongoLock
from .manager import CacheManager
from .normalize import TrackMeta
from .settings import Settings, from_env
from .storage import TelegramStorage
from .store import CacheStore

log = logging.getLogger("smartcache")

_manager = None


def get():
    return _manager


def youtube_meta(vidid, title="", duration_seconds=None):
    return TrackMeta(
        source="youtube", source_id=vidid, title=title or "",
        duration=int(duration_seconds) if duration_seconds else None,
    )


async def resolve_channel(app, ref):
    """Numeric id for an id / ``@username``; None if it cannot be resolved."""
    if isinstance(ref, int):
        return ref
    try:
        return (await app.get_chat(ref)).id
    except Exception as e:
        log.warning("[cache:channel] cannot resolve %s: %s", ref, e)
        return None


async def start(app, db, youtube, environ=None, downloads="downloads"):
    """Build and start the cache.  Returns the manager, or None if unused."""
    global _manager
    env = from_env(environ if environ is not None else os.environ)  # os.environ is loaded from .env by config
    if not env.get("channels"):
        log.info("[cache] no CACHE_CHANNELS configured; smart cache is off")
        return None
    try:
        resolved = [await resolve_channel(app, r) for r in env["channels"]]
        env["channels"] = [c for c in dict.fromkeys(resolved) if c is not None]
        if env.get("backup_channel") is not None:
            env["backup_channel"] = await resolve_channel(app, env["backup_channel"])
        if not env["channels"]:
            log.error("[cache:fail] none of the CACHE_CHANNELS could be resolved; smart cache is off")
            return None
        store = CacheStore(db)
        await store.ensure_indexes()
        settings = Settings(store, env)
        registry = ChannelRegistry(store, settings)
        await registry.sync(env["channels"])
        cfg = await settings.get()
        if cfg.get("backup_channel"):
            await store.add_channel(cfg["backup_channel"], "backup")

        async def acquire(meta):
            if meta.source == "youtube" and meta.source_id:
                return await youtube.ensure_file(meta.source_id)
            return None

        manager = CacheManager(
            store=store, storage=TelegramStorage(app), registry=registry,
            settings=settings, acquire=acquire,
            locks=MongoLock(db.cache_locks),
            stage_dir=os.path.join(downloads, ".cachestage"),
        )
        manager.start_workers()
        _manager = manager
        log.info("[cache] smart cache on: %d channel(s), sources allowed: %s",
                 len(env["channels"]), ", ".join(cfg["allowed_sources"]) or "none (set CACHE_ALLOWED_SOURCES)")
        return manager
    except Exception:
        log.exception("[cache:fail] smart cache could not start; continuing without it")
        _manager = None
        return None


async def stop():
    global _manager
    if _manager is not None:
        m, _manager = _manager, None
        await m.stop()


async def fetch(vidid, downloads="downloads"):
    """Local path of a cached copy of a YouTube track, or None."""
    m = _manager
    if m is None or not vidid:
        return None
    return await m.fetch(youtube_meta(vidid), downloads)


def played(vidid, title="", duration_seconds=None):
    """Playback of this track has started (call only after it succeeded)."""
    m = _manager
    if m is None or not vidid:
        return
    try:
        m.played(youtube_meta(vidid, title, duration_seconds))
    except Exception:
        log.exception("[cache:fail] could not schedule caching")
