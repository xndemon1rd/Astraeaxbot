#
# Copyright (c) 2026 Team Aqua. All rights reserved.
#
# This file is proprietary. See the LICENSE file in the project root.

"""Now playing card caption: a TITLE / DURATION / BY table.  The controls are the
inline buttons of ``inline.play.card_markup``.  The caption is always built from the
track at the head of the chat's queue, so every place that sends the card stays in sync.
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


def _cut(text, width):
    text = " ".join(str(text or "Unknown").split())
    return text if len(text) <= width else text[: width - 1].rstrip() + "…"


def _links() -> str:
    """Support / Updates as clickable links under the table (not buttons)."""
    import config

    parts = [
        f'{icon} <a href="{html.escape(str(url), quote=True)}">{label}</a>'
        for icon, label, url in (
            ("🍬", "SUPPORT", getattr(config, "SUPPORT_GROUP", None)),
            ("🍹", "UPDATES", getattr(config, "SUPPORT_CHANNEL", None)),
        )
        if url
    ]
    return "  •  ".join(parts)


def render(entry: dict, artist: str = "", autoplay_on: bool = False) -> str:
    """TITLE / DURATION / BY as a bordered table (monospace, so it lines up)."""
    w = 24
    rows = [
        ("TITLE", _cut(entry.get("title"), w)),
        ("DURATION", _cut(entry.get("dur"), w)),
        ("BY", _cut(entry.get("by"), w)),
    ]
    line = lambda l, m, r: f"{l}{'─' * 10}{m}{'─' * (w + 2)}{r}"
    out = [line("┌", "┬", "┐")]
    for i, (k, v) in enumerate(rows):
        if i:
            out.append(line("├", "┼", "┤"))
        out.append(f"│ {k:<8} │ {v:<{w}} │")
    out.append(line("└", "┴", "┘"))
    table = "<pre>" + html.escape("\n".join(out)) + "</pre>"
    links = _links()
    return f"{table}\n{links}" if links else table


async def card_caption(_, chat_id: int) -> str:
    """Caption for the track that is playing now (``db[chat_id][0]``)."""
    entry = db[chat_id][0]
    await autoplay.is_enabled(chat_id)  # load the state the buttons show
    return render(entry)


async def refresh_card(chat_id: int) -> None:
    """Redraw the live card (e.g. after Autoplay is switched)."""
    try:
        from pyrogram.types import InlineKeyboardMarkup

        from Astraea.utils.inline.play import card_markup

        entry = db[chat_id][0]
        card = entry.get("mystic")
        if card is None:
            return
        await card.edit_caption(
            render(entry), reply_markup=InlineKeyboardMarkup(card_markup(chat_id))
        )
    except Exception:
        pass
