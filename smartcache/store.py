"""MongoDB access for the cache.  Every state change is one atomic update.

Collections (all in Astraea's existing database):
  cache_tracks    one document per recording (``_id`` == ``track_key``)
  cache_channels  storage-channel registry + health
  cache_settings  owner overrides (single document ``_id: "settings"``)
  cache_locks     lease locks (see ``locks.MongoLock``)

Track states::

    uploading --commit--> ready --begin_evict--> evicting --finish--> evicted
        |                   |                        |
        +--fail--> invalid <+--mark_invalid          +--fail--> evict_failed
                      |                                            |
                      +--- reserve() revives in place <------------+--revert--> ready

The catalogue document (title, stats, aliases) is never deleted by the cache
machinery, so repairing or evicting a copy keeps the play history.
"""

from .errors import is_dup_key

UPLOADING, READY, INVALID = "uploading", "ready", "invalid"
EVICTING, EVICT_FAILED, EVICTED = "evicting", "evict_failed", "evicted"
# states that occupy (or may occupy) a Telegram message
OCCUPIED = (UPLOADING, READY, EVICTING, EVICT_FAILED)
REVIVABLE = (INVALID, EVICTED)

try:  # pymongo's ReturnDocument.AFTER is simply True
    from pymongo import ReturnDocument as _RD
    AFTER = _RD.AFTER
except Exception:  # pragma: no cover - pymongo is a runtime dependency
    AFTER = True

_CLEAR_REF = {
    "message_id": "", "file_id": "", "file_unique_id": "", "backup": "",
    "lease_until": "", "upload_token": "",
}


class CacheStore:
    def __init__(self, db):
        self.tracks = db.cache_tracks
        self.channels = db.cache_channels
        self.settings = db.cache_settings

    async def ensure_indexes(self):
        t = self.tracks
        await t.create_index([("track_key", 1)], unique=True)
        await t.create_index([("aliases", 1)])
        await t.create_index([("norm_title", 1), ("norm_artist", 1)])
        await t.create_index([("status", 1), ("channel_id", 1)])
        await t.create_index([("status", 1), ("verified_at", 1)])
        await t.create_index([("status", 1), ("last_played_at", 1)])

    # ---- lookup ---------------------------------------------------------
    async def get(self, track_key):
        """The catalogue document for a key or one of its aliases."""
        doc = await self.tracks.find_one({"track_key": track_key})
        if doc is None:
            doc = await self.tracks.find_one({"aliases": track_key})
        return doc

    async def find_candidates(self, norm_title, norm_artist):
        """Occupied entries with the same normalised names (tier-2 duplicates)."""
        if not norm_title or not norm_artist:
            return []
        cur = self.tracks.find(
            {"norm_title": norm_title, "norm_artist": norm_artist,
             "status": {"$in": [READY, UPLOADING, EVICTING, EVICT_FAILED]}}
        )
        return await cur.to_list(length=20)

    async def add_alias(self, track_key, alias):
        await self.tracks.update_one(
            {"track_key": track_key}, {"$addToSet": {"aliases": alias}}
        )

    # ---- statistics -----------------------------------------------------
    async def record_play(self, track_key, now):
        await self.tracks.update_one(
            {"track_key": track_key},
            {"$inc": {"plays": 1}, "$set": {"last_played_at": now}},
        )

    async def lease(self, track_key, until):
        """Protect a ready entry from eviction until ``until``."""
        await self.tracks.update_one(
            {"track_key": track_key, "status": READY},
            {"$set": {"lease_until": until}},
        )

    # ---- upload workflow ------------------------------------------------
    async def reserve(self, ident, *, size, channel_id, token, now, plays=0, ext=""):
        """Claim the right to upload ``ident``.  False if one is already active.

        Revives an invalid/evicted entry in place (keeping its statistics),
        otherwise inserts; the unique ``track_key`` index decides races.
        """
        upload = {
            "status": UPLOADING, "upload_token": token, "upload_started_at": now,
            "size": int(size), "channel_id": channel_id, "last_error": None,
            "ext": ext,
        }
        res = await self.tracks.update_one(
            {"track_key": ident.track_key, "status": {"$in": list(REVIVABLE)}},
            {"$set": upload, "$unset": {"message_id": "", "file_id": "",
                                        "file_unique_id": "", "backup": ""}},
        )
        if res.matched_count == 1:
            return True
        doc = {
            "_id": ident.track_key, "track_key": ident.track_key,
            "source": ident.source, "source_id": ident.source_id,
            "norm_title": ident.norm_title, "norm_artist": ident.norm_artist,
            "tags": list(ident.tags), "duration": ident.duration,
            "aliases": [], "plays": int(plays),
            "last_played_at": now if plays else None,
            "first_cached_at": None, "cached_at": None, "verified_at": None,
            "created_at": now, **upload,
        }
        try:
            await self.tracks.insert_one(doc)
            return True
        except Exception as e:
            if is_dup_key(e):
                return False
            raise

    async def commit(self, track_key, token, ref, now):
        """uploading -> ready, only for the holder of ``token``."""
        res = await self.tracks.update_one(
            {"track_key": track_key, "status": UPLOADING, "upload_token": token},
            {"$set": {
                "status": READY, "channel_id": ref.channel_id,
                "message_id": ref.message_id, "file_id": ref.file_id,
                "file_unique_id": ref.file_unique_id,
                "size": ref.size or None, "cached_at": now, "verified_at": now,
                "last_error": None, "evict_failures": 0,
            }, "$unset": {"upload_token": ""}},
        )
        if res.matched_count != 1:
            return False
        await self.tracks.update_one(
            {"track_key": track_key, "first_cached_at": None},
            {"$set": {"first_cached_at": now}},
        )
        return True

    async def fail_upload(self, track_key, token, error):
        res = await self.tracks.update_one(
            {"track_key": track_key, "status": UPLOADING, "upload_token": token},
            {"$set": {"status": INVALID, "last_error": str(error)[:300]},
             "$unset": {"upload_token": ""}},
        )
        return res.matched_count == 1

    async def mark_invalid(self, track_key, message_id, reason, now):
        """ready -> invalid, only if it still points at ``message_id``."""
        res = await self.tracks.update_one(
            {"track_key": track_key, "status": READY, "message_id": message_id},
            {"$set": {"status": INVALID, "last_error": str(reason)[:300],
                      "invalidated_at": now},
             "$inc": {"invalid_count": 1},
             "$unset": {"backup": "", "lease_until": ""}},
        )
        return res.matched_count == 1

    async def touch_verified(self, track_key, now):
        await self.tracks.update_one(
            {"track_key": track_key, "status": READY},
            {"$set": {"verified_at": now}},
        )

    # ---- backup ---------------------------------------------------------
    async def set_backup(self, track_key, message_id, backup, now):
        """Record a backup only after it was copied *and verified*."""
        res = await self.tracks.update_one(
            {"track_key": track_key, "status": READY, "message_id": message_id},
            {"$set": {"backup": {
                "channel_id": backup.channel_id, "message_id": backup.message_id,
                "file_unique_id": backup.file_unique_id, "verified_at": now}}},
        )
        return res.matched_count == 1

    async def drop_backup(self, track_key):
        await self.tracks.update_one(
            {"track_key": track_key}, {"$unset": {"backup": ""}}
        )

    async def promote_backup(self, track_key, old_message_id, now):
        """Primary is gone but the verified backup works: make it the primary."""
        doc = await self.tracks.find_one(
            {"track_key": track_key, "status": READY, "message_id": old_message_id}
        )
        b = (doc or {}).get("backup")
        if not b:
            return False
        res = await self.tracks.update_one(
            {"track_key": track_key, "status": READY, "message_id": old_message_id},
            {"$set": {"channel_id": b["channel_id"], "message_id": b["message_id"],
                      "file_unique_id": b.get("file_unique_id"),
                      "file_id": None, "verified_at": now},
             "$unset": {"backup": ""}},
        )
        return res.matched_count == 1

    # ---- eviction -------------------------------------------------------
    async def begin_evict(self, track_key, now):
        """ready -> evicting, atomically.  None if leased/changed/blocked."""
        return await self.tracks.find_one_and_update(
            {"track_key": track_key, "status": READY,
             "$and": [
                 {"$or": [{"lease_until": None}, {"lease_until": {"$lte": now}}]},
                 {"$or": [{"evict_blocked_until": None},
                          {"evict_blocked_until": {"$lte": now}}]},
             ]},
            {"$set": {"status": EVICTING, "evict_started_at": now}},
            return_document=AFTER,
        )

    async def finish_evict(self, track_key, now):
        res = await self.tracks.update_one(
            {"track_key": track_key, "status": {"$in": [EVICTING, EVICT_FAILED]}},
            {"$set": {"status": EVICTED, "evicted_at": now, "size": 0,
                      "last_error": None},
             "$unset": _CLEAR_REF},
        )
        return res.matched_count == 1

    async def fail_evict(self, track_key, error):
        await self.tracks.update_one(
            {"track_key": track_key, "status": {"$in": [EVICTING, EVICT_FAILED]}},
            {"$set": {"status": EVICT_FAILED, "last_error": str(error)[:300]},
             "$inc": {"evict_failures": 1}},
        )

    async def revert_evict(self, track_key, blocked_until, error):
        """The message still exists and cannot be deleted: say so (ready)."""
        await self.tracks.update_one(
            {"track_key": track_key, "status": {"$in": [EVICTING, EVICT_FAILED]}},
            {"$set": {"status": READY, "evict_blocked_until": blocked_until,
                      "evict_failures": 0, "last_error": str(error)[:300]}},
        )

    # ---- listing / usage ------------------------------------------------
    async def ready_entries(self):
        return await self.tracks.find({"status": READY}).to_list(length=None)

    async def with_status(self, status, field=None, before=None, limit=50):
        q = {"status": status}
        if field:
            q[field] = {"$lte": before}
        return await self.tracks.find(q).sort([("track_key", 1)]).to_list(length=limit)

    async def oldest_verified(self, limit):
        cur = self.tracks.find({"status": READY}).sort([("verified_at", 1)])
        return await cur.to_list(length=limit)

    async def missing_backup(self, limit):
        cur = self.tracks.find({"status": READY, "backup": None}).sort([("cached_at", 1)])
        return await cur.to_list(length=limit)

    async def usage(self, include_evicting=True):
        """(tracks, bytes) currently occupying storage.

        Limit decisions pass ``include_evicting=False``: an entry another
        worker has already claimed for eviction is as good as gone.
        """
        states = [x for x in OCCUPIED if include_evicting or x != EVICTING]
        rows = await self.tracks.aggregate([
            {"$match": {"status": {"$in": states}}},
            {"$group": {"_id": None, "n": {"$sum": 1}, "b": {"$sum": "$size"}}},
        ]).to_list(length=1)
        return (rows[0]["n"], rows[0]["b"] or 0) if rows else (0, 0)

    async def usage_by_channel(self):
        rows = await self.tracks.aggregate([
            {"$match": {"status": {"$in": list(OCCUPIED)}}},
            {"$group": {"_id": "$channel_id", "n": {"$sum": 1}, "b": {"$sum": "$size"}}},
        ]).to_list(length=None)
        return {r["_id"]: (r["n"], r["b"] or 0) for r in rows}

    async def counts_by_status(self):
        rows = await self.tracks.aggregate([
            {"$group": {"_id": "$status", "n": {"$sum": 1}}},
        ]).to_list(length=None)
        return {r["_id"]: r["n"] for r in rows}

    # ---- channels -------------------------------------------------------
    async def list_channels(self):
        return await self.channels.find({}).sort([("_id", 1)]).to_list(length=None)

    async def add_channel(self, channel_id, origin):
        """Register a channel; an existing record (and its owner choice) wins."""
        await self.channels.update_one(
            {"_id": channel_id},
            {"$setOnInsert": {"origin": origin, "enabled": True,
                              "status": "ok", "fail_count": 0}},
            upsert=True,
        )

    async def enable_channel(self, channel_id, enabled):
        res = await self.channels.update_one(
            {"_id": channel_id}, {"$set": {"enabled": bool(enabled)}}
        )
        return res.matched_count == 1

    async def set_channel_health(self, channel_id, **fields):
        await self.channels.update_one({"_id": channel_id}, {"$set": fields})

    # ---- settings -------------------------------------------------------
    async def get_settings(self):
        doc = await self.settings.find_one({"_id": "settings"})
        return {k: v for k, v in (doc or {}).items() if k != "_id"}

    async def set_setting(self, key, value):
        await self.settings.update_one(
            {"_id": "settings"}, {"$set": {key: value}}, upsert=True
        )
