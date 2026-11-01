#
# Copyright (c) 2026 Team Aqua. All rights reserved.
#
# This file is proprietary. See the LICENSE file in the project root.

"""Autoplay: keep the voice chat going with random songs when the queue runs out.

* ``/autoplay``            toggles it for the chat (``/autoplay on`` / ``/autoplay off`` also work)
* ``refill(chat_id)``      is called when the last track ends or is skipped; it appends one
                           random song to ``db[chat_id]`` and returns True so playback continues.

Songs come from a YouTube search for a random mood / language / chart query (half of the time
the artist of the song that just played is used, so the mix stays pleasant).  Results shorter
than a minute, longer than DURATION_LIMIT, joke/long-form results and anything played recently
in the chat are skipped.  Everything is best-effort and never raises.
"""

import random
import re
import time
from collections import defaultdict, deque

import config
from Astraea.core.mongo import mongodb
from Astraea.logging import LOGGER
from Astraea.misc import db
from Astraea.utils.formatters import time_to_seconds
from Astraea.utils.ytsearch import VideosSearch

log = LOGGER(__name__)

autoplaydb = mongodb.autoplay

_enabled = {}  # chat_id -> bool  (memory first, Mongo is only the backup)
_recent = defaultdict(lambda: deque(maxlen=50))  # chat_id -> last video ids
_refills = defaultdict(deque)  # chat_id -> refill timestamps (loop guard)

MAX_REFILLS = 6  # per window
REFILL_WINDOW = 120  # seconds
VALID_ID = re.compile(r"^[\w-]{11}$")
BAD_WORDS = (
    "reaction", "tutorial", "karaoke", "ringtone", "interview", "podcast",
    "full album", "jukebox", "live stream", "status video", "shorts",
    "audiobook", "how to", "lesson", "nonstop", "non stop", "1 hour",
)
SEEDS = (
    "top hit songs", "latest bollywood songs", "english pop hits", "punjabi hit songs",
    "romantic songs", "sad songs", "party songs", "lofi songs", "hip hop hits",
    "arijit singh songs", "old hindi songs", "trending songs", "phonk songs",
    "rock hits", "edm hits", "acoustic songs", "k-pop hits", "tamil hit songs",
    "workout songs", "chill songs", "90s hits", "2000s hits", "slowed reverb songs",
)


# ───────────────────────────── state ─────────────────────────────


async def is_enabled(chat_id: int) -> bool:
    chat_id = int(chat_id)
    if chat_id in _enabled:
        return _enabled[chat_id]
    try:
        doc = await autoplaydb.find_one({"chat_id": chat_id})
    except Exception:
        doc = None
    _enabled[chat_id] = bool((doc or {}).get("enabled"))
    return _enabled[chat_id]


def is_on(chat_id: int) -> bool:
    """Autoplay state from memory (for building buttons without awaiting)."""
    return _enabled.get(int(chat_id), False)


async def set_enabled(chat_id: int, enabled: bool) -> None:
    chat_id = int(chat_id)
    _enabled[chat_id] = bool(enabled)
    try:
        await autoplaydb.update_one(
            {"chat_id": chat_id}, {"$set": {"enabled": bool(enabled)}}, upsert=True
        )
    except Exception as exc:
        log.warning("autoplay setting for %s not saved: %s", chat_id, exc)


# ───────────────────────────── picking ─────────────────────────────


def _seconds(duration) -> int:
    try:
        return int(time_to_seconds(str(duration)))
    except Exception:
        return 0


def _accept(item: dict, recent) -> bool:
    vid = str(item.get("id") or "")
    if not VALID_ID.match(vid) or vid in recent:
        return False
    secs = _seconds(item.get("duration"))
    if secs < 60 or (config.DURATION_LIMIT and secs > config.DURATION_LIMIT):
        return False
    title = str(item.get("title") or "").lower()
    return not any(word in title for word in BAD_WORDS)


def _query(last_artist) -> str:
    year = time.gmtime().tm_year
    if last_artist and random.random() < 0.5:
        return f"{last_artist} songs"
    seed = random.choice(SEEDS)
    return f"{seed} {year}" if random.random() < 0.3 else seed


async def pick(chat_id: int, last_artist=None):
    """Return ``{"vidid", "title", "dur", "artist"}`` or None."""
    queued = {str(x.get("vidid")) for x in (db.get(chat_id) or [])}
    recent = set(_recent[chat_id]) | queued
    for _ in range(3):  # a different random query each try
        try:
            data = await VideosSearch(_query(last_artist), limit=20).next()
        except Exception as exc:
            log.debug("autoplay search failed: %s: %s", type(exc).__name__, exc)
            continue
        good = [r for r in (data.get("result") or []) if _accept(r, recent)]
        if good:
            r = random.choice(good[:12])
            return {
                "vidid": r["id"],
                "title": r.get("title") or "Unknown",
                "dur": r.get("duration"),
                "artist": (r.get("channel") or {}).get("name") or "Unknown",
            }
    return None


def _allowed(chat_id: int) -> bool:
    now = time.time()
    q = _refills[chat_id]
    while q and now - q[0] > REFILL_WINDOW:
        q.popleft()
    if len(q) >= MAX_REFILLS:
        return False
    q.append(now)
    return True


async def refill(chat_id: int, original_chat_id=None, last=None) -> bool:
    """Queue is empty: append one random song if autoplay is ON.  True when something was queued.

    ``last`` is the queue entry that just finished (used to stay close to its artist).
    """
    try:
        if not await is_enabled(chat_id):
            return False
        if not _allowed(chat_id):
            log.warning("autoplay loop guard tripped in %s - not refilling", chat_id)
            return False
        track = await pick(chat_id, (last or {}).get("artist"))
        if not track:
            return False
        vid = track["vidid"]
        entry = {
            "title": str(track["title"]).title(),
            "dur": track["dur"],
            "streamtype": "audio",
            "by": "Autoplay",
            "by_id": 0,
            "artist": track["artist"],
            "chat_id": original_chat_id
            or (last or {}).get("chat_id")
            or chat_id,
            "file": f"vid_{vid}",
            "vidid": vid,
            "seconds": max(_seconds(track["dur"]) - 3, 0),
            "played": 0,
        }
        if db.get(chat_id) is None:
            db[chat_id] = []
        db[chat_id].append(entry)
        _recent[chat_id].append(vid)
        return True
    except Exception as exc:
        log.warning("autoplay refill failed in %s: %s: %s", chat_id, type(exc).__name__, exc)
        return False
