"""Rich-text framing for bot messages, in the style of the DM ``/start`` card.

    ✦ **𝐀𝐒𝐓𝐑𝐀𝐄𝐀 • 𝐀𝐃𝐌𝐈𝐍** ✦
    ◈ Music is already paused.

Only keys listed in ``rich_keys.RICH_KEYS`` (strings that are only ever sent
as message text) are framed, so button labels, callback alerts and strings
that other code builds on keep their exact wording.  Placeholders (``{0}``),
markdown and command names are never touched.  ``RICH_TEXT=False`` in the
environment switches it off.
"""

import os
import re
import unicodedata

from .rich_keys import RICH_KEYS

BRAND = "ASTRAEA"
ERROR_GLYPH = "⚠"
HEAD_GLYPH = "✦"
LINE_GLYPH = "◈"

# the caption of a photo is limited to 1024 characters
MAX_FRAMED = 900

SECTIONS = {
    "admin": "ADMIN", "auth": "AUTH", "black": "BLACKLIST", "block": "BLOCK",
    "broad": "BROADCAST", "call": "STREAM", "cplay": "CHANNEL PLAY",
    "gban": "GBAN", "general": "SYSTEM", "gstats": "STATS", "heroku": "HEROKU",
    "help": "HELP", "log": "LOGGER", "lyrics": "LYRICS", "maint": "MAINTENANCE",
    "pbot": "PLAYER", "ping": "PING", "play": "PLAYER", "playcb": "PLAYER",
    "playlist": "PLAYLIST", "playmode": "PLAYER", "queue": "QUEUE",
    "set_cb": "SETTINGS", "setting": "SETTINGS", "song": "DOWNLOAD",
    "start": "START", "str": "STREAM", "stream": "STREAM", "sudo": "SUDO",
    "sug": "SUGGEST", "tg": "TELEGRAM", "tracks": "TRACKS", "ustats": "STATS",
    "vid": "VIDEO", "vidmode": "VIDEO",
}

_ERROR = re.compile(
    r"\b(fail\w*|error|unable|cannot|can't|couldn't|wrong|invalid|banned|"
    r"blacklisted|not (?:found|able|allowed|supported|available|enough|"
    r"playing|authori[sz]ed)|no (?:more|result|active|track)|only for|"
    r"you need to|requires?)\b"
)
_KEEP_PLAIN = (LINE_GLYPH, HEAD_GLYPH, ERROR_GLYPH, "┌", "└", "├", "┗", "┣", "│")


def enabled() -> bool:
    return os.getenv("RICH_TEXT", "True").strip().lower() not in (
        "0", "false", "no", "off",
    )


def bold(text: str) -> str:
    """ASTRAEA -> 𝐀𝐒𝐓𝐑𝐀𝐄𝐀 (the serif bold used by the DM start card)."""
    return "".join(
        chr(0x1D400 + ord(c) - 65) if "A" <= c <= "Z" else c for c in text.upper()
    )


def _is_error(text: str) -> bool:
    plain = unicodedata.normalize("NFKC", text).lower()
    return bool(_ERROR.search(plain))


def frame_text(text, section=None, error=None) -> str:
    """Frame one message.  Idempotent; leaves empty or very long text alone."""
    if not isinstance(text, str) or not text.strip():
        return text
    if text.lstrip().startswith(_KEEP_PLAIN) or len(text) > MAX_FRAMED:
        return text
    if error is None:
        error = _is_error(text)
    title = BRAND if not section else f"{BRAND} • {section}"
    glyph = ERROR_GLYPH if error else HEAD_GLYPH
    lines = []
    for line in text.split("\n"):
        if line.strip() and not line.lstrip().startswith(_KEEP_PLAIN):
            line = f"{LINE_GLYPH} {line}"
        lines.append(line)
    return f"{glyph} **{bold(title)}** {glyph}\n" + "\n".join(lines)


def frame(key: str, text):
    """Frame ``text`` if ``key`` is a message-only language string."""
    if key not in RICH_KEYS:
        return text
    section = SECTIONS.get(re.sub(r"_?\d+$", "", key))
    return frame_text(text, section)


def apply(strings: dict) -> dict:
    """Frame every eligible entry of one language dict (in place)."""
    for key, value in list(strings.items()):
        strings[key] = frame(key, value)
    return strings


def say(text, section=None):
    """Frame a hard-coded message (no-op when ``RICH_TEXT`` is off)."""
    return frame_text(text, section) if enabled() else text


def frame_help(text: str, section: str) -> str:
    """Help page: header, ``✦`` section titles and ``◈`` command lines."""
    if not enabled() or not isinstance(text, str) or text.lstrip().startswith(HEAD_GLYPH):
        return text
    lines = []
    for line in text.split("\n"):
        if line.startswith("\u2705"):                       # old check-mark title
            line = HEAD_GLYPH + " " + line[1:]
        elif line.startswith("/"):
            line = f"{LINE_GLYPH} {line}"
        lines.append(line)
    title = bold(f"{BRAND} \u2022 {section}")
    header = f"{HEAD_GLYPH} **{title}** {HEAD_GLYPH}"
    return header + "\n\n" + "\n".join(lines)
