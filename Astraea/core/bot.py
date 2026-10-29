#
# Copyright (C) 2021-2022 by TeamYukki, <  >.
#
# This file is part of <  > project,
# and is released under the "GNU v3.0 License Agreement".
# Please see <  >
#
# All rights reserved.

import asyncio
import sys

from pyrogram import Client
from pyrogram.errors import BadMsgNotification, FloodWait
from pyrogram.types import BotCommand

import config

from ..logging import LOGGER


class AstraeaBot(Client):
    def __init__(self):
        LOGGER(__name__).info(f"Starting Bot")
        super().__init__(
            ":memory:",
            api_id=config.API_ID,
            api_hash=config.API_HASH,
            bot_token=config.BOT_TOKEN,
        )

    async def start(self):
        # Telegram can reject the first packet with "msg_id is too low"
        # (BadMsgNotification 16). Pyrogram syncs its clock from the reply,
        # so retrying a few times normally fixes it.
        attempt = 0
        while True:
            try:
                await super().start()
                break
            except BadMsgNotification as e:
                attempt += 1
                LOGGER(__name__).warning(
                    f"Time sync error ({e}). Retrying {attempt}/5..."
                )
                if attempt >= 5:
                    raise
                await asyncio.sleep(3)
            except FloodWait as e:
                wait = getattr(e, "value", None) or getattr(e, "x", None) or 60
                LOGGER(__name__).warning(
                    f"Telegram FloodWait: waiting {wait} seconds before logging in again..."
                )
                await asyncio.sleep(int(wait) + 5)
        get_me = await self.get_me()
        self.username = get_me.username
        self.id = get_me.id
        try:
            await self.send_message(
                config.LOG_GROUP_ID, "Bot Started"
            )
        except Exception as e:
            LOGGER(__name__).error(
                f"Bot has failed to access the log Group (LOGGER_ID={config.LOG_GROUP_ID}). Reason: {type(e).__name__}: {e}"
            )
            sys.exit()
        if config.SET_CMDS == str(True):
            try:
                await self.set_bot_commands(
                    [
                        BotCommand("ping", "Check that bot is alive or dead"),
                        BotCommand("play", "Starts playing the requested song"),
                        BotCommand("skip", "Moves to the next track in queue"),
                        BotCommand("pause", "Pause the current playing song"),
                        BotCommand("resume", "Resume the paused song"),
                        BotCommand("end", "Clear the queue and leave voice chat"),
                        BotCommand("shuffle", "Randomly shuffles the queued playlist."),
                        BotCommand("playmode", "Allows you to change the default playmode for your chat"),
                        BotCommand("settings", "Open the settings of the music bot for your chat.")
                        ]
                    )
            except:
                pass
        else:
            pass
        a = await self.get_chat_member(config.LOG_GROUP_ID, self.id)
        if a.status != "administrator":
            LOGGER(__name__).error(
                "Please promote Bot as Admin in Logger Group"
            )
            sys.exit()
        if get_me.last_name:
            self.name = get_me.first_name + " " + get_me.last_name
        else:
            self.name = get_me.first_name
        LOGGER(__name__).info(f"MusicBot Started as {self.name}")
