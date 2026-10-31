"""Permission-aware storage: decide whether a track may be persisted."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str = ""


def check_policy(meta, settings: dict) -> Decision:
    """May ``meta`` be stored persistently?

    Persistent storage is opt-in per source: the owner lists the sources they
    have the right to store in ``allowed_sources``.  Nothing is allowed by
    default, and a track the source marks as non-storable is never allowed.
    """
    source = (meta.source or "").strip().lower()
    allowed = {str(s).strip().lower() for s in settings.get("allowed_sources", ())}
    if source not in allowed:
        return Decision(False, f"source '{source}' is not authorised for persistent caching")
    if meta.cacheable is False:
        return Decision(False, "source marks this track as not storable")
    if meta.is_live:
        return Decision(False, "live streams are never cached")
    max_dur = settings.get("max_track_seconds") or 0
    if max_dur and meta.duration and meta.duration > max_dur:
        return Decision(False, f"longer than {max_dur}s")
    return Decision(True)
