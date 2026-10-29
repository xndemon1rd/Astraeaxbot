#
# Copyright (c) 2026 Team Aqua. All rights reserved.
#
# This file is proprietary. See the LICENSE file in the project root.

from pyrogram import filters
from pyrogram.types import Message

from config import BANNED_USERS, adminlist
from Astraea import app
from Astraea.misc import SUDOERS, db
from Astraea.utils.database import is_nonadmin_chat


# /close (tapped from the play card) deletes the card; music keeps playing.
# Not wrapped in AdminRightsCheck: that decorator treats every command that
# starts with "c" as a channel-play command.
@app.on_message(
    filters.command(["close"])
    & filters.group
    & ~filters.edited
    & ~BANNED_USERS
)
async def close_card(client, message: Message):
    user = message.from_user
    if not user:
        return
    chat_id = message.chat.id
    allowed = user.id in SUDOERS or await is_nonadmin_chat(chat_id)
    if not allowed:
        allowed = user.id in (adminlist.get(chat_id) or [])
    if not allowed:
        return
    card = None
    try:
        card = db[chat_id][0].get("mystic")
    except Exception:
        pass
    if card is not None:
        try:
            await card.delete()
        except Exception:
            pass
    try:
        await message.delete()
    except Exception:
        pass
