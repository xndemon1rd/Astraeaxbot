# Compatibility fixes for Pyrogram 1.4.16
#
# 1. Newer Telegram supergroup/channel IDs (e.g. -1003777707434) and user IDs
#    are larger than the limits hard-coded in Pyrogram 1.4.x, which raises
#    "ValueError: Peer id invalid". The limits are raised to the ones used by
#    newer Pyrogram versions.
# 2. start_client() retries on BadMsgNotification ("msg_id is too low"), which
#    Telegram can send on the very first packet when the clock is slightly off.

import asyncio

from pyrogram import utils
from pyrogram.errors import BadMsgNotification

MIN_CHAT_ID = -999999999999
MAX_USER_ID = 999999999999
MIN_CHANNEL_ID = -1007852516352
MAX_CHANNEL_ID = -1000000000000

for _name, _value in (
    ("MIN_CHAT_ID", MIN_CHAT_ID),
    ("MAX_USER_ID", MAX_USER_ID),
    ("MIN_CHANNEL_ID", MIN_CHANNEL_ID),
    ("MAX_CHANNEL_ID", MAX_CHANNEL_ID),
):
    setattr(utils, _name, _value)


def get_peer_type(peer_id: int) -> str:
    if peer_id < 0:
        if MIN_CHAT_ID <= peer_id:
            return "chat"
        if MIN_CHANNEL_ID <= peer_id < MAX_CHANNEL_ID:
            return "channel"
    elif 0 < peer_id <= MAX_USER_ID:
        return "user"
    raise ValueError(f"Peer id invalid: {peer_id}")


utils.get_peer_type = get_peer_type


async def start_client(client, attempts: int = 5):
    for attempt in range(1, attempts + 1):
        try:
            return await client.start()
        except BadMsgNotification:
            if attempt == attempts:
                raise
            await asyncio.sleep(3)
