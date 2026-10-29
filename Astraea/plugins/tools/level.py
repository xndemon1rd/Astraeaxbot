# /level  - show your music level and progress (reply to someone to see theirs)
# /toplevel - top 10 listeners by level

import html

from pyrogram import filters
from pyrogram.types import Message

from config import BANNED_USERS
from Astraea import app
from Astraea.utils.levels import (bar, get_plays, get_top_levels,
                                  level_for, progress)


@app.on_message(
    filters.command(["level", "rank", "mylevel"])
    & ~filters.edited
    & ~BANNED_USERS
)
async def level_cmd(client, message: Message):
    user = (
        message.reply_to_message.from_user
        if message.reply_to_message and message.reply_to_message.from_user
        else message.from_user
    )
    if not user or user.is_bot:
        return
    plays = await get_plays(user.id)
    level, done, need, target = progress(plays)
    name = html.escape(user.first_name or "User")
    text = (
        f'🎧 <b>ʟᴇᴠᴇʟ ᴄᴀʀᴅ</b> — <a href="tg://user?id={user.id}">{name}</a>\n\n'
        f"⭐ ʟᴇᴠᴇʟ : <b>{level}</b>\n"
        f"🎵 sᴏɴɢs ᴘʟᴀʏᴇᴅ : <b>{plays}</b>\n"
        f"🚀 ɴᴇxᴛ ʟᴇᴠᴇʟ ᴀᴛ : <b>{target}</b> sᴏɴɢs\n\n"
        f"<code>{bar(done, need)}</code> {done}/{need}"
    )
    await message.reply_text(
        text, parse_mode="html", disable_web_page_preview=True
    )


@app.on_message(
    filters.command(["toplevel", "toplevels", "leaderboard"])
    & ~filters.edited
    & ~BANNED_USERS
)
async def top_level_cmd(client, message: Message):
    rows = await get_top_levels(10)
    if not rows:
        return await message.reply_text("ɴᴏ ᴏɴᴇ ʜᴀs ʟᴇᴠᴇʟᴇᴅ ᴜᴘ ʏᴇᴛ. ᴘʟᴀʏ sᴏᴍᴇ sᴏɴɢs!")
    lines = ["🏆 <b>ᴛᴏᴘ ʟɪsᴛᴇɴᴇʀs</b>\n"]
    for i, (uid, plays) in enumerate(rows, 1):
        try:
            u = await app.get_users(uid)
            name = html.escape(u.first_name or str(uid))
        except Exception:
            name = str(uid)
        lines.append(
            f'{i}. <a href="tg://user?id={uid}">{name}</a> — '
            f"ʟᴠʟ <b>{level_for(plays)}</b> • {plays} sᴏɴɢs"
        )
    await message.reply_text(
        "\n".join(lines), parse_mode="html", disable_web_page_preview=True
    )
