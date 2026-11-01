"""Drop-in replacement for ``youtubesearchpython.__future__.VideosSearch``.

``youtube-search-python`` is unmaintained and crashes on recent ``httpx``
releases (``unexpected keyword argument 'proxies'``) or whenever YouTube
changes its page layout.  Every such crash used to surface in the bot as
"Failed to Process Query!".

This wrapper first tries the original library and, if it raises or returns
nothing, falls back to yt-dlp, which is already a dependency.  The returned
dict has the same shape the rest of the bot expects.
"""

import asyncio
import logging
import re
import time

import yt_dlp

from Astraea.utils.ytopts import common_opts

log = logging.getLogger("Astraea.ytsearch")

_VIDEO_ID = re.compile(
    r"(?:youtu\.be/|youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|live/|embed/))"
    r"([0-9A-Za-z_-]{11})"
)


def _fmt_duration(seconds):
    if not seconds:
        return None
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _fmt_views(n):
    if n is None:
        return "Unknown Views"
    n = int(n)
    for limit, suffix in ((1_000_000_000, "B"), (1_000_000, "M"), (1_000, "K")):
        if n >= limit:
            return f"{n / limit:.1f}{suffix} views".replace(".0", "")
    return f"{n} views"


def _to_result(info):
    vid = info.get("id")
    thumb = info.get("thumbnail")
    if not thumb and info.get("thumbnails"):
        thumb = info["thumbnails"][-1].get("url")
    if not thumb and vid:
        thumb = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
    channel_url = info.get("channel_url") or info.get("uploader_url") or ""
    return {
        "type": "video",
        "id": vid,
        "title": info.get("title") or "Unknown Title",
        "duration": _fmt_duration(info.get("duration")),
        "link": f"https://www.youtube.com/watch?v={vid}",
        "thumbnails": [{"url": thumb or ""}],
        "viewCount": {"short": _fmt_views(info.get("view_count"))},
        "channel": {
            "name": info.get("channel") or info.get("uploader") or "Unknown",
            "link": channel_url,
        },
        "publishedTime": info.get("upload_date") or "Unknown",
    }


def _ytdlp_search(query, limit):
    opts = {
        **common_opts(),
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": True,
        "geo_bypass": True,
        "nocheckcertificate": True,
    }
    match = _VIDEO_ID.search(query)
    if match:
        target = f"https://www.youtube.com/watch?v={match.group(1)}"
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(target, download=False)
        return [_to_result(info)]

    opts["extract_flat"] = True
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"ytsearch{limit}:{query}", download=False)
    entries = [e for e in (info or {}).get("entries", []) if e and e.get("id")]
    return [_to_result(e) for e in entries[:limit]]


# Search results are reused for a few minutes: repeated /play of the same
# query, and the thumbnail step (which looks the same video up again), then
# cost 0 ms instead of a network round trip.
_CACHE = {}
_CACHE_TTL = 600
_CACHE_MAX = 256


def cache_put(query, limit, data):
    if len(_CACHE) >= _CACHE_MAX:
        for k in sorted(_CACHE, key=lambda k: _CACHE[k][0])[:32]:
            _CACHE.pop(k, None)
    _CACHE[(str(query), limit)] = (time.time(), data)


def _cache_get(query, limit):
    hit = _CACHE.get((str(query), limit))
    if hit and time.time() - hit[0] < _CACHE_TTL:
        return hit[1]
    return None


# Searches that are running right now.  A second caller asking for the same
# query joins the running search instead of starting another one, so the
# early speculative search (see ``YouTube.warm``) and the real one share a
# single network round trip.
_INFLIGHT = {}


def _search_done(key, task):
    _INFLIGHT.pop(key, None)
    if not task.cancelled():
        task.exception()  # mark retrieved; the callers re-raise it themselves


class VideosSearch:
    def __init__(self, query, limit=1, **_):
        self.query = str(query)
        self.limit = limit

    async def next(self):
        cached = _cache_get(self.query, self.limit)
        if cached is not None:
            return cached
        key = (self.query, self.limit)
        task = _INFLIGHT.get(key)
        if task is None:
            task = asyncio.ensure_future(self._run())
            _INFLIGHT[key] = task
            task.add_done_callback(lambda t, k=key: _search_done(k, t))
        # shield: one caller being cancelled must not kill it for the others
        return await asyncio.shield(task)

    async def _run(self):
        data = await self._next_uncached()
        if data and data.get("result"):
            cache_put(self.query, self.limit, data)
        return data

    async def _next_uncached(self):
        try:
            from youtubesearchpython.__future__ import (
                VideosSearch as _Original,
            )

            data = await _Original(self.query, limit=self.limit).next()
            if data and data.get("result"):
                return data
            log.warning("youtube-search-python returned no results; using yt-dlp")
        except Exception as exc:
            log.warning(
                "youtube-search-python failed (%s: %s); using yt-dlp",
                type(exc).__name__,
                exc,
            )

        loop = asyncio.get_running_loop()
        result = await loop.run_in_executor(
            None, _ytdlp_search, self.query, self.limit
        )
        return {"result": result}
