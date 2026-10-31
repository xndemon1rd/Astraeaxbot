"""Cache settings: defaults < environment < owner overrides stored in MongoDB."""

import time

GIB = 1024 ** 3
MIB = 1024 ** 2

DEFAULTS = {
    "enabled": True,
    "max_tracks": 2000,            # cached tracks kept in total
    "max_bytes": 10 * GIB,         # estimated total size; 0 = no size limit
    "low_watermark": 0.9,          # cleanup frees down to this fraction
    "channel_max_tracks": 10000,   # per storage channel; 0 = no limit
    "channel_max_bytes": 0,        # per storage channel; 0 = no limit
    "max_file_bytes": 100 * MIB,   # never store a bigger single file
    "max_track_seconds": 3600,     # never store a longer track; 0 = no limit
    "allowed_sources": (),         # sources the owner may persist (opt-in)
    "backup_channel": None,
    "protect_recent_hours": 24,    # played/cached this recently = protected
    "protect_min_plays": 10,       # this many plays ...
    "protect_window_days": 30,     # ... within this window = protected
    "lease_seconds": 600,
    "stale_upload_seconds": 1800,
    "evict_retry_seconds": 300,
    "evict_max_failures": 5,
    "evict_block_seconds": 6 * 3600,
    "verify_batch": 5,
    "backup_batch": 5,
    "maintenance_interval": 900,
    "channel_retry_seconds": 600,
    "upload_attempts": 3,
}

# settings the owner may change at runtime, with their parsers
_INT = {
    "max_tracks", "max_bytes", "channel_max_tracks", "channel_max_bytes",
    "max_file_bytes", "max_track_seconds", "protect_recent_hours",
    "protect_min_plays", "protect_window_days",
}
OWNER_KEYS = _INT | {"enabled", "allowed_sources", "backup_channel", "low_watermark"}

_ENV_MAP = {
    "CACHE_ENABLED": "enabled",
    "CACHE_MAX_TRACKS": "max_tracks",
    "CACHE_MAX_BYTES": "max_bytes",
    "CACHE_CHANNEL_MAX_TRACKS": "channel_max_tracks",
    "CACHE_CHANNEL_MAX_BYTES": "channel_max_bytes",
    "CACHE_MAX_FILE_BYTES": "max_file_bytes",
    "CACHE_ALLOWED_SOURCES": "allowed_sources",
    "CACHE_BACKUP_CHANNEL": "backup_channel",
    "CACHE_MAINTENANCE_INTERVAL": "maintenance_interval",
    "CACHE_LOW_WATERMARK": "low_watermark",
}


def parse_bool(value) -> bool:
    return str(value).strip().lower() not in ("0", "false", "no", "off", "")


def parse_ids(value):
    """``"-100123, -100456"`` -> ``[-100123, -100456]`` (bad items ignored)."""
    out = []
    for part in str(value or "").replace(";", ",").replace(" ", ",").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            n = int(part)
        except ValueError:
            continue
        if n not in out:
            out.append(n)
    return out


_LINK = __import__("re").compile(r"^(?:https?://)?(?:t\.me|telegram\.me)/", __import__("re").I)


def parse_channel_ref(part):
    """``-100123`` / ``https://t.me/name`` / ``@name`` / ``name`` -> int | str | None.

    Usernames come back as ``"@name"`` and are resolved to numeric ids when
    the cache starts.  Invite links (``t.me/+...``) cannot be resolved without
    joining, so they are ignored.
    """
    part = str(part or "").strip()
    if not part:
        return None
    try:
        return int(part)
    except ValueError:
        pass
    if _LINK.match(part):
        part = _LINK.sub("", part).split("?")[0].strip("/")
        if part.startswith("c/"):                      # t.me/c/123456/7
            digits = part.split("/")[1]
            return int("-100" + digits) if digits.isdigit() else None
    elif not part.startswith("@"):
        return None                                    # bare words are ambiguous
    part = part.lstrip("@").split("/")[0]
    if not part or part.startswith("+") or not part.replace("_", "").isalnum():
        return None
    return "@" + part


def parse_channel_refs(value):
    out = []
    for part in str(value or "").replace(";", ",").replace(" ", ",").split(","):
        ref = parse_channel_ref(part)
        if ref is not None and ref not in out:
            out.append(ref)
    return out


def parse_sources(value):
    return tuple(sorted({s.strip().lower() for s in str(value or "").replace(";", ",").replace(" ", ",").split(",") if s.strip()}))


def parse_size(text) -> int:
    """``"500MB"``, ``"2gb"``, ``"1048576"`` -> bytes.  Raises ValueError."""
    t = str(text).strip().lower().replace(" ", "")
    for suffix, mult in (("gib", GIB), ("gb", GIB), ("g", GIB), ("mib", MIB), ("mb", MIB), ("m", MIB), ("kb", 1024), ("k", 1024), ("b", 1)):
        if t.endswith(suffix):
            return int(float(t[: -len(suffix)]) * mult)
    return int(t)


def format_size(n) -> str:
    n = int(n or 0)
    for unit, mult in (("GB", GIB), ("MB", MIB), ("KB", 1024)):
        if n >= mult:
            return f"{n / mult:.2f} {unit}"
    return f"{n} B"


def from_env(environ) -> dict:
    """Environment -> overrides on top of DEFAULTS, plus the channel list.

    Invalid numbers are ignored (the default stays) rather than crashing boot.
    """
    out = {}
    for var, key in _ENV_MAP.items():
        raw = environ.get(var)
        if raw is None or str(raw).strip() == "":
            continue
        try:
            if key == "enabled":
                out[key] = parse_bool(raw)
            elif key == "allowed_sources":
                out[key] = parse_sources(raw)
            elif key == "backup_channel":
                ids = parse_channel_refs(raw)
                out[key] = ids[0] if ids else None
            elif key == "low_watermark":
                out[key] = min(1.0, max(0.1, float(raw)))
            elif key == "max_bytes" or key.endswith("_bytes"):
                out[key] = parse_size(raw)
            else:
                out[key] = int(raw)
        except ValueError:
            continue
    out["channels"] = parse_channel_refs(environ.get("CACHE_CHANNELS"))
    return out


class Settings:
    """Effective settings; owner overrides live in MongoDB (``cache_settings``)."""

    def __init__(self, store, env=None, ttl=20, clock=time.time):
        self.store, self.env, self.ttl, self.clock = store, dict(env or {}), ttl, clock
        self._cache, self._at = None, 0.0

    def invalidate(self):
        self._cache = None

    async def get(self) -> dict:
        now = self.clock()
        if self._cache is not None and now - self._at < self.ttl:
            return self._cache
        eff = dict(DEFAULTS)
        eff.update({k: v for k, v in self.env.items() if k in DEFAULTS})
        try:
            stored = await self.store.get_settings()
        except Exception:
            if self._cache is not None:   # database blip: keep the last good copy
                return self._cache
            stored = {}
        eff.update({k: v for k, v in stored.items() if k in OWNER_KEYS})
        eff["allowed_sources"] = tuple(eff.get("allowed_sources") or ())
        self._cache, self._at = eff, now
        return eff

    async def set(self, key, value):
        if key not in OWNER_KEYS:
            raise KeyError(key)
        await self.store.set_setting(key, value)
        self.invalidate()
