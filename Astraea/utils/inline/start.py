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
    """Build Astraea's private /start keyboard."""
    username = BOT_USERNAME or app.username
    buttons = [
        [
            InlineKeyboardButton(
                text="⌜ ᴋɪᴅɴᴀᴩ ᴍᴇ ⌟",
                url=f"https://t.me/{username}?startgroup=true",
            ),
            InlineKeyboardButton(
                text="⌜ ꜰᴇᴀᴛᴜʀᴇꜱ ⌟",
                callback_data="settings_back_helper",
            ),
        ],
    ]
    row = []
    if SUPPORT_GROUP:
        row.append(
            InlineKeyboardButton(
                text="⌜ ꜱᴜᴩᴩᴏʀᴛ ⌟", url=f"{SUPPORT_GROUP}"
            )
        )
    if SUPPORT_CHANNEL:
        row.append(
            InlineKeyboardButton(
                text="⌜ ᴄʜᴀɴɴᴇʟ ⌟", url=f"{SUPPORT_CHANNEL}"
            )
        )
    if row:
        buttons.append(row)
    return buttons
