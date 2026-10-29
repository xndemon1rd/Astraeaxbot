#
# Copyright (C) 2021-2022 by TeamYukki, <  >.
#
# This file is part of <  > project,
# and is released under the "GNU v3.0 License Agreement".
# Please see <  >
#
# All rights reserved.

import sys

from pyrogram import Client

from .richtext import assistant_started_text
from .pyrogram_patch import normalize_session_string, start_client

import config

from ..logging import LOGGER

async def _log_assistant_started(client):
    me = await client.get_me()
    name = " ".join(x for x in (me.first_name, me.last_name) if x)
    await client.send_message(
        config.LOG_GROUP_ID,
        assistant_started_text(name, me.id, me.username),
        parse_mode="html",
        disable_web_page_preview=True,
    )


assistants = []
assistantids = []


class Userbot(Client):
    def __init__(self):
        self.one = Client(
            api_id=config.API_ID,
            api_hash=config.API_HASH,
            session_name=normalize_session_string(str(config.STRING1)),
            no_updates=True,
        )
        self.two = Client(
            api_id=config.API_ID,
            api_hash=config.API_HASH,
            session_name=normalize_session_string(str(config.STRING2)),
            no_updates=True,
        )
        self.three = Client(
            api_id=config.API_ID,
            api_hash=config.API_HASH,
            session_name=normalize_session_string(str(config.STRING3)),
            no_updates=True,
        )
        self.four = Client(
            api_id=config.API_ID,
            api_hash=config.API_HASH,
            session_name=normalize_session_string(str(config.STRING4)),
            no_updates=True,
        )
        self.five = Client(
            api_id=config.API_ID,
            api_hash=config.API_HASH,
            session_name=normalize_session_string(str(config.STRING5)),
            no_updates=True,
        )

    async def start(self):
        LOGGER(__name__).info(f"Starting Assistant Clients")
        if config.STRING1:
            await start_client(self.one)
            try:
                await self.one.join_chat("TeamYM")
                await self.one.join_chat("TheAstraea")
                await self.one.join_chat("ASTRIXBOTSUPPORT")
            except:
                pass
            assistants.append(1)
            try:
                await _log_assistant_started(self.one)
            except Exception as e:
                LOGGER(__name__).error(
                    f"Assistant Account 1 could not send to the log Group ({type(e).__name__}: {e}). "
                    "Add the assistant to your log group to make the startup test work."
                )
            get_me = await self.one.get_me()
            self.one.username = get_me.username
            self.one.id = get_me.id
            assistantids.append(get_me.id)
            if get_me.last_name:
                self.one.name = (
                    get_me.first_name + " " + get_me.last_name
                )
            else:
                self.one.name = get_me.first_name
            LOGGER(__name__).info(
                f"Assistant Started as {self.one.name}"
            )
        if config.STRING2:
            await start_client(self.two)
            try:
                await self.two.join_chat("TeamYM")
                await self.two.join_chat("TheAstraea")
                await self.two.join_chat("ASTRIXBOTSUPPORT")
            except:
                pass
            assistants.append(2)
            try:
                await _log_assistant_started(self.two)
            except Exception as e:
                LOGGER(__name__).error(
                    f"Assistant Account 2 could not send to the log Group ({type(e).__name__}: {e}). "
                    "Add the assistant to your log group to make the startup test work."
                )
            get_me = await self.two.get_me()
            self.two.username = get_me.username
            self.two.id = get_me.id
            assistantids.append(get_me.id)
            if get_me.last_name:
                self.two.name = (
                    get_me.first_name + " " + get_me.last_name
                )
            else:
                self.two.name = get_me.first_name
            LOGGER(__name__).info(
                f"Assistant Two Started as {self.two.name}"
            )
        if config.STRING3:
            await start_client(self.three)
            try:
                await self.three.join_chat("TeamYM")
                await self.three.join_chat("TheAstraea")
                await self.three.join_chat("ASTRIXBOTSUPPORT")
            except:
                pass
            assistants.append(3)
            try:
                await _log_assistant_started(self.three)
            except Exception as e:
                LOGGER(__name__).error(
                    f"Assistant Account 3 could not send to the log Group ({type(e).__name__}: {e}). "
                    "Add the assistant to your log group to make the startup test work."
                )
            get_me = await self.three.get_me()
            self.three.username = get_me.username
            self.three.id = get_me.id
            assistantids.append(get_me.id)
            if get_me.last_name:
                self.three.name = (
                    get_me.first_name + " " + get_me.last_name
                )
            else:
                self.three.name = get_me.first_name
            LOGGER(__name__).info(
                f"Assistant Three Started as {self.three.name}"
            )
        if config.STRING4:
            await start_client(self.four)
            try:
                await self.four.join_chat("TeamYM")
                await self.four.join_chat("TheAstraea")
                await self.four.join_chat("ASTRIXBOTSUPPORT")
            except:
                pass
            assistants.append(4)
            try:
                await _log_assistant_started(self.four)
            except Exception as e:
                LOGGER(__name__).error(
                    f"Assistant Account 4 could not send to the log Group ({type(e).__name__}: {e}). "
                    "Add the assistant to your log group to make the startup test work."
                )
            get_me = await self.four.get_me()
            self.four.username = get_me.username
            self.four.id = get_me.id
            assistantids.append(get_me.id)
            if get_me.last_name:
                self.four.name = (
                    get_me.first_name + " " + get_me.last_name
                )
            else:
                self.four.name = get_me.first_name
            LOGGER(__name__).info(
                f"Assistant Four Started as {self.four.name}"
            )
        if config.STRING5:
            await start_client(self.five)
            try:
                await self.five.join_chat("TeamYM")
                await self.five.join_chat("TheAstraea")
                await self.five.join_chat("ASTRIXBOTSUPPORT")
            except:
                pass
            assistants.append(5)
            try:
                await _log_assistant_started(self.five)
            except Exception as e:
                LOGGER(__name__).error(
                    f"Assistant Account 5 could not send to the log Group ({type(e).__name__}: {e}). "
                    "Add the assistant to your log group to make the startup test work."
                )
            get_me = await self.five.get_me()
            self.five.username = get_me.username
            self.five.id = get_me.id
            assistantids.append(get_me.id)
            if get_me.last_name:
                self.five.name = (
                    get_me.first_name + " " + get_me.last_name
                )
            else:
                self.five.name = get_me.first_name
            LOGGER(__name__).info(
                f"Assistant Five Started as {self.five.name}"
            )
