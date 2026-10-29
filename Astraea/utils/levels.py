# Music level system.
#
# A user levels up by playing songs. Songs needed to reach level n:
#     5 * n^2 + 5   ->  level 1: 10, level 2: 25, level 3: 50, level 4: 85,
#                       level 5: 130, level 6: 185 ...
# so every level asks for more songs than the one before.

import asyncio
import html

from pymongo import ReturnDocument

from Astraea.core.mongo import mongodb

leveldb = mongodb.userlevels


def songs_needed(level: int) -> int:
    """Total songs a user must have played to be at `level` (level >= 1)."""
    return 5 * level * level + 5


def level_for(plays: int) -> int:
    level = 0
    while plays >= songs_needed(level + 1):
        level += 1
    return level


def progress(plays: int):
    """(level, plays_into_level, plays_needed_for_next_level, next_target)"""
    level = level_for(plays)
    base = songs_needed(level) if level else 0
    target = songs_needed(level + 1)
    return level, plays - base, target - base, target


def bar(done: int, total: int, size: int = 10) -> str:
    filled = max(0, min(size, int(size * done / total))) if total else 0
    return "█" * filled + "░" * (size - filled)


async def get_plays(user_id: int) -> int:
    doc = await leveldb.find_one({"user_id": user_id})
    return int(doc["plays"]) if doc and "plays" in doc else 0


async def get_top_levels(limit: int = 10) -> list:
    out = []
    async for doc in leveldb.find({"user_id": {"$gt": 0}}).sort(
        "plays", -1
    ).limit(limit):
        out.append((doc["user_id"], int(doc["plays"])))
    return out


async def _announce(chat_id, user_id, name, plays, level):
    from Astraea import app

    _, _, _, target = progress(plays)
    text = (
        f"🎉 <b>ʟᴇᴠᴇʟ ᴜᴘ!</b>\n\n"
        f'<a href="tg://user?id={user_id}">{html.escape(str(name))}</a> '
        f"<b>ʀᴇᴀᴄʜᴇᴅ ʟᴇᴠᴇʟ {level}</b> 🎧\n"
        f"🎵 sᴏɴɢs ᴘʟᴀʏᴇᴅ : <b>{plays}</b>\n"
        f"🚀 ɴᴇxᴛ ʟᴇᴠᴇʟ ᴀᴛ : <b>{target}</b> sᴏɴɢs"
    )
    await app.send_message(
        chat_id, text, parse_mode="html", disable_web_page_preview=True
    )


async def record_play(user_id, chat_id, name):
    """Count one played song for the user; announce a level up if reached."""
    try:
        if not user_id or int(user_id) <= 0:
            return
        doc = await leveldb.find_one_and_update(
            {"user_id": int(user_id)},
            {"$inc": {"plays": 1}},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        plays = int(doc["plays"])
        level = level_for(plays)
        if level > level_for(plays - 1):
            asyncio.create_task(
                _announce(chat_id, int(user_id), name, plays, level)
            )
    except Exception:
        pass  # levels must never break playback
