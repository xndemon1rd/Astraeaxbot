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
from Astraea.core.button_style import DEFAULT, colors_enabled, resolve

log = logging.getLogger("Astraea.botapi")

BLUE = "primary"
RED = "danger"
GRAY = DEFAULT  # plain grey button (e.g. the help categories)
GREEN = "primary"  # no green: kept only so old imports still work


def url_button(text, url, style=None):
    """style=None -> colour picked by core/button_style.py (Shizu rules)."""
    btn = {"text": text, "url": url}
    if colors_enabled():
        btn["style"] = resolve(text=text, url=url, style=style) or DEFAULT
    return btn


def callback_button(text, data, style=None):
    """style=None -> colour picked by core/button_style.py (Shizu rules)."""
    btn = {"text": text, "callback_data": data}
    if colors_enabled():
        btn["style"] = (
            resolve(text=text, callback_data=data, style=style) or DEFAULT
        )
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
    """``<tg-button>`` for use inside a ``<tg-button-row>`` of a rich message.

    URL button: ``type="url" url=...``; callback button:
    ``type="callback_data" data=...`` (Bot API 10.3 rich HTML)."""
    st = ""
    if colors_enabled():
        colour = resolve(text=text, callback_data=callback_data, url=url, style=style)
        if colour:  # None = plain grey button
            st = f' style="{colour}"'
    label = _html.escape(str(text), quote=False)
    if callback_data:
        data = _html.escape(str(callback_data), quote=True)
        return f'<tg-button type="callback_data" data="{data}"{st}>{label}</tg-button>'
    if url:
        link = _html.escape(str(url), quote=True)
        return f'<tg-button type="url" url="{link}"{st}>{label}</tg-button>'
    return ""


def rows_to_rich(rows):
    """Bot API button rows (url_button / callback_button dicts) -> one
    ``<tg-button-row>`` per row, placed inside the message bubble."""
    out = ""
    for row in rows:
        btns = "".join(
            rich_button(
                b["text"],
                url=b.get("url"),
                callback_data=b.get("callback_data"),
                style=b.get("style"),
            )
            for b in row
        )
        if btns:
            out += f"<tg-button-row>{btns}</tg-button-row>"
    return out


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
    """sendRichMessage with the coloured buttons inside the bubble.  True on success.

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
                + rows_to_rich(rows)
            },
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
    }
    if rows:
        payload["reply_markup"] = {
            # the grey marker is ours; Telegram has no such style value
            "inline_keyboard": [
                [
                    {k: v for k, v in b.items() if not (k == "style" and v == DEFAULT)}
                    for b in row
                ]
                for row in rows
            ]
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

    if not rows:
        return None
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


async def delete_message(chat_id, message_id):
    """Bot API deleteMessage.  True on success."""
    url = f"https://api.telegram.org/bot{config.BOT_TOKEN}/deleteMessage"
    try:
        timeout = aiohttp.ClientTimeout(total=15)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(
                url, json={"chat_id": chat_id, "message_id": message_id}
            ) as resp:
                data = await resp.json()
        return bool(data.get("ok"))
    except Exception:
        log.exception("Bot API deleteMessage request crashed")
        return False


async def delete_pressed(callback_query):
    """Delete the message a button was pressed on.

    Pyrogram 1.4.16 cannot parse rich messages (message.chat is missing and
    message.delete() raises), so fall back to the Bot API in that case.
    The user-id fallback for the chat is only right in private chats, which
    is where the menu callbacks live."""
    msg = getattr(callback_query, "message", None)
    if msg is None:
        return False
    try:
        await msg.delete()
        return True
    except Exception:
        pass
    message_id = getattr(msg, "message_id", None)
    if not message_id:
        return False
    chat_id = getattr(getattr(msg, "chat", None), "id", None)
    return await delete_message(
        chat_id or callback_query.from_user.id, message_id
    )


async def _post_json(url, payload, timeout):
    client_timeout = aiohttp.ClientTimeout(total=timeout)
    async with aiohttp.ClientSession(timeout=client_timeout) as session:
        async with session.post(url, json=payload) as resp:
            return await resp.json()


async def deliver(chat_id, text, rows, photo=None, reply_to=None, video=None):
    """Send a coloured-button message; degrade gracefully if it fails.

    Order: video+caption (when ``video`` is given) -> rich message ->
    photo+caption (Bot API) -> text (Bot API) -> pyrogram plain.
    """
    if video:
        from Astraea.utils.videocard import send_video_card

        if await send_video_card(
            _post_json, config.BOT_TOKEN, chat_id, text, rows, video, reply_to
        ):
            return True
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
