#
# Copyright (c) 2026 Team Aqua. All rights reserved.
#
# This file is proprietary. See the LICENSE file in the project root.

import asyncio
import os

import aiohttp
from Astraea.utils.playercard import (card_path, clean_artist,
                                      parse_duration, render_card)
from Astraea.utils.ytsearch import VideosSearch

from config import YOUTUBE_IMG_URL


def changeImageSize(maxWidth, maxHeight, image):
    widthRatio = maxWidth / image.size[0]
    heightRatio = maxHeight / image.size[1]
    newWidth = int(widthRatio * image.size[0])
    newHeight = int(heightRatio * image.size[1])
    newImage = image.resize((newWidth, newHeight))
    return newImage


def _purge_old_cards():
    """Cards from earlier designs (``<id>_card.png``) must not be reused."""
    try:
        for name in os.listdir("cache"):
            if name.endswith("_card.png"):
                os.remove(os.path.join("cache", name))
    except OSError:
        pass


_purge_old_cards()


async def _download(url):
    try:
        timeout = aiohttp.ClientTimeout(total=10)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(url) as resp:
                if resp.status == 200:
                    return await resp.read()
    except Exception:
        pass
    return None


async def gen_thumb(videoid):
    """Player card image for a YouTube track: its title, its artist (channel),
    its thumbnail in the small square, and the duration.  Cached per track."""
    path = card_path(videoid)
    if os.path.isfile(path):
        return path
    try:
        url = f"https://www.youtube.com/watch?v={videoid}"
        data = await VideosSearch(url, limit=1).next()
        result = data["result"][0]
        title = result.get("title") or "Unknown title"
        artist = clean_artist((result.get("channel") or {}).get("name"))
        duration = parse_duration(result.get("duration"))
        art = None
        thumbs = result.get("thumbnails") or []
        if thumbs:
            art = await _download(thumbs[0]["url"].split("?")[0])

        def _build():
            os.makedirs("cache", exist_ok=True)
            png = render_card(title, artist, art, duration, 0)
            tmp = path + ".tmp"
            with open(tmp, "wb") as fh:
                fh.write(png)
            os.replace(tmp, path)
            return path

        return await asyncio.get_running_loop().run_in_executor(None, _build)
    except Exception:
        return YOUTUBE_IMG_URL
