#
# Copyright (c) 2026 Team Aqua. All rights reserved.
#
# This file is proprietary. See the LICENSE file in the project root.

import asyncio

from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from config import PLAYLIST_IMG_URL, PRIVATE_BOT_MODE, adminlist
from strings import get_string
from Astraea import YouTube, app
from Astraea.misc import SUDOERS
from Astraea.utils.database import (get_cmode, get_lang,
                                       get_playmode, get_playtype,
                                       is_active_chat,
                                       is_commanddelete_on,
                                       is_served_private_chat)
from Astraea.utils.database.memorydatabase import is_maintenance
from Astraea.utils.inline.playlist import botplaylist_markup
from strings.rich import say as _say


async def _delete_quietly(message):
    try:
        await message.delete()
    except Exception:
        pass


async def _warm(message):
    """Start searching / resolving the audio now, before settings are read.

    Only audio plays are warmed (video uses another path).  Never raises.
    """
    try:
        reply = message.reply_to_message
        if reply and (
            reply.audio or reply.voice or reply.video or reply.document
        ):
            return
        cmd = message.command or []
        if not cmd or not message.text:
            return
        name = cmd[0]
        if (
            name[:1] == "v"
            or "-v" in message.text
            or (len(name) > 1 and name[1] == "v")
        ):
            return
        url = await YouTube.url(message)
        if url:
            if await YouTube.exists(url) and "playlist" not in url:
                YouTube.warm(url, link=url)
            return
        if len(cmd) >= 2:
            YouTube.warm(message.text.split(None, 1)[1])
    except Exception:
        pass


def PlayWrapper(command):
    async def wrapper(client, message):
        if await is_maintenance() is False:
            if message.from_user.id not in SUDOERS:
                return await message.reply_text(
                    _say("𝗕𝗼𝘁 𝗶𝘀 𝘂𝗻𝗱𝗲𝗿 𝗺𝗮𝗶𝗻𝘁𝗲𝗻𝗮𝗻𝗰𝗲. 𝗣𝗹𝗲𝗮𝘀𝗲 𝘄𝗮𝗶𝘁 𝗳𝗼𝗿 𝘀𝗼𝗺𝗲 𝘁𝗶𝗺𝗲...", "PLAYER")
                )
        if PRIVATE_BOT_MODE == str(True):
            if not await is_served_private_chat(message.chat.id):
                await message.reply_text(
                    _say("**𝗣𝗿𝗶𝘃𝗮𝘁𝗲 𝗠𝘂𝘀𝗶𝗰 𝗕𝗼𝘁**\n\n𝗢𝗻𝗹𝘆 𝗳𝗼𝗿 𝗮𝘂𝘁𝗵𝗼𝗿𝗶𝘇𝗲𝗱 𝗰𝗵𝗮𝘁𝘀 𝗳𝗿𝗼𝗺 𝘁𝗵𝗲 𝗼𝘄𝗻𝗲𝗿. 𝗔𝘀𝗸 𝗺𝘆 𝗼𝘄𝗻𝗲𝗿 𝘁𝗼 𝗮𝗹𝗹𝗼𝘄 𝘆𝗼𝘂𝗿 𝗰𝗵𝗮𝘁 𝗳𝗶𝗿𝘀𝘁.", "PLAYER")
                )
                return await app.leave_chat(message.chat.id)
        # start the search / stream lookup right away; it runs while the
        # settings below are read and the status message is sent
        await _warm(message)
        if await is_commanddelete_on(message.chat.id):
            # no need to wait for Telegram to delete the command message
            asyncio.ensure_future(_delete_quietly(message))
        language = await get_lang(message.chat.id)
        _ = get_string(language)
        audio_telegram = (
            (
                message.reply_to_message.audio
                or message.reply_to_message.voice
            )
            if message.reply_to_message
            else None
        )
        video_telegram = (
            (
                message.reply_to_message.video
                or message.reply_to_message.document
            )
            if message.reply_to_message
            else None
        )
        url = await YouTube.url(message)
        if (
            audio_telegram is None
            and video_telegram is None
            and url is None
        ):
            if len(message.command) < 2:
                if "stream" in message.command:
                    return await message.reply_text(_["str_1"])
                buttons = botplaylist_markup(_)
                return await message.reply_photo(
                    photo=PLAYLIST_IMG_URL,
                    caption=_["playlist_1"],
                    reply_markup=InlineKeyboardMarkup(buttons),
                )
        if message.sender_chat:
            upl = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            text="𝗛𝗼𝘄 𝘁𝗼 𝗙𝗶𝘅 𝘁𝗵𝗶𝘀? ",
                            callback_data="AnonymousAdmin",
                        ),
                    ]
                ]
            )
            return await message.reply_text(
                _["general_4"], reply_markup=upl
            )
        if message.command[0][0] == "c":
            chat_id = await get_cmode(message.chat.id)
            if chat_id is None:
                return await message.reply_text(_["setting_12"])
            try:
                chat = await app.get_chat(chat_id)
            except:
                return await message.reply_text(_["cplay_4"])
            channel = chat.title
        else:
            chat_id = message.chat.id
            channel = None
        playmode = await get_playmode(message.chat.id)
        playty = await get_playtype(message.chat.id)
        if playty != "Everyone":
            if message.from_user.id not in SUDOERS:
                admins = adminlist.get(message.chat.id)
                if not admins:
                    return await message.reply_text(_["admin_18"])
                else:
                    if message.from_user.id not in admins:
                        return await message.reply_text(_["play_4"])
        if message.command[0][0] == "v":
            video = True
        else:
            if "-v" in message.text:
                video = True
            else:
                video = True if message.command[0][1] == "v" else None
        if message.command[0][-1] == "e":
            if not await is_active_chat(chat_id):
                return await message.reply_text(_["play_18"])
            fplay = True
        else:
            fplay = None
        return await command(
            client,
            message,
            _,
            chat_id,
            video,
            channel,
            playmode,
            url,
            fplay,
        )

    return wrapper
