"""Send messages through the raw Telegram Bot API.

Pyrogram 1.4.16 predates coloured inline buttons (Bot API ``style`` field:
``primary`` = blue, ``danger`` = red) and Rich Messages (Bot API 10.1
``sendRichMessage``), so these messages are sent with a direct HTTPS call.

deliver() tries, in order:
    1. Rich Message  - image + text + coloured buttons in ONE message, no
                       1024-character caption limit (same idea as ShizuMusic's
                       rich_ui.py).  Turn off with RICH_MESSAGES=False.
    2. sendPhoto with caption + coloured buttons
    3. sendMessage + coloured buttons
    4. plain pyrogram message
"""

import html as _html
import logging
import os
import re

import aiohttp

import config
from Astraea.core.button_style import colors_enabled, resolve

log = logging.getLogger("Astraea.botapi")

BLUE = "primary"
RED = "danger"
GREEN = "primary"  # no green: kept only so old imports still work


def url_button(text, url, style=None):
    """style=None -> colour picked by core/button_style.py (Shizu rules)."""
    btn = {"text": text, "url": url}
    if colors_enabled():
        btn["style"] = resolve(text=text, url=url, style=style)
    return btn


def callback_button(text, data, style=None):
    """style=None -> colour picked by core/button_style.py (Shizu rules)."""
    btn = {"text": text, "callback_data": data}
    if colors_enabled():
        btn["style"] = resolve(text=text, callback_data=data, style=style)
    return btn


# ── Rich Message (Bot API 10.1+ sendRichMessage) ──────────────────────────────

_rich_disabled = False  # set when Telegram says the method does not exist


def rich_enabled() -> bool:
    if _rich_disabled:
        return False
    return os.getenv("RICH_MESSAGES", "True").strip().lower() not in (
        "0", "false", "no", "off",
    )


def rich_button(text, url=None, callback_data=None, style=None):
    """Inline ``<tg-button>`` pill for use *inside* a rich message's text."""
    st = ""
    if colors_enabled():
        st = f' style="{resolve(text=text, callback_data=callback_data, url=url, style=style)}"'
    if callback_data:
        return f'<tg-button callback_data="{_html.escape(str(callback_data))}"{st}>{text}</tg-button>'
    if url:
        return f'<tg-button url="{_html.escape(str(url))}"{st}>{text}</tg-button>'
    return f"<tg-button{st}>{text}</tg-button>"


def to_rich_html(text, photo=None):
    """Caption-style HTML (``<b>``, ``<a>``, ``\\n``) -> rich-message HTML.

    Line breaks must be ``<br/>`` in rich HTML, and the image is an inline
    ``<img>`` tag instead of a separate photo."""
    body = str(text or "").replace("\r\n", "\n").strip()
    body = re.sub(r"href='([^']*)'", r'href="\1"', body)
    body = body.replace("\n", "<br/>\n")
    out = ""
    if photo:
        out += f'<img src="{_html.escape(str(photo), quote=True)}" />'
    if body:
        out += f"<p>{body}</p>"
    return out


async def send_rich(
    chat_id,
    text,
    rows,
    photo=None,
    reply_to_message_id=None,
):
    """sendRichMessage with coloured inline buttons.  True on success.

    If Telegram cannot fetch the image the message is retried without it.
    If the method does not exist (old Bot API server) rich sending is switched
    off for the rest of the process so later messages skip the extra call."""
    global _rich_disabled
    if not rich_enabled():
        return False
    url = f"https://api.telegram.org/bot{config.BOT_TOKEN}/sendRichMessage"
    for with_photo in (True, False) if photo else (False,):
        payload = {
            "chat_id": chat_id,
            "rich_message": {
                "html": to_rich_html(text, photo if with_photo else None)
            },
            "reply_markup": {"inline_keyboard": rows},
        }
        if reply_to_message_id:
            payload["reply_parameters"] = {
                "message_id": reply_to_message_id,
                "allow_sending_without_reply": True,
            }
        try:
            timeout = aiohttp.ClientTimeout(total=15)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(url, json=payload) as resp:
                    data = await resp.json()
        except Exception:
            log.exception("Bot API sendRichMessage request crashed")
            return False
        if data.get("ok"):
            return True
        desc = str(data.get("description") or "")
        log.warning("Bot API sendRichMessage failed: %s", desc)
        if data.get("error_code") == 404 or "method not found" in desc.lower():
            _rich_disabled = True
            return False
        if data.get("error_code") == 429:
            return False
    return False


async def send_styled(
    chat_id,
    text,
    rows,
    photo=None,
    reply_to_message_id=None,
):
    """Send ``text`` (HTML) with coloured inline buttons.

    Returns True on success, False on any failure so callers can fall back to
    a normal pyrogram message.
    """
    method = "sendPhoto" if photo else "sendMessage"
    payload = {
        "chat_id": chat_id,
        "parse_mode": "HTML",
        "reply_markup": {"inline_keyboard": rows},
    }
    if photo:
        payload["photo"] = photo
        payload["caption"] = text
    else:
        payload["text"] = text
        payload["disable_web_page_preview"] = True
    if reply_to_message_id:
        payload["reply_parameters"] = {
            "message_id": reply_to_message_id,
            "allow_sending_without_reply": True,
        }
    url = f"https://api.telegram.org/bot{config.BOT_TOKEN}/{method}"
    try:
        timeout = aiohttp.ClientTimeout(total=15)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(url, json=payload) as resp:
                data = await resp.json()
        if data.get("ok"):
            return True
        log.warning("Bot API %s failed: %s", method, data.get("description"))
    except Exception:
        log.exception("Bot API %s request crashed", method)
    return False


def to_pyrogram(rows):
    """Convert Bot API button rows to a pyrogram markup (keeps the colours)."""
    from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

    out = []
    for row in rows:
        line = []
        for b in row:
            if "url" in b:
                line.append(
                    InlineKeyboardButton(
                        b["text"], url=b["url"], style=b.get("style")
                    )
                )
            else:
                line.append(
                    InlineKeyboardButton(
                        b["text"],
                        callback_data=b["callback_data"],
                        style=b.get("style"),
                    )
                )
        out.append(line)
    return InlineKeyboardMarkup(out)


async def deliver(chat_id, text, rows, photo=None, reply_to=None):
    """Send a coloured-button message; degrade gracefully if it fails.

    Order: rich message -> photo+caption (Bot API) -> text (Bot API) ->
    pyrogram plain.
    """
    if await send_rich(
        chat_id, text, rows, photo=photo, reply_to_message_id=reply_to
    ):
        return True
    if photo and await send_styled(
        chat_id, text, rows, photo=photo, reply_to_message_id=reply_to
    ):
        return True
    if await send_styled(chat_id, text, rows, reply_to_message_id=reply_to):
        return True

    from Astraea import app

    markup = to_pyrogram(rows)
    if photo:
        try:
            await app.send_photo(
                chat_id,
                photo,
                caption=text,
                parse_mode="html",
                reply_markup=markup,
                reply_to_message_id=reply_to,
            )
            return True
        except Exception:
            log.exception("pyrogram photo fallback failed")
    try:
        await app.send_message(
            chat_id,
            text,
            parse_mode="html",
            disable_web_page_preview=True,
            reply_markup=markup,
            reply_to_message_id=reply_to,
        )
        return True
    except Exception:
        log.exception("pyrogram text fallback failed")
    return False
