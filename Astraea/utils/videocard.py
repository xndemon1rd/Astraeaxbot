#
# Copyright (c) 2026 Team Aqua. All rights reserved.
#
# This file is proprietary. See the LICENSE file in the project root.

"""Send a video with a caption and (coloured) inline buttons via the Bot API.

Used for the DM /start card.  The HTTP call is injected (``post``) so the
logic has no dependency on aiohttp / the rest of the bot and can be tested.

Telegram fetches the video from its URL itself (limit 20 MB).  After the first
successful send the video's ``file_id`` is remembered, so later sends are
instant and never fetch the URL again.  If Telegram cannot fetch it, or the
send fails for any reason, ``False`` is returned and the caller falls back to
the old image card - the user always gets a start message.
"""

import logging

log = logging.getLogger("Astraea.videocard")

_file_ids = {}   # video url -> Bot API file_id


def _payload(chat_id, text, rows, video, reply_to):
    payload = {
        "chat_id": chat_id,
        "video": video,
        "caption": text,
        "parse_mode": "HTML",
        "supports_streaming": True,
    }
    if rows:
        payload["reply_markup"] = {"inline_keyboard": rows}
    if reply_to:
        payload["reply_parameters"] = {
            "message_id": reply_to,
            "allow_sending_without_reply": True,
        }
    return payload


def _file_id(result):
    for kind in ("video", "animation", "document"):
        media = (result or {}).get(kind)
        if isinstance(media, dict) and media.get("file_id"):
            return media["file_id"]
    return None


async def send_video_card(post, token, chat_id, text, rows, video_url,
                          reply_to=None, timeout=60):
    """True if the video message was sent.  ``post(url, payload, timeout)``
    must return the decoded JSON reply of the Bot API."""
    api = f"https://api.telegram.org/bot{token}/sendVideo"
    sources = []
    if video_url in _file_ids:
        sources.append(_file_ids[video_url])
    sources.append(video_url)
    for source in sources:
        try:
            data = await post(
                api, _payload(chat_id, text, rows, source, reply_to), timeout
            )
        except Exception:
            log.exception("sendVideo request crashed")
            return False
        if data.get("ok"):
            fid = _file_id(data.get("result"))
            if fid:
                _file_ids[video_url] = fid
            return True
        log.warning("sendVideo failed: %s", data.get("description"))
        if source != video_url:        # remembered file_id went stale
            _file_ids.pop(video_url, None)
    return False
