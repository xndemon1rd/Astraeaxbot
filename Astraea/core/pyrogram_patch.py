# Compatibility fixes for Pyrogram 1.4.16
#
# 1. Newer Telegram supergroup/channel IDs (e.g. -1003777707434) and user IDs
#    are larger than the limits hard-coded in Pyrogram 1.4.x, which raises
#    "ValueError: Peer id invalid". The limits are raised to the ones used by
#    newer Pyrogram versions.
# 2. start_client() retries on BadMsgNotification ("msg_id is too low"), which
#    Telegram can send on the very first packet when the clock is slightly off.

import asyncio
import base64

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


def normalize_session_string(value):
    """Convert Pyrogram v2 / old-format session strings to the Pyrogram 1.4.x
    format so they can be used with this bot. Other values are returned as is."""
    s = str(value).strip()
    try:
        raw = base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
    except Exception:
        return s
    if len(raw) == 271:  # Pyrogram 2.x: dc_id, api_id, test_mode, key, user_id, is_bot
        raw = raw[:1] + raw[5:]
    elif len(raw) == 263:  # old format with a 32-bit user id
        raw = raw[:258] + b"\x00\x00\x00\x00" + raw[258:]
    else:
        return s
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")
