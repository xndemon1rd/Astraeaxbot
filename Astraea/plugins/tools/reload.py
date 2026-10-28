#
# Copyright (C) 2021-2022 by TeamYukki, <  >.
#
# This file is part of <  > project,
# and is released under the "GNU v3.0 License Agreement".
# Please see <  >
#
# All rights reserved.
import asyncio

from pyrogram import filters
from pyrogram.types import CallbackQuery, Message

from config import BANNED_USERS, MUSIC_BOT_NAME, adminlist, lyrical
from strings import get_command
from Astraea import app
from Astraea.core.call import Astraea
from Astraea.misc import db
from Astraea.utils.database import get_authuser_names, get_cmode
from Astraea.utils.decorators import (ActualAdminCB, AdminActual,
                                         language)
from Astraea.utils.formatters import alpha_to_int

### Multi-Lang Commands
RELOAD_COMMAND = get_command("RELOAD_COMMAND")
RESTART_COMMAND = get_command("RESTART_COMMAND")


@app.on_message(
    filters.command(RELOAD_COMMAND)
    & filters.group
    & ~filters.edited
    & ~BANNED_USERS
)
@language
async def reload_admin_cache(client, message: Message, _):
    try:
        chat_id = message.chat.id
        admins = await app.get_chat_members(
            chat_id, filter="administrators"
        )
        authusers = await get_authuser_names(chat_id)
        adminlist[chat_id] = []
        for user in admins:
            if user.can_manage_voice_chats:
                adminlist[chat_id].append(user.user.id)
        for user in authusers:
            user_id = await alpha_to_int(user)
            adminlist[chat_id].append(user_id)
        await message.reply_text(_["admin_20"])
    except:
        await message.reply_text(
            "𝗙𝗮𝗶𝗹𝗲𝗱 𝘁𝗼 𝗿𝗲𝗹𝗼𝗮𝗱 𝗮𝗱𝗺𝗶𝗻𝗰𝗮𝗰𝗵𝗲. 𝗠𝗮𝗸𝗲 𝘀𝘂𝗿𝗲 𝗕𝗼𝘁 𝗶𝘀 𝗮𝗱𝗺𝗶𝗻 𝗶𝗻 𝘆𝗼𝘂𝗿 𝗰𝗵𝗮𝘁."
        )


@app.on_message(
    filters.command(RESTART_COMMAND)
    & filters.group
    & ~filters.edited
    & ~BANNED_USERS
)
@AdminActual
async def restartbot(client, message: Message, _):
    mystic = await message.reply_text(
        f"𝗣𝗹𝗲𝗮𝘀𝗲 𝗪𝗮𝗶𝘁.. 𝗥𝗲𝘀𝘁𝗮𝗿𝘁𝗶𝗻𝗴 {MUSIC_BOT_NAME} 𝗳𝗼𝗿 𝘆𝗼𝘂𝗿 𝗰𝗵𝗮𝘁.."
    )
    await asyncio.sleep(1)
    try:
        db[message.chat.id] = []
        await Astraea.stop_stream(message.chat.id)
    except:
        pass
    chat_id = await get_cmode(message.chat.id)
    if chat_id:
        try:
            await app.get_chat(chat_id)
        except:
            pass
        try:
            db[chat_id] = []
            await Astraea.stop_stream(chat_id)
        except:
            pass
    return await mystic.edit_text(
        "𝗦𝘂𝗰𝗰𝗲𝘀𝘀𝗳𝘂𝗹𝗹𝘆 𝗿𝗲𝘀𝘁𝗮𝗿𝘁𝗲𝗱. 𝗧𝗿𝘆 𝗽𝗹𝗮𝘆𝗶𝗻𝗴 𝗻𝗼𝘄.."
    )


@app.on_callback_query(filters.regex("close") & ~BANNED_USERS)
async def close_menu(_, CallbackQuery):
    try:
        await CallbackQuery.message.delete()
        await CallbackQuery.answer()
    except:
        return


@app.on_callback_query(filters.regex("close") & ~BANNED_USERS)
async def close_menu(_, CallbackQuery):
    try:
        await CallbackQuery.message.delete()
        await CallbackQuery.answer()
    except:
        return


@app.on_callback_query(
    filters.regex("stop_downloading") & ~BANNED_USERS
)
@ActualAdminCB
async def stop_download(client, CallbackQuery: CallbackQuery, _):
    message_id = CallbackQuery.message.message_id
    task = lyrical.get(message_id)
    if not task:
        return await CallbackQuery.answer(
            "𝗗𝗼𝘄𝗻𝗹𝗼𝗮𝗱𝗶𝗻𝗴 𝗮𝗹𝗿𝗲𝗮𝗱𝘆 𝗖𝗼𝗺𝗽𝗹𝗲𝘁𝗲𝗱.", show_alert=True
        )
    if task.done() or task.cancelled():
        return await CallbackQuery.answer(
            "𝗗𝗼𝘄𝗻𝗹𝗼𝗮𝗱𝗶𝗻𝗴 𝗮𝗹𝗿𝗲𝗮𝗱𝘆 𝗖𝗼𝗺𝗽𝗹𝗲𝘁𝗲𝗱 𝗼𝗿 𝗖𝗮𝗻𝗰𝗲𝗹𝗹𝗲𝗱.",
            show_alert=True,
        )
    if not task.done():
        try:
            task.cancel()
            try:
                lyrical.pop(message_id)
            except:
                pass
            await CallbackQuery.answer(
                "𝗗𝗼𝘄𝗻𝗹𝗼𝗮𝗱𝗶𝗻𝗴 𝗖𝗮𝗻𝗰𝗲𝗹𝗹𝗲𝗱", show_alert=True
            )
            return await CallbackQuery.edit_message_text(
                f"𝗗𝗼𝘄𝗻𝗹𝗼𝗮𝗱 𝗖𝗮𝗻𝗰𝗲𝗹𝗹𝗲𝗱 𝗯𝘆 {CallbackQuery.from_user.mention}"
            )
        except:
            return await CallbackQuery.answer(
                "𝗙𝗮𝗶𝗹𝗲𝗱 𝘁𝗼 𝘀𝘁𝗼𝗽 𝘁𝗵𝗲 𝗗𝗼𝘄𝗻𝗹𝗼𝗮𝗱𝗶𝗻𝗴.", show_alert=True
            )
    await CallbackQuery.answer(
        "𝗙𝗮𝗶𝗹𝗲𝗱 𝘁𝗼 𝗿𝗲𝗰𝗼𝗴𝗻𝗶𝘇𝗲 𝘁𝗵𝗲 𝗿𝘂𝗻𝗻𝗶𝗻𝗴 𝘁𝗮𝘀𝗸", show_alert=True
    )
