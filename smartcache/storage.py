"""Telegram storage adapter (pyrogram).  The only module that talks to Telegram.

Every operation translates pyrogram errors into ``smartcache.errors`` types
(matched by class name, so this file imports nothing from pyrogram) and goes
through ``with_flood_retry``.  Messages are only ever deleted after their
caption has been checked for Astraea's managed-cache marker.
"""

import asyncio
import logging
import os
from dataclasses import dataclass
from typing import Optional

from .errors import (ChannelUnavailable, FloodWaitError, MessageMissing,
                     StorageError)
from .flood import with_flood_retry

log = logging.getLogger("smartcache")

_CHANNEL_ERRORS = {
    "ChannelInvalid", "ChannelPrivate", "ChatAdminRequired", "ChatWriteForbidden",
    "ChatForbidden", "PeerIdInvalid", "UserNotParticipant", "ChatIdInvalid",
    "ChannelBanned", "UserBannedInChannel", "ChatRestricted",
}
_MISSING_ERRORS = {"MessageIdInvalid", "MessageNotFound", "MessageEmpty"}


@dataclass
class StoredRef:
    channel_id: int
    message_id: int
    file_id: Optional[str] = None
    file_unique_id: Optional[str] = None
    size: Optional[int] = None


def translate(exc: Exception) -> Exception:
    """pyrogram exception -> smartcache error (unknown ones -> StorageError)."""
    if isinstance(exc, (StorageError, asyncio.CancelledError)):
        return exc
    name = type(exc).__name__
    if name in _CHANNEL_ERRORS:
        return ChannelUnavailable(f"{name}: {exc}")
    if name in _MISSING_ERRORS:
        return MessageMissing(f"{name}: {exc}")
    return StorageError(f"{name}: {exc}")


def _media(message):
    for attr in ("audio", "document", "voice"):
        m = getattr(message, attr, None)
        if m:
            return m
    return None


class TelegramStorage:
    def __init__(self, client, *, sleep=asyncio.sleep, max_flood_wait=120):
        self.client, self.sleep, self.max_flood_wait = client, sleep, max_flood_wait

    async def _call(self, fn):
        try:
            return await with_flood_retry(
                fn, max_wait=self.max_flood_wait, sleep=self.sleep
            )
        except FloodWaitError:
            raise
        except Exception as e:
            raise translate(e) from e

    # ---- helpers --------------------------------------------------------
    @staticmethod
    def _ref(channel_id, message) -> StoredRef:
        m = _media(message)
        return StoredRef(
            channel_id=channel_id, message_id=message.id,
            file_id=getattr(m, "file_id", None),
            file_unique_id=getattr(m, "file_unique_id", None),
            size=getattr(m, "file_size", None),
        )

    # ---- operations -----------------------------------------------------
    async def check_channel(self, channel_id):
        """Raise ChannelUnavailable unless the bot can use the channel."""
        async def go():
            await self.client.get_chat(channel_id)
            me = await self.client.get_me()
            member = await self.client.get_chat_member(channel_id, me.id)
            status = str(getattr(member, "status", "")).lower()
            if "administrator" not in status and "creator" not in status and "owner" not in status:
                raise ChannelUnavailable("bot is not an admin of the channel")
        await self._call(go)

    async def upload(self, channel_id, path, *, caption, title=None,
                     performer=None, duration=0) -> StoredRef:
        async def go():
            return await self.client.send_audio(
                channel_id, path, caption=caption, title=title,
                performer=performer, duration=int(duration or 0),
            )
        msg = await self._call(go)
        if not msg or not _media(msg):
            raise StorageError("upload returned no media message")
        return self._ref(channel_id, msg)

    async def get(self, channel_id, message_id, tag):
        """The managed message, or MessageMissing / ChannelUnavailable."""
        async def go():
            return await self.client.get_messages(channel_id, message_id)
        msg = await self._call(go)
        if msg is None or getattr(msg, "empty", False) or not _media(msg):
            raise MessageMissing(f"message {message_id} not found in {channel_id}")
        if tag not in (getattr(msg, "caption", None) or ""):
            raise MessageMissing(
                f"message {message_id} in {channel_id} is not a managed cache message"
            )
        return msg

    async def download(self, message, dest) -> str:
        os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
        part = dest + ".part"

        async def go():
            return await self.client.download_media(message, file_name=part)
        got = await self._call(go)
        if not got or not os.path.exists(got) or os.path.getsize(got) == 0:
            raise StorageError("download produced no data")
        os.replace(got, dest)        # never expose a half-written file
        return dest

    async def delete(self, channel_id, message_id, tag) -> bool:
        """Delete one managed message.  True if it is gone afterwards.

        A message that is already missing counts as gone.  A message that
        exists but does not carry our marker is left alone (raises
        MessageMissing so the caller treats it as "not ours").
        """
        try:
            await self.get(channel_id, message_id, tag)
        except MessageMissing as e:
            if "not a managed" in str(e):
                raise
            return True

        async def go():
            return await self.client.delete_messages(channel_id, message_id)
        await self._call(go)
        return True

    async def copy(self, src_channel, message_id, dst_channel, tag) -> StoredRef:
        """Copy a managed message to another channel and verify the copy."""
        src = await self.get(src_channel, message_id, tag)

        async def go():
            return await self.client.copy_message(dst_channel, src_channel, message_id)
        sent = await self._call(go)
        new_id = getattr(sent, "id", None) or getattr(sent, "message_id", None)
        if not new_id:
            raise StorageError("copy returned no message")
        try:
            copy = await self.get(dst_channel, new_id, tag)
        except MessageMissing as e:
            raise StorageError(f"backup copy could not be verified: {e}") from e
        a, b = _media(src), _media(copy)
        if getattr(a, "file_size", None) != getattr(b, "file_size", None):
            await self._quiet_delete(dst_channel, new_id)
            raise StorageError("backup copy size differs from the original")
        return self._ref(dst_channel, copy)

    async def _quiet_delete(self, channel_id, message_id):
        try:
            await self.client.delete_messages(channel_id, message_id)
        except Exception:
            log.warning("[cache:storage] could not remove bad copy %s/%s", channel_id, message_id)
