#
# Copyright (c) 2026 Team Aqua. All rights reserved.
#
# This file is proprietary. See the LICENSE file in the project root.

from pyrogram import filters
from pyrogram.types import Message

from config import BANNED_USERS, adminlist
from Astraea import app
from Astraea.misc import SUDOERS
from Astraea.utils.database import is_nonadmin_chat
from Astraea.utils import autoplay
from Astraea.utils.card import refresh_card
from Astraea.utils.decorators import AdminRightsCheck
from strings.rich import say as _say


# /autoplay            -> toggle (this is what the play card's [ /autoplay ] does)
# /autoplay on | off   -> set explicitly
@app.on_message(
    filters.command(["autoplay"])
    & filters.group
    & ~filters.edited
    & ~BANNED_USERS
)
@AdminRightsCheck
async def autoplay_cmd(cli, message: Message, _, chat_id):
    arg = message.command[1].lower() if len(message.command) > 1 else ""
    if arg in ("on", "enable"):
        state = True
    elif arg in ("off", "disable"):
        state = False
    elif arg == "":
        state = not await autoplay.is_enabled(chat_id)
    else:
        return await message.reply_text(_say("𝗨𝘀𝗮𝗴𝗲: /autoplay [on|off]", "AUTOPLAY"))
    await autoplay.set_enabled(chat_id, state)
    await refresh_card(chat_id)
    by = message.from_user.first_name
    if state:
        return await message.reply_text(
            _say(f"✅ 𝗔𝘂𝘁𝗼𝗽𝗹𝗮𝘆 𝗢𝗡 𝗯𝘆 {by}\n𝗥𝗮𝗻𝗱𝗼𝗺 𝘀𝗼𝗻𝗴𝘀 𝘄𝗶𝗹𝗹 𝗽𝗹𝗮𝘆 𝘄𝗵𝗲𝗻 𝘁𝗵𝗲 𝗾𝘂𝗲𝘂𝗲 𝗲𝗻𝗱𝘀.", "AUTOPLAY")
        )
    return await message.reply_text(_say(f"⛔ 𝗔𝘂𝘁𝗼𝗽𝗹𝗮𝘆 𝗢𝗙𝗙 𝗯𝘆 {by}", "AUTOPLAY"))


# the [ AUTOPLAY | ON/OFF ] button of the play card
@app.on_callback_query(filters.regex("^AutoplayToggle") & ~BANNED_USERS)
async def autoplay_button(client, cq):
    chat_id = int(cq.data.split()[1])
    user = cq.from_user.id
    here = cq.message.chat.id
    if not await is_nonadmin_chat(here) and user not in SUDOERS:
        if user not in (adminlist.get(here) or []):
            return await cq.answer("Only admins can use this.", show_alert=True)
    state = not await autoplay.is_enabled(chat_id)
    await autoplay.set_enabled(chat_id, state)
    await cq.answer("Autoplay ON" if state else "Autoplay OFF")
    await refresh_card(chat_id)
