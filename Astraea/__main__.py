#
# Copyright (c) 2026 Team Aqua. All rights reserved.
#
# This file is proprietary. See the LICENSE file in the project root.

import asyncio
import importlib
import sys

from pyrogram import idle
from pytgcalls.exceptions import NoActiveGroupCall

import config
from config import BANNED_USERS
from Astraea import LOGGER, app, userbot
from Astraea.core.call import Astraea
from Astraea.plugins import ALL_MODULES
from Astraea.utils.database import get_banned_users, get_gbanned

loop = asyncio.get_event_loop()


async def init():
    if (
        not config.STRING1
        and not config.STRING2
        and not config.STRING3
        and not config.STRING4
        and not config.STRING5
    ):
        LOGGER("Astraea").error(
            "No Assistant Clients Vars Defined!.. Exiting Process."
        )
        return
    if (
        not config.SPOTIFY_CLIENT_ID
        and not config.SPOTIFY_CLIENT_SECRET
    ):
        LOGGER("Astraea").warning(
            "No Spotify Vars defined. Your bot won't be able to play spotify queries."
        )
    try:
        users = await get_gbanned()
        for user_id in users:
            BANNED_USERS.add(user_id)
        users = await get_banned_users()
        for user_id in users:
            BANNED_USERS.add(user_id)
    except:
        pass
    await app.start()
    for all_module in ALL_MODULES:
        importlib.import_module("Astraea.plugins" + all_module)
    LOGGER("Astraea.plugins").info(
        "Successfully Imported Modules "
    )
    await userbot.start()
    await Astraea.start()
    try:
        await Astraea.stream_call(
            "http://docs.evostream.com/sample_content/assets/sintel1m720p.mp4"
        )
    except NoActiveGroupCall:
        LOGGER("Astraea").warning(
            "Logger Group's Voice Call is not active. Turn it on and keep it running to enable the startup stream test."
        )
    except:
        pass
    await Astraea.decorators()
    # smart music cache (off unless CACHE_CHANNELS is configured)
    try:
        from Astraea import YouTube
        from Astraea.core.mongo import mongodb
        from smartcache import runtime as smartcache

        await smartcache.start(app, mongodb, YouTube)
    except Exception:
        LOGGER("Astraea").exception(
            "Smart cache failed to start; continuing without it"
        )
    LOGGER("Astraea").info("Astraea Music Bot Started Successfully")
    await idle()
    try:
        from smartcache import runtime as smartcache

        await smartcache.stop()
    except Exception:
        pass


if __name__ == "__main__":
    loop.run_until_complete(init())
    LOGGER("Astraea").info("Stopping Astraea Music Bot! GoodBye")
