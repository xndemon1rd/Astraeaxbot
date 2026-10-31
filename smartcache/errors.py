"""Exceptions used by the smart cache.  No third-party imports on purpose."""


class CacheError(Exception):
    """Base class for every smart-cache error."""


class StorageError(CacheError):
    """A Telegram storage operation failed (possibly transient)."""


class MessageMissing(StorageError):
    """The stored message no longer exists, or is not a managed cache message."""


class ChannelUnavailable(StorageError):
    """The storage channel cannot be used (not found, kicked, no rights)."""


class FloodWaitError(StorageError):
    """Telegram asked us to wait longer than we are willing to block."""

    def __init__(self, seconds):
        super().__init__(f"flood wait of {seconds}s")
        self.seconds = seconds


def is_dup_key(exc) -> bool:
    """True for a MongoDB duplicate-key error (pymongo not needed here)."""
    return (
        type(exc).__name__ == "DuplicateKeyError"
        or getattr(exc, "code", None) == 11000
    )
