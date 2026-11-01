#
# Copyright (c) 2026 Team Aqua. All rights reserved.
#
# This file is proprietary. See the LICENSE file in the project root.

from pyrogram import filters
from pyrogram.types import Message

from strings import get_command
from Astraea import app
from Astraea.misc import SUDOERS
from Astraea.utils.database.memorydatabase import (
    get_active_chats, get_active_video_chats)
from strings.rich import say as _say

# Commands
ACTIVEVC_COMMAND = get_command("ACTIVEVC_COMMAND")
ACTIVEVIDEO_COMMAND = get_command("ACTIVEVIDEO_COMMAND")


@app.on_message(filters.command(ACTIVEVC_COMMAND) & SUDOERS)
async def activevc(_, message: Message):
    mystic = await message.reply_text(
        _say("𝗚𝗲𝘁𝘁𝗶𝗻𝗴 𝗮𝗰𝘁𝗶𝘃𝗲 𝘃𝗼𝗶𝗰𝗲 𝗰𝗵𝗮𝘁𝘀.. 𝗣𝗹𝗲𝗮𝘀𝗲 𝗵𝗼𝗹𝗱", "ACTIVE")
    )
    served_chats = await get_active_chats()
    text = ""
    j = 0
    for x in served_chats:
        try:
            title = (await app.get_chat(x)).title
        except Exception:
            title = "Private Group"
        if (await app.get_chat(x)).username:
            user = (await app.get_chat(x)).username
            text += f"<b>{j + 1}.</b>  [{title}](https://t.me/{user})[`{x}`]\n"
        else:
            text += f"<b>{j + 1}. {title}</b> [`{x}`]\n"
        j += 1
    if not text:
        await mystic.edit_text(_say("𝗡𝗼 𝗔𝗰𝘁𝗶𝘃𝗲 𝗩𝗼𝗶𝗰𝗲 𝗖𝗵𝗮𝘁𝘀", "ACTIVE"))
    else:
        await mystic.edit_text(
            _say(f"**𝗔𝗰𝘁𝗶𝘃𝗲 𝗩𝗼𝗶𝗰𝗲 𝗖𝗵𝗮𝘁𝘀:-**\n\n{text}", "ACTIVE"),
            disable_web_page_preview=True,
        )


@app.on_message(filters.command(ACTIVEVIDEO_COMMAND) & SUDOERS)
async def activevi_(_, message: Message):
    mystic = await message.reply_text(
        _say("𝗚𝗲𝘁𝘁𝗶𝗻𝗴 𝗮𝗰𝘁𝗶𝘃𝗲 𝘃𝗶𝗱𝗲𝗼 𝗰𝗵𝗮𝘁𝘀.. 𝗣𝗹𝗲𝗮𝘀𝗲 𝗵𝗼𝗹𝗱", "ACTIVE")
    )
    served_chats = await get_active_video_chats()
    text = ""
    j = 0
    for x in served_chats:
        try:
            title = (await app.get_chat(x)).title
        except Exception:
            title = "Private Group"
        if (await app.get_chat(x)).username:
            user = (await app.get_chat(x)).username
            text += f"<b>{j + 1}.</b>  [{title}](https://t.me/{user})[`{x}`]\n"
        else:
            text += f"<b>{j + 1}. {title}</b> [`{x}`]\n"
        j += 1
    if not text:
        await mystic.edit_text(_say("𝗡𝗼 𝗔𝗰𝘁𝗶𝘃𝗲 𝗩𝗼𝗶𝗰𝗲 𝗖𝗵𝗮𝘁𝘀", "ACTIVE"))
    else:
        await mystic.edit_text(
            _say(f"**𝗔𝗰𝘁𝗶𝘃𝗲 𝗩𝗶𝗱𝗲𝗼 𝗖𝗮𝗹𝗹𝘀:-**\n\n{text}", "ACTIVE"),
            disable_web_page_preview=True,
        )
