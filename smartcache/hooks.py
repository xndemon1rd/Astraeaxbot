"""Thin, failure-proof bridge between the player and ``smartcache``.

Nothing here may break playback: every function swallows its own errors and
degrades to "no cache".  Imports of the rest of Astraea are lazy so this
module (and its tests) work without pyrogram / pytgcalls installed.
"""

import asyncio
import logging
import os
import re

from . import runtime as smartcache

log = logging.getLogger("smartcache")

_YT_ID = re.compile(r"^[0-9A-Za-z_-]{11}$")


def _lookup_timeout() -> float:
    try:
        return max(1.0, float(os.getenv("CACHE_FETCH_TIMEOUT", "25")))
    except ValueError:
        return 25.0


def _seconds(duration):
    """``"3:45"`` -> 225 (None for live / unknown values)."""
    try:
        parts = [int(x) for x in str(duration).split(":")]
    except ValueError:
        return None
    total = 0
    for p in parts:
        total = total * 60 + p
    return total or None


def track_from_queue_entry(entry):
    """``(vidid, title, seconds)`` if this queue entry is a cacheable YouTube
    audio track, else ``None``.  Video, live, index, Telegram and SoundCloud
    entries are never cached."""
    try:
        vidid = str(entry.get("vidid") or "")
        queued = str(entry.get("file") or "")
        if not _YT_ID.match(vidid):
            return None
        if queued.startswith(("live_", "index_")):
            return None
        if str(entry.get("streamtype")) != "audio":
            return None
        return vidid, str(entry.get("title") or ""), _seconds(entry.get("dur"))
    except Exception:
        return None


async def lookup(vidid):
    """Local file of a cached copy of ``vidid`` (downloaded from the storage
    channel), or ``None``.  Never raises, never waits longer than
    ``CACHE_FETCH_TIMEOUT`` seconds."""
    if smartcache.get() is None or not vidid:
        return None
    try:
        return await asyncio.wait_for(
            smartcache.fetch(vidid), timeout=_lookup_timeout()
        )
    except asyncio.TimeoutError:
        log.warning("[cache:fail] lookup of %s timed out; playing from source", vidid)
    except asyncio.CancelledError:
        raise
    except Exception:
        log.exception("[cache:fail] lookup of %s failed; playing from source", vidid)
    return None


def started(vidid, title="", duration=None):
    """Playback of a YouTube audio track has started successfully."""
    if smartcache.get() is None:
        return
    try:
        smartcache.played(vidid, title, duration)
    except Exception:
        log.exception("[cache:fail] could not record playback of %s", vidid)


def started_from_queue(chat_id):
    """Same as :func:`started`, for the track now at the head of the queue."""
    if smartcache.get() is None:
        return
    try:
        from Astraea.misc import db

        queue = db.get(chat_id) or []
        info = track_from_queue_entry(queue[0]) if queue else None
        if info:
            started(*info)
    except Exception:
        log.exception("[cache:fail] could not record playback for chat %s", chat_id)
