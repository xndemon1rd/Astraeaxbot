# Smart Music Cache

Astraea can keep a copy of every track it plays in private Telegram channels,
indexed in MongoDB, and reuse that copy instead of downloading from the
original source again. It is **off by default** and changes nothing until you
configure it.

## How a request flows

1. `YouTube.download()` first checks `downloads/` (unchanged behaviour), then
   asks the cache (`smartcache.hooks.lookup`). A hit downloads the audio file
   from the storage channel into `downloads/<id>.<ext>`; the original source
   is not contacted. Any miss, error or timeout (`CACHE_FETCH_TIMEOUT`, 25 s)
   falls straight through to the existing yt-dlp / fallback-API path.
2. Playback starts through the existing py-tgcalls pipeline (`join_call`,
   `skip_stream`, `change_stream`). The cache never touches the player.
3. **Only after playback has started** (`cachehooks.started*`) a background
   task records the play and, for an uncached allowed track, uploads the file.
   The audio comes from `YouTube.ensure_file()`, which reuses the finished
   download or the in-flight prefetch, so no second download happens.
4. The entry (channel id, message id, file id, size, stats) is committed to
   MongoDB. Failures are logged and playback is unaffected.

Started playback is not proof the whole song played; the cache only records a
"successful playback start", and never caches a track whose playback failed.

## Setup

1. Create one or more **private channels**; make the bot an **admin** with
   *Post messages* and *Delete messages*.
2. Set `CACHE_CHANNELS=-100...,-100...` (see `sample.env`) and restart.
3. Tell the bot which sources you may store: `/cache allow youtube`
   (or `CACHE_ALLOWED_SOURCES=youtube`). **Nothing is stored until you do
   this.** Whether you may keep copies is your decision under the source's
   terms; the cache does not bypass any access control.
4. Optional: `/cache backup <channel id>` for a separate backup channel.

## Owner commands (`/cache`, owner only)

| Command | Effect |
|---|---|
| `/cache status` | usage, limits, states, per-channel usage and health |
| `/cache on` / `off` | enable or disable caching and lookups |
| `/cache limit tracks <n>` | max cached tracks (n ≥ 1) |
| `/cache limit size <size>` | max estimated size, e.g. `500MB`, `20GB`; `0` = no size limit |
| `/cache addchannel <id>` | verify and add a storage channel |
| `/cache delchannel <id>` | stop new uploads there (existing tracks stay readable) |
| `/cache backup <id>` / `off` | set or remove the backup channel |
| `/cache allow <source>` / `deny <source>` | sources that may be stored persistently |
| `/cache cleanup` | run eviction now (protection rules still apply) |

Defaults: 2000 tracks, 10 GB, 100 MB per file, tracks up to 1 h, cleanup frees
down to 90 % of a limit. Owner changes are stored in MongoDB and win over env.

## Duplicate detection

1. Stable source id (`youtube:<id>`) is the primary key (unique index).
2. Otherwise the same normalised **artist and title** (noise like "Official
   Video" removed), **identical version tags** (remix, live, acoustic,
   sped up, ...) and **duration within 3 s**. A match adds an alias instead of
   uploading again.
3. Anything uncertain (missing artist or duration, different version) is kept
   as a distinct track.

Concurrent requests share one in-process task per track, and a MongoDB lease
lock (`cache_locks`) covers multiple bot processes. The database is re-checked
before committing and duplicate-key errors are treated as "someone else won".

## Cleanup priority (age + popularity)

`score = (days since last played + 0.25 × days since cached) / (1 + plays)`.
Highest score is evicted first; ties go to the older copy, then the key, so the
order is deterministic. Never evicted: entries leased by a running operation,
played or cached in the last 24 h, popular ones (10+ plays in 30 days), or ones
whose message could not be deleted (blocked for 6 h).

Eviction is a state machine (`ready → evicting → evicted`). Only messages that
carry Astraea's `#astraeacache` marker are ever deleted. If Telegram deletion
fails the entry becomes `evict_failed` and is retried by the maintenance
worker; after repeated failures it is restored to `ready` rather than being
reported as removed.

## Recovery and backup

A missing or deleted message marks the entry `invalid` (never reused again);
the next play re-acquires the audio and rebuilds the entry in place, keeping
its play history. A backup is recorded only after the copy exists and its size
matches; if the primary vanishes, a verified backup is promoted.

## MongoDB collections

`cache_tracks`, `cache_channels`, `cache_settings`, `cache_locks` in Astraea's
existing database.

## Tests

```
python3 -m unittest discover -s tests -t .
```

Uses in-memory fakes for MongoDB and Telegram; no credentials needed.

## Limitations

* Only YouTube audio is wired in (the source id is the stable key).
* A cached copy is downloaded from Telegram to a local file before playing,
  because py-tgcalls plays files/URLs. It saves the source download, not the
  transfer; no speed-up is claimed.
* Verified with fakes only. Real Telegram/MongoDB behaviour (rights, flood
  waits, pyrogram 1.4.16 specifics) needs a live smoke test.

---

# Rich text look

Bot messages use the DM `/start` style: a `✦ ASTRAEA • SECTION ✦` header
(`⚠` for errors) and `◈` lines. It covers every message string that is sent
as plain text (`strings/rich_keys.py`, generated by
`python -m strings.rich_scan > strings/rich_keys.py`), the help pages, and
the hard-coded plain replies. Button labels, callback alerts and strings that
code builds on are never touched. Set `RICH_TEXT=False` to turn it all off.
Buttons: Close, Delete, Pause and Resume are red; everything else is blue.

---

# Instant play

Time from `/play` to sound is cut by doing the slow steps early and in
parallel (`FAST_PLAY=True`):

* **Warm start.** The moment a `/play` message arrives, `YouTube.warm` starts
  the search and the stream-URL lookup while the bot is still reading chat
  settings and sending its status message. A YouTube link skips the search
  and starts the lookup at once.
* **One search, one lookup.** Identical searches and lookups that are already
  running are shared, never repeated; resolved URLs are reused for 20 min.
* **No ffprobe on the play path.** An unreadable URL is still caught by
  `join_call` / `change_stream`, which fall back to the downloaded file.
  `PROBE_STREAM=True` brings the old check back.
* The command message is deleted in the background instead of being waited for.
* The stream-URL lookup runs next to the smart-cache lookup, not after it.

What cannot be removed: YouTube must still be contacted for a track that has
not been played or prefetched, and the assistant still has to join the voice
chat. A track already on disk, in the URL cache, or in the smart cache starts
without waiting for YouTube.
