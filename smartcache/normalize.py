"""Track identity: stable keys, normalised names and duplicate matching."""

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Optional, Tuple

# Words that make a recording a *different* recording.  Two tracks with the
# same title but different version tags are never treated as duplicates.
_VERSION_TERMS = (
    "remix", "live", "acoustic", "cover", "instrumental", "karaoke",
    "sped up", "speed up", "slowed", "reverb", "nightcore", "8d",
    "bass boosted", "extended", "radio edit", "remaster", "remastered",
    "unplugged", "demo", "mashup", "lofi", "lo-fi", "reprise", "version",
)
_VERSION_RE = re.compile(
    r"(?<![^\W_])(" + "|".join(re.escape(t) for t in _VERSION_TERMS) + r")(?![^\W_])",
    re.IGNORECASE,
)
# Packaging noise that does not change the recording.
_NOISE_TERMS = (
    "official music video", "official video", "official audio",
    "official lyric video", "lyric video", "lyrics", "lyrical", "audio",
    "video", "hd", "hq", "4k", "full song", "full video", "visualizer",
    "music video", "mv",
)
_BRACKETS_RE = re.compile(r"[\(\[\{]([^\)\]\}]*)[\)\]\}]")
_SEP_RE = re.compile(r"\s+[-\u2013\u2014|:]\s+")
_FEAT_RE = re.compile(r"\b(feat|ft|featuring)\.?\b.*$", re.IGNORECASE)


def normalize_text(value) -> str:
    """Case-fold, NFKC-normalise and keep only letters/digits (any script)."""
    if not value:
        return ""
    value = unicodedata.normalize("NFKC", str(value)).casefold()
    value = "".join(ch if ch.isalnum() else " " for ch in value)
    return " ".join(value.split())


def extract_version_tags(*texts) -> Tuple[str, ...]:
    tags = set()
    for text in texts:
        for m in _VERSION_RE.finditer(str(text or "")):
            tag = m.group(1).lower().replace("-", "")
            tag = {"speed up": "sped up", "remastered": "remaster"}.get(tag, tag)
            tags.add(tag)
    return tuple(sorted(tags))


_NOISE_WORDS = {w for t in _NOISE_TERMS for w in t.split()} | {"official"}


def _strip_noise(title: str) -> str:
    def repl(m):
        words = normalize_text(m.group(1)).split()
        if words and all(w in _NOISE_WORDS for w in words):
            return " "
        return m.group(0)

    title = _BRACKETS_RE.sub(repl, title or "")
    return _FEAT_RE.sub("", title).strip()


def split_artist_title(raw_title: str, artist: str = "") -> Tuple[str, str]:
    """``"Artist - Song (Official Video)"`` -> ``("Artist", "Song")``."""
    title = _strip_noise(raw_title or "")
    if artist:
        return artist, title
    parts = _SEP_RE.split(title, maxsplit=1)
    if len(parts) == 2 and parts[0].strip() and parts[1].strip():
        return parts[0].strip(), parts[1].strip()
    return "", title


@dataclass(frozen=True)
class TrackMeta:
    """What the player knows about a track when it asks the cache."""

    source: str                       # "youtube", "soundcloud", ...
    source_id: Optional[str] = None   # stable id on that source
    title: str = ""
    artist: str = ""
    duration: Optional[int] = None    # seconds
    is_live: bool = False
    cacheable: Optional[bool] = None  # False = source says "do not store"
    extra: dict = field(default_factory=dict, compare=False)


@dataclass(frozen=True)
class Identity:
    track_key: str
    source: str
    source_id: Optional[str]
    norm_title: str
    norm_artist: str
    tags: Tuple[str, ...]
    duration: Optional[int]


def build_identity(meta: TrackMeta) -> Identity:
    artist, title = split_artist_title(meta.title, meta.artist)
    tags = extract_version_tags(meta.title, meta.artist)
    n_title, n_artist = normalize_text(title), normalize_text(artist)
    dur = int(meta.duration) if meta.duration else None
    source = normalize_text(meta.source).replace(" ", "") or "unknown"
    if meta.source_id:
        key = f"{source}:{meta.source_id}"
    else:  # no stable id: key on everything that distinguishes recordings
        raw = "|".join([n_artist, n_title, ",".join(tags), str(dur or "?")])
        key = "meta:" + hashlib.sha1(raw.encode("utf8")).hexdigest()[:24]
    return Identity(key, source, meta.source_id, n_title, n_artist, tags, dur)


def same_recording(doc: dict, ident: Identity, tolerance: int = 3) -> bool:
    """Conservative tier-2/3 duplicate test.  Any doubt means *not* equal.

    Needs identical normalised title AND artist (both non-empty), identical
    version tags, and durations known on both sides within ``tolerance`` s.
    """
    if not ident.norm_title or not ident.norm_artist:
        return False
    if doc.get("norm_title") != ident.norm_title:
        return False
    if doc.get("norm_artist") != ident.norm_artist:
        return False
    if tuple(doc.get("tags") or ()) != tuple(ident.tags):
        return False
    d1, d2 = doc.get("duration"), ident.duration
    if not d1 or not d2:
        return False
    return abs(int(d1) - int(d2)) <= tolerance


def message_tag(track_key: str) -> str:
    """Marker put in every managed Telegram caption (ownership proof)."""
    return "#astraeacache " + hashlib.sha1(track_key.encode("utf8")).hexdigest()[:16]
