"""Deterministic eviction ranking (age + popularity).  Pure functions.

score = (idle_days + AGE_WEIGHT * age_days) / (1 + plays)

* idle_days  days since the track was last played (or cached, if never)
* age_days   days since this copy was cached
* plays      successful playback starts

Higher score = better eviction candidate.  Old and rarely played tracks
score high; every play divides the score, so popular tracks sink to the
bottom even when old.  Ties break on older ``cached_at`` and then on
``track_key``, so the same data always produces the same order.

Protected (never ranked): leased by a running operation, blocked after
repeated failed deletions, played or cached within ``protect_recent_hours``,
or popular (``protect_min_plays`` plays within ``protect_window_days``).
"""

DAY = 86400.0
AGE_WEIGHT = 0.25


def _cached_at(doc, now):
    return doc.get("cached_at") or doc.get("first_cached_at") or now


def last_used(doc, now):
    return max(doc.get("last_played_at") or 0, _cached_at(doc, now))


def eviction_score(doc, now) -> float:
    idle = max(0.0, (now - last_used(doc, now)) / DAY)
    age = max(0.0, (now - _cached_at(doc, now)) / DAY)
    return (idle + AGE_WEIGHT * age) / (1 + int(doc.get("plays") or 0))


def is_protected(doc, now, cfg) -> bool:
    if (doc.get("lease_until") or 0) > now:
        return True
    if (doc.get("evict_blocked_until") or 0) > now:
        return True
    recent = cfg["protect_recent_hours"] * 3600
    if recent and now - last_used(doc, now) < recent:
        return True
    min_plays, window = cfg["protect_min_plays"], cfg["protect_window_days"] * DAY
    if (min_plays and int(doc.get("plays") or 0) >= min_plays
            and window and now - (doc.get("last_played_at") or 0) <= window):
        return True
    return False


def rank_for_eviction(docs, now, cfg, protect_keys=()):
    """Eviction candidates, best first."""
    skip = set(protect_keys)
    cands = [
        d for d in docs
        if d.get("track_key") not in skip and not is_protected(d, now, cfg)
    ]
    cands.sort(key=lambda d: (
        -eviction_score(d, now), _cached_at(d, now), d.get("track_key", "")
    ))
    return cands
