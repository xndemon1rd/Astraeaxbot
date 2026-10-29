#
# Copyright (c) 2026 Team Aqua. All rights reserved.
#
# This file is proprietary. See the LICENSE file in the project root.

"""Text-only "now playing" card.  Every control is a tappable /command inside the text
(no inline keyboard).  The caption is always built from the track at the head of the
chat's queue, so every place that sends the card stays in sync.
"""

import asyncio
import html

from Astraea.misc import db
from Astraea.utils import autoplay
from Astraea.utils.ytsearch import VideosSearch

_VIDEO_BASE = "https://www.youtube.com/watch?v="


async def artist_of(entry: dict) -> str:
    """Channel / uploader name of a YouTube-backed track (cached in the queue entry)."""
    if entry.get("artist"):
        return entry["artist"]
    vid = str(entry.get("vidid") or "")
    name = "Unknown"
    if len(vid) == 11 and vid not in ("telegram", "soundcloud"):
        try:
            data = await asyncio.wait_for(
                VideosSearch(_VIDEO_BASE + vid, limit=1).next(), timeout=6
            )
            res = (data.get("result") or [None])[0]
            name = ((res or {}).get("channel") or {}).get("name") or name
        except Exception:
            pass
    entry["artist"] = name
    return name


def _player(entry: dict) -> str:
    name = html.escape(str(entry.get("by") or "Unknown"))
    uid = entry.get("by_id")
    if uid:
        return f'<a href="tg://user?id={int(uid)}">{name}</a>'
    return name


def render(entry: dict, artist: str, autoplay_on: bool) -> str:
    state = "ON" if autoplay_on else "OFF"
    return (
        "🎮 <b>𝗡𝗢𝗪 𝗣𝗟𝗔𝗬𝗜𝗡𝗚</b>\n\n"
        f"<b>𝗡𝗮𝗺𝗲:</b> {html.escape(str(entry.get('title') or 'Unknown'))}\n"
        f"<b>𝗗𝘂𝗿𝗮𝘁𝗶𝗼𝗻:</b> {html.escape(str(entry.get('dur') or 'Unknown'))}\n"
        f"<b>𝗔𝗿𝘁𝗶𝘀𝘁:</b> {html.escape(str(artist))}\n"
        f"<b>𝗣𝗟𝗔𝗬𝗘𝗥:</b> {_player(entry)}\n\n"
        "[ /pause ] • [ /resume ] • [ /skip ]\n"
        "• [ /stop ] • [ /loop ] • [ /queue ]\n"
        f"[ /close ]  [ /autoplay ] ➜ <b>{state}</b>"
    )


async def card_caption(_, chat_id: int) -> str:
    """Caption for the track that is playing now (``db[chat_id][0]``)."""
    entry = db[chat_id][0]
    return render(entry, await artist_of(entry), await autoplay.is_enabled(chat_id))


async def refresh_card(chat_id: int) -> None:
    """Redraw the caption of the live card (e.g. after Autoplay is switched)."""
    try:
        entry = db[chat_id][0]
        card = entry.get("mystic")
        if card is None:
            return
        await card.edit_caption(
            render(entry, await artist_of(entry), await autoplay.is_enabled(chat_id))
        )
    except Exception:
        pass
