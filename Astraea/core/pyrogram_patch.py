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


# ---------------------------------------------------------------------------
# 3. Coloured inline buttons (Telegram layer 222+ "button styles")
#
# Pyrogram 1.4.16 predates button styles, so the raw TL constructors are added
# here and InlineKeyboardButton.write() is patched to use them:
#   keyboardButtonStyle#4fdd3430   bg_primary (blue) / bg_danger (red) / bg_success (green)
#   keyboardButtonCallback#e62bc960 and keyboardButtonUrl#d80c25ec  (style:flags.10)
# Blue ("primary") is applied to normal buttons, red ("danger") to close /
# delete / stop style buttons. Pass style="primary" | "danger" | "success" to an
# InlineKeyboardButton to force one. Set BUTTON_COLORS=False to turn it off.
# ---------------------------------------------------------------------------

import os
from io import BytesIO

try:
    from pyrogram.raw import types as _raw_types
    from pyrogram.raw.core import TLObject as _TLObject
    from pyrogram.raw.core.primitives import Bytes as _Bytes
    from pyrogram.raw.core.primitives import Int as _Int
    from pyrogram.raw.core.primitives import String as _String
    from pyrogram.types import InlineKeyboardButton as _IKB

    _STYLE_BITS = {"primary": 1, "danger": 2, "success": 4}
    _DANGER_WORDS = (
        "close", "delete", "del ", "remove", "stop", "end", "clear",
        "cancel", "reset", "ban", "block",
    )

    def _style_object(bit: int) -> bytes:
        out = BytesIO()
        out.write(_Int(0x4FDD3430, False))
        out.write(_Int(bit))
        return out.getvalue()

    class _StyledCallbackButton(_TLObject):
        ID = 0xE62BC960
        QUALNAME = "types.KeyboardButtonCallback"
        __slots__ = ["text", "data", "bit"]

        def __init__(self, text, data, bit):
            self.text, self.data, self.bit = text, data, bit

        def write(self, *args) -> bytes:
            out = BytesIO()
            out.write(_Int(self.ID, False))
            out.write(_Int(1 << 10))
            out.write(_style_object(self.bit))
            out.write(_String(self.text))
            out.write(_Bytes(self.data))
            return out.getvalue()

    class _StyledUrlButton(_TLObject):
        ID = 0xD80C25EC
        QUALNAME = "types.KeyboardButtonUrl"
        __slots__ = ["text", "url", "bit"]

        def __init__(self, text, url, bit):
            self.text, self.url, self.bit = text, url, bit

        def write(self, *args) -> bytes:
            out = BytesIO()
            out.write(_Int(self.ID, False))
            out.write(_Int(1 << 10))
            out.write(_style_object(self.bit))
            out.write(_String(self.text))
            out.write(_String(self.url))
            return out.getvalue()

    def _auto_style(button):
        data = button.callback_data
        if isinstance(data, bytes):
            data = data.decode("utf-8", "ignore")
        key = f"{data or ''} {button.text or ''}".lower()
        if (data or "").lower() in ("close", "close_btn") or any(
            w in key for w in _DANGER_WORDS
        ):
            return "danger"
        return "primary"

    _orig_init = _IKB.__init__
    _orig_write = _IKB.write

    def _init(self, *args, style=None, **kwargs):
        _orig_init(self, *args, **kwargs)
        self.style = style

    def _write(self):
        raw = _orig_write(self)
        if os.getenv("BUTTON_COLORS", "True").strip().lower() in (
            "0", "false", "no", "off",
        ):
            return raw
        try:
            bit = _STYLE_BITS.get(
                getattr(self, "style", None) or _auto_style(self)
            )
            if not bit:
                return raw
            if isinstance(raw, _raw_types.KeyboardButtonCallback):
                if getattr(raw, "requires_password", None):
                    return raw
                return _StyledCallbackButton(raw.text, raw.data, bit)
            if isinstance(raw, _raw_types.KeyboardButtonUrl):
                return _StyledUrlButton(raw.text, raw.url, bit)
        except Exception:
            pass
        return raw

    _IKB.__init__ = _init
    _IKB.write = _write
except Exception as _e:  # never stop the bot because of colours
    print(f"[button colours disabled] {_e!r}")
