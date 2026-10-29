#
# Copyright (c) 2026 Team Aqua. All rights reserved.
#
# This file is proprietary. See the LICENSE file in the project root.


from typing import Union

from pyrogram import filters, types
from pyrogram.types import InlineKeyboardMarkup, Message

from config import BANNED_USERS
from strings import get_command, get_string, helpers
from Astraea import app
from Astraea.misc import SUDOERS
from Astraea.utils import help_pannel, menus
from Astraea.utils.database import get_lang, is_commanddelete_on
from Astraea.utils.decorators.language import (LanguageStart,
                                                  languageCB)
from Astraea.utils.inline.help import (help_back_markup,
                                          private_help_panel)

### Command
HELP_COMMAND = get_command("HELP_COMMAND")


def _cb_chat_id(CallbackQuery):
    """Chat of the pressed button.  A Rich Message may not be parsed by
    Pyrogram 1.4.16, so CallbackQuery.message.chat can be missing; the menus
    only have callbacks in private chats, where chat id == user id."""
    chat = getattr(getattr(CallbackQuery, "message", None), "chat", None)
    return getattr(chat, "id", None) or CallbackQuery.from_user.id



@app.on_message(
    filters.command(HELP_COMMAND)
    & filters.private
    & ~filters.edited
    & ~BANNED_USERS
)
async def helper_private(client, message: Message):
    if await is_commanddelete_on(message.chat.id):
        try:
            await message.delete()
        except Exception:
            pass
    await menus.send_help_menu(message.chat.id)


@app.on_callback_query(
    filters.regex("settings_back_helper|hm:help") & ~BANNED_USERS
)
async def help_menu_cb(client, CallbackQuery):
    try:
        await CallbackQuery.answer()
    except Exception:
        pass
    chat_id = _cb_chat_id(CallbackQuery)
    try:
        await CallbackQuery.message.delete()
    except Exception:
        pass
    await menus.send_help_menu(chat_id)


@app.on_callback_query(filters.regex("hm:home") & ~BANNED_USERS)
async def home_menu_cb(client, CallbackQuery):
    try:
        await CallbackQuery.answer()
    except Exception:
        pass
    chat_id = _cb_chat_id(CallbackQuery)
    user = CallbackQuery.from_user
    try:
        await CallbackQuery.message.delete()
    except Exception:
        pass
    await menus.send_home(chat_id, user.id, user.first_name)


@app.on_message(
    filters.command(HELP_COMMAND)
    & filters.group
    & ~filters.edited
    & ~BANNED_USERS
)
@LanguageStart
async def help_com_group(client, message: Message, _):
    await message.reply_text(
        f'{_["help_2"]}\n\nhttps://t.me/{app.username}?start=help',
        disable_web_page_preview=True,
    )


@app.on_callback_query(filters.regex("help_callback") & ~BANNED_USERS)
async def helper_cb(client, CallbackQuery):
    cb = CallbackQuery.data.strip().split(None, 1)[1]
    pages = {
        "hb1": helpers.HELP_1,
        "hb2": helpers.HELP_2,
        "hb3": helpers.HELP_3,
        "hb4": helpers.HELP_4,
        "hb5": helpers.HELP_5,
    }
    if cb not in pages:
        return await CallbackQuery.answer()
    if cb == "hb5" and CallbackQuery.from_user.id not in SUDOERS:
        return await CallbackQuery.answer(
            "𝗢𝗻𝗹𝘆 𝗳𝗼𝗿 𝗦𝘂𝗱𝗼 𝗨𝘀𝗲𝗿𝘀", show_alert=True
        )
    try:
        await CallbackQuery.answer()
    except Exception:
        pass
    chat_id = _cb_chat_id(CallbackQuery)
    try:
        await CallbackQuery.message.delete()
    except Exception:
        pass
    await menus.send_help_page(chat_id, pages[cb])
