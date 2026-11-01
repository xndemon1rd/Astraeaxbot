# Shared button-colour rules (Shizu style).
#
#   red    ("danger")  : Close, destructive buttons (delete, cancel...) and the
#                        Pause / Resume toggle of the player card
#   blue   ("primary") : everything else (skip, end, play, support,
#                        navigation, settings, stats...)
#
# There is no green: an explicit style="success" is treated as blue.
#
# This module has no third-party imports on purpose: it is used both by the
# Pyrogram patch (core/pyrogram_patch.py, normal InlineKeyboardButtons) and by
# the raw Bot API helper (utils/botapi.py).
#
# An explicit style="primary" | "danger" on a button always wins.
# Set BUTTON_COLORS=False in the environment to turn every colour off.

import os
import re

PRIMARY = "primary"
DANGER = "danger"
SUCCESS = "success"
DEFAULT = "default"  # Telegram's plain grey button (no colour at all)

# ── callback_data rules ───────────────────────────────────────────────────────
# The first word of callback_data (text before the first space, "|" or ":")
# is matched exactly, so "del_back_playlist" is NOT caught by "del_playlist".
_RED_CALLBACKS = {
    "close",
    "forceclose",
    "delete_warning",
    "delete_whole_playlist",
    "del_playlist",
    "stop_downloading",
}

# ── text rules (whole words, after small-caps / bold-unicode is un-styled) ────
_RED_WORDS = {"close", "delete", "remove", "cancel", "clear", "pause", "resume"}

_SMALLCAPS = str.maketrans(
    {
        "ᴀ": "a", "ʙ": "b", "ᴄ": "c", "ᴅ": "d", "ᴇ": "e", "ꜰ": "f",
        "ɢ": "g", "ʜ": "h", "ɪ": "i", "ᴊ": "j", "ᴋ": "k", "ʟ": "l",
        "ᴍ": "m", "ɴ": "n", "ᴏ": "o", "ᴘ": "p", "ᴩ": "p", "ǫ": "q",
        "ʀ": "r", "ꜱ": "s", "ᴛ": "t", "ᴜ": "u", "ᴠ": "v", "ᴡ": "w",
        "ʏ": "y", "ᴢ": "z",
    }
)


def colors_enabled() -> bool:
    return os.getenv("BUTTON_COLORS", "True").strip().lower() not in (
        "0", "false", "no", "off",
    )


def _plain(text) -> str:
    """'⌜ ᴄʟᴏsᴇ ⌟' / '𝗖𝗹𝗼𝘀𝗲' -> 'close' (letters only, lower-case)."""
    import unicodedata

    t = unicodedata.normalize("NFKC", str(text or "")).lower()
    return t.translate(_SMALLCAPS)


def _first_word(data) -> str:
    if isinstance(data, bytes):
        data = data.decode("utf-8", "ignore")
    data = str(data or "").strip().lower()
    return re.split(r"[ |:]", data, 1)[0]


def resolve(text=None, callback_data=None, url=None, style=None):
    """Return "primary" (blue) or "danger" (red), never green.

    Only style="default" gives None: a plain grey button."""
    if style == DEFAULT:
        return None
    if style == DANGER:
        return DANGER
    if style in (PRIMARY, SUCCESS):
        return PRIMARY

    word = _first_word(callback_data)
    if word in _RED_CALLBACKS:
        return DANGER

    words = set(re.findall(r"[a-z]+", _plain(text)))
    if words & _RED_WORDS:
        return DANGER
    return PRIMARY
