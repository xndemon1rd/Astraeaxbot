#
# Copyright (c) 2026 Team Aqua. All rights reserved.
#
# This file is proprietary. See the LICENSE file in the project root.

from pyrogram import filters

import config
from strings import get_command
from Astraea import app
from Astraea.misc import SUDOERS
from Astraea.utils.database import autoend_off, autoend_on
from Astraea.utils.decorators.language import language
from strings.rich import say as _say

# Commands
AUTOEND_COMMAND = get_command("AUTOEND_COMMAND")


@app.on_message(filters.command(AUTOEND_COMMAND) & SUDOERS)
async def auto_end_stream(client, message):
    usage = "**Usage:**\n\n/autoend [enable|disable]"
    if len(message.command) != 2:
        return await message.reply_text(usage)
    state = message.text.split(None, 1)[1].strip()
    state = state.lower()
    if state == "enable":
        await autoend_on()
        await message.reply_text(
            _say("𝗔𝘂𝘁𝗼 𝗘𝗻𝗱 𝗦𝘁𝗿𝗲𝗮𝗺 𝗘𝗻𝗮𝗯𝗹𝗲𝗱.\n\n𝗕𝗼𝘁 𝘄𝗶𝗹𝗹 𝗹𝗲𝗮𝘃𝗲 𝘃𝗼𝗶𝗰𝗲 𝗰𝗵𝗮𝘁 𝗮𝘂𝘁𝗼𝗺𝗮𝘁𝗶𝗰𝗮𝗹𝗹𝘆 𝗮𝗳𝘁𝗲𝗿 3 𝗺𝗶𝗻𝘀 𝗶𝗳 𝗻𝗼 𝗼𝗻𝗲 𝗶𝘀 𝗹𝗶𝘀𝘁𝗲𝗻𝗶𝗻𝗴 𝘄𝗶𝘁𝗵 𝗮 𝘄𝗮𝗿𝗻𝗶𝗻𝗴 𝗺𝗲𝘀𝘀𝗮𝗴𝗲..", "AUTO END")
        )
    elif state == "disable":
        await autoend_off()
        await message.reply_text(_say("𝗔𝘂𝘁𝗼 𝗘𝗻𝗱 𝗦𝘁𝗿𝗲𝗮𝗺 𝗗𝗶𝘀𝗮𝗯𝗹𝗲𝗱.", "AUTO END"))
    else:
        await message.reply_text(usage)
