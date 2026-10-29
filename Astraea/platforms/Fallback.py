#
# Copyright (c) 2026 Team Aqua. All rights reserved.
#
# This file is proprietary. See the LICENSE file in the project root.

"""Backup audio source used when the YouTube download fails.

Order of events (see ``fetch``):

1. Spotify (only if SPOTIFY_CLIENT_ID / SPOTIFY_CLIENT_SECRET are set) is used
   to turn the YouTube title into a clean "song - artist" query.  Spotify's
   API only returns song information, never audio, so this just improves the
   search text.  If Spotify is missing or fails, the YouTube title is used.
2. The API from the ``FALLBACK_API_URL`` environment variable is called.  It
   can be *any* HTTP API that returns audio, in any of these shapes:

   * the audio file itself (``audio/*`` or ``application/octet-stream``),
   * JSON containing a link to the audio (keys such as ``download_url``,
     ``stream_url``, ``url``, ``link``, ... at any depth),
   * plain text that contains a link.

   The URL may contain ``{query}``, ``{id}`` and ``{url}`` placeholders
   (URL-encoded).  Without placeholders, ``query=<text>`` is appended.
   ``FALLBACK_API_HEADERS`` (optional, JSON object) adds request headers.
3. The audio is saved to ``downloads/<videoid>.<ext>`` so queueing, skipping
   and re-playing work exactly like a normal YouTube download.
"""

import asyncio
import json
import logging
import os
import re
from typing import Optional
from urllib.parse import quote

import aiohttp

log = logging.getLogger("Astraea.fallback")

MAX_BYTES = 150 * 1024 * 1024
MIN_BYTES = 20 * 1024
_VIDEO_ID = re.compile(r"(?:v=|youtu\.be/|shorts/|live/|embed/)([0-9A-Za-z_-]{11})")
_URL = re.compile(r"https?://[^\s\"'<>\\]+")
_URL_KEYS = (
    "download_url", "downloadurl", "stream_url", "streamurl", "audio_url",
    "audiourl", "direct_url", "directurl", "mp3", "audio", "stream",
    "download", "file", "src", "url", "link",
)
_EXT_BY_TYPE = {
    "audio/mpeg": "mp3", "audio/mp3": "mp3", "audio/mp4": "m4a",
    "audio/x-m4a": "m4a", "audio/aac": "aac", "audio/ogg": "ogg",
    "audio/opus": "opus", "audio/webm": "webm", "audio/wav": "wav",
    "audio/x-wav": "wav", "audio/flac": "flac",
}


def api_url() -> str:
    return (os.getenv("FALLBACK_API_URL") or "").strip()


def enabled() -> bool:
    return bool(api_url())


def _headers() -> dict:
    raw = (os.getenv("FALLBACK_API_HEADERS") or "").strip()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return {str(k): str(v) for k, v in data.items()}
    except Exception:
        log.warning("FALLBACK_API_HEADERS is not valid JSON; ignoring it")
        return {}


def video_id_from(link: str, is_id: bool) -> Optional[str]:
    if is_id:
        return link
    m = _VIDEO_ID.search(link or "")
    return m.group(1) if m else None


async def _spotify_query(title: str) -> Optional[str]:
    """Clean 'song artist' text from Spotify, or None if unavailable."""
    try:
        from Astraea import Spotify

        sp = Spotify.spotify
        if sp is None or not title:
            return None
        loop = asyncio.get_running_loop()
        res = await asyncio.wait_for(
            loop.run_in_executor(
                None, lambda: sp.search(q=title, type="track", limit=1)
            ),
            timeout=10,
        )
        items = res["tracks"]["items"]
        if not items:
            return None
        t = items[0]
        artists = [
            a["name"] for a in t["artists"] if a["name"] != "Various Artists"
        ]
        return " ".join([t["name"], *artists]).strip()
    except Exception as e:
        log.warning("Spotify lookup failed (%s: %s)", type(e).__name__, e)
        return None


def _build_url(query: str, vidid: str) -> str:
    base = api_url()
    yt = f"https://www.youtube.com/watch?v={vidid}"
    if "{" in base:
        return (
            base.replace("{query}", quote(query))
            .replace("{id}", quote(vidid))
            .replace("{url}", quote(yt, safe=""))
        )
    sep = "&" if "?" in base else "?"
    return f"{base}{sep}query={quote(query)}"


def _find_link(data) -> Optional[str]:
    """Best audio-looking link inside parsed JSON (any depth)."""
    found = []

    def walk(node, key=""):
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, str(k).lower())
        elif isinstance(node, list):
            for v in node:
                walk(v, key)
        elif isinstance(node, str) and node.startswith(("http://", "https://")):
            found.append((key, node))

    walk(data)
    for wanted in _URL_KEYS:
        for key, val in found:
            if key == wanted:
                return val
    for key, val in found:
        if re.search(r"\.(mp3|m4a|aac|ogg|opus|webm|wav|flac)(\?|$)", val, re.I):
            return val
    return found[0][1] if found else None


async def _save(resp: aiohttp.ClientResponse, vidid: str) -> Optional[str]:
    ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
    ext = _EXT_BY_TYPE.get(ctype)
    if not ext:
        m = re.search(r"\.(mp3|m4a|aac|ogg|opus|webm|wav|flac)(\?|$)", str(resp.url), re.I)
        ext = m.group(1).lower() if m else "mp3"
    os.makedirs("downloads", exist_ok=True)
    path = os.path.join("downloads", f"{vidid}.{ext}")
    size = 0
    with open(path, "wb") as f:
        async for chunk in resp.content.iter_chunked(64 * 1024):
            size += len(chunk)
            if size > MAX_BYTES:
                break
            f.write(chunk)
    if size < MIN_BYTES or size > MAX_BYTES:
        os.remove(path)
        log.warning("Fallback audio rejected (size=%s)", size)
        return None
    return path


async def _fetch_audio(session: aiohttp.ClientSession, url: str, vidid: str, headers: dict, depth: int = 0):
    async with session.get(url, headers=headers, allow_redirects=True) as resp:
        if resp.status != 200:
            log.warning("Fallback API returned HTTP %s", resp.status)
            return None
        ctype = (resp.headers.get("Content-Type") or "").lower()
        if ctype.startswith("audio/") or "octet-stream" in ctype:
            return await _save(resp, vidid)
        if depth >= 2:
            return None
        body = await resp.text(errors="ignore")
    link = None
    try:
        link = _find_link(json.loads(body))
    except Exception:
        m = _URL.search(body)
        link = m.group(0) if m else None
    if not link:
        log.warning("Fallback API response had no audio link")
        return None
    # the audio link itself normally needs no API headers
    return await _fetch_audio(session, link, vidid, {}, depth + 1)


async def fetch(link: str, is_id: bool = True, video: bool = False) -> Optional[str]:
    """Return a local audio file path from the backup API, or None."""
    if not enabled():
        log.warning("YouTube failed and FALLBACK_API_URL is not set")
        return None
    if video:
        log.warning("Backup API gives audio only; skipping it for a video request")
        return None
    vidid = video_id_from(link, is_id)
    if not vidid:
        return None
    for ext in ("mp3", "m4a", "aac", "ogg", "opus", "webm", "wav", "flac"):
        cached = os.path.join("downloads", f"{vidid}.{ext}")
        if os.path.isfile(cached) and os.path.getsize(cached) > MIN_BYTES:
            return cached

    title = ""
    try:
        from Astraea import YouTube

        title = await asyncio.wait_for(YouTube.title(vidid, True), timeout=15)
    except Exception as e:
        log.info("Could not get title for %s (%s)", vidid, type(e).__name__)
    query = await _spotify_query(title) or title or vidid
    log.info("YouTube failed for %s; trying backup API with %r", vidid, query)

    url = _build_url(query, vidid)
    timeout = aiohttp.ClientTimeout(total=180, connect=15)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            path = await _fetch_audio(session, url, vidid, _headers())
        if path:
            log.info("Backup API supplied %s", path)
        return path
    except Exception as e:
        log.warning("Backup API failed (%s: %s)", type(e).__name__, e)
        return None
