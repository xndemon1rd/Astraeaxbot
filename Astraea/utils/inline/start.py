#
# Copyright (C) 2021-2022 by TeamYukki, <  >.
#
# This file is part of <  > project,
# and is released under the "GNU v3.0 License Agreement".
# Please see <  >
#
# All rights reserved.

from typing import Union

from pyrogram.types import InlineKeyboardButton

from config import SUPPORT_CHANNEL, SUPPORT_GROUP
from Astraea import app


def start_pannel(_):
    buttons = [
        [
            InlineKeyboardButton(
                text=_["S_B_1"],
                url=f"https://t.me/{app.username}?start=help",
            ),
            InlineKeyboardButton(
                text=_["S_B_2"], callback_data="settings_helper"
            ),
        ],
    ]
    if SUPPORT_CHANNEL and SUPPORT_GROUP:
        buttons.append(
            [
                InlineKeyboardButton(
                    text=_["S_B_4"], url=f"{SUPPORT_CHANNEL}"
                ),
                InlineKeyboardButton(
                    text=_["S_B_3"], url=f"{SUPPORT_GROUP}"
                ),
            ]
        )
    else:
        if SUPPORT_CHANNEL:
            buttons.append(
                [
                    InlineKeyboardButton(
                        text=_["S_B_4"], url=f"{SUPPORT_CHANNEL}"
                    )
                ]
            )
        if SUPPORT_GROUP:
            buttons.append(
                [
                    InlineKeyboardButton(
                        text=_["S_B_3"], url=f"{SUPPORT_GROUP}"
                    )
                ]
            )
    return buttons


def private_panel(_, BOT_USERNAME, OWNER: Union[bool, int] = None):
    """Build Astraea's compact private /start keyboard."""
    username = BOT_USERNAME or app.username
    buttons = [
        [
            InlineKeyboardButton(
                text="➕ 𝐀ᴅᴅ 𝐌ᴇ 𝐓ᴏ 𝐘ᴏᴜʀ 𝐆ʀᴏᴜᴘ",
                url=f"https://t.me/{username}?startgroup=true",
            )
        ],
        [
            InlineKeyboardButton(
                text="⚙️ 𝐒ᴇᴛᴛɪɴɢꜱ",
                callback_data="settings_helper",
            ),
            InlineKeyboardButton(
                text="✨ 𝐅ᴇᴀᴛᴜʀᴇꜱ",
                callback_data="settings_back_helper",
            ),
        ],
    ]
    support_row = []
    if SUPPORT_CHANNEL:
        support_row.append(
            InlineKeyboardButton(
                text="📢 𝐂ʜᴀɴɴᴇʟ", url=f"{SUPPORT_CHANNEL}"
            )
        )
    if SUPPORT_GROUP:
        support_row.append(
            InlineKeyboardButton(
                text="💬 𝐆ʀᴏᴜᴘ", url=f"{SUPPORT_GROUP}"
            )
        )
    if support_row:
        buttons.append(support_row)
    return buttons
