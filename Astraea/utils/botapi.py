"""Send messages through the raw Telegram Bot API.

Pyrogram 1.4.16 predates coloured inline buttons (Bot API ``style`` field:
``primary`` = blue, ``danger`` = red, ``success`` = green), so messages that
need coloured buttons are sent with a direct HTTPS call instead.
"""

import logging

import aiohttp

import config

log = logging.getLogger("Astraea.botapi")

BLUE = "primary"
RED = "danger"
GREEN = "success"


def url_button(text, url, style=None):
    btn = {"text": text, "url": url}
    if style:
        btn["style"] = style
    return btn


def callback_button(text, data, style=None):
    btn = {"text": text, "callback_data": data}
    if style:
        btn["style"] = style
    return btn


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
    """Convert Bot API button rows to a plain (uncoloured) pyrogram markup."""
    from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

    out = []
    for row in rows:
        line = []
        for b in row:
            if "url" in b:
                line.append(InlineKeyboardButton(b["text"], url=b["url"]))
            else:
                line.append(
                    InlineKeyboardButton(
                        b["text"], callback_data=b["callback_data"]
                    )
                )
        out.append(line)
    return InlineKeyboardMarkup(out)


async def deliver(chat_id, text, rows, photo=None, reply_to=None):
    """Send a coloured-button message; degrade gracefully if it fails.

    Order: photo+caption (Bot API) -> text (Bot API) -> pyrogram plain.
    """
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
