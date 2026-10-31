"""End-to-end behaviour of the cache manager against in-memory MongoDB/Telegram."""

import asyncio
import os

from smartcache import store as S
from smartcache.errors import (ChannelUnavailable, FloodWaitError, StorageError)
from smartcache.normalize import message_tag
from tests.helpers import CacheTestCase, Env, meta

LOGGER = "smartcache"


class HitAndMiss(CacheTestCase):
    async def test_miss_then_background_cache_then_hit(self):
        e = await self.env()
        m = meta("vid1")
        dl = os.path.join(self.tmp, "dl")
        with self.assertLogs(LOGGER, "INFO") as logs:
            self.assertIsNone(await e.manager.fetch(m, dl))            # miss
            await e.play(m)                                            # playback started -> cache
            path = await e.manager.fetch(m, dl)                        # hit
        text = "\n".join(logs.output)
        self.assertIn("[cache:miss]", text)
        self.assertIn("[cache:upload]", text)
        self.assertIn("[cache:hit]", text)
        self.assertEqual(open(path, "rb").read(), b"audio:vid1" * 50)
        self.assertEqual(e.acquired, ["vid1"])                         # source touched once
        self.assertEqual(e.storage.calls["upload"], 1)
        d = await e.doc("youtube:vid1")
        self.assertEqual(d["status"], S.READY)
        self.assertIn(d["channel_id"], (-1001, -1002))
        self.assertTrue(d["message_id"] and d["file_id"] and d["file_unique_id"])
        self.assertEqual((d["plays"], d["size"] > 0), (1, True))
        self.assertTrue(d["first_cached_at"] and d["last_played_at"])

    async def test_hits_do_not_touch_the_source_again(self):
        e = await self.env()
        m = meta("vid1")
        await e.play(m)
        for _ in range(3):
            self.assertTrue(await e.manager.fetch(m, os.path.join(self.tmp, "dl")))
            await e.play(m)
        self.assertEqual(e.acquired, ["vid1"])
        self.assertEqual(e.storage.calls["upload"], 1)
        self.assertEqual((await e.doc("youtube:vid1"))["plays"], 4)    # every start counted

    async def test_caching_does_not_block_playback(self):
        e = await self.env()
        e.storage.upload_delay = 0.05
        task = e.manager.played(meta("slow"))          # returns at once
        self.assertIsNone(await e.doc("youtube:slow"))  # upload still running
        await e.manager.drain()
        self.assertEqual((await e.doc("youtube:slow"))["status"], S.READY)
        self.assertTrue(task.done())

    async def test_playback_failure_is_never_cached(self):
        # The player only calls played() after join_call/change_stream succeeded.
        # If playback fails it is never called; a lookup alone must not cache.
        e = await self.env()
        self.assertIsNone(await e.manager.fetch(meta("broken"), self.tmp))
        await e.manager.drain()
        self.assertEqual((e.acquired, e.storage.calls["upload"], e.db.cache_tracks.docs), ([], 0, []))

    async def test_disabled_cache_is_inert(self):
        e = await self.env(settings={"enabled": False})
        await e.play(meta("a"))
        self.assertIsNone(await e.manager.fetch(meta("a"), self.tmp))
        self.assertEqual((e.acquired, e.db.cache_tracks.docs), ([], []))

    async def test_database_outage_degrades_to_miss(self):
        e = await self.env()
        e.db.cache_tracks.fail_next = ConnectionError("mongo down")
        with self.assertLogs(LOGGER, "ERROR"):
            self.assertIsNone(await e.manager.fetch(meta("a"), self.tmp))
        e.db.cache_tracks.fail_next = ConnectionError("mongo down")
        with self.assertLogs(LOGGER, "ERROR"):
            await e.play(meta("a"))                      # must not raise


class Failures(CacheTestCase):
    async def test_upload_failure_keeps_playback_and_allows_retry(self):
        e = await self.env()
        e.storage.upload_error, e.storage.upload_errors_left = StorageError("boom"), 1
        with self.assertLogs(LOGGER, "WARNING") as logs:
            await e.play(meta("a"))                      # no exception escapes
        self.assertIn("[cache:fail]", "\n".join(logs.output))
        d = await e.doc("youtube:a")
        self.assertEqual(d["status"], S.INVALID)
        self.assertIn("boom", d["last_error"])
        self.assertIsNone(await e.manager.fetch(meta("a"), self.tmp))
        await e.play(meta("a"))                          # next play retries
        self.assertEqual((await e.doc("youtube:a"))["status"], S.READY)

    async def test_flood_wait_is_reported_not_fatal(self):
        e = await self.env()
        e.storage.upload_error, e.storage.upload_errors_left = FloodWaitError(900), 1
        with self.assertLogs(LOGGER, "WARNING"):
            await e.play(meta("a"))
        self.assertEqual((await e.doc("youtube:a"))["status"], S.INVALID)

    async def test_acquisition_failure_does_not_block_later_attempts(self):
        e = await self.env(acquire_error=RuntimeError("source down"))
        with self.assertLogs(LOGGER, "WARNING"):
            await e.play(meta("a"))
        self.assertEqual(e.db.cache_locks.docs, [])      # lock released
        e.acquire_error = None
        await e.play(meta("a"))
        self.assertEqual((await e.doc("youtube:a"))["status"], S.READY)

    async def test_shutdown_mid_upload_leaves_a_recoverable_state(self):
        e = await self.env()
        e.storage.upload_delay = 5
        e.manager.played(meta("a"))
        await asyncio.sleep(0.1)
        await asyncio.wait_for(e.manager.stop(), 2)
        self.assertEqual((await e.doc("youtube:a"))["status"], S.INVALID)
        self.assertEqual(e.db.cache_locks.docs, [])

    async def test_original_file_removed_during_upload_is_fine(self):
        e = await self.env()
        e.storage.upload_delay = 0.1
        e.manager.played(meta("a"))
        await asyncio.sleep(0.05)
        os.remove(os.path.join(self.tmp, "a.m4a"))       # e.g. AUTO_DOWNLOADS_CLEAR
        await e.manager.drain()
        self.assertEqual((await e.doc("youtube:a"))["status"], S.READY)
        self.assertEqual(os.listdir(os.path.join(self.tmp, "stage")), [])


class Duplicates(CacheTestCase):
    async def test_same_track_is_stored_once(self):
        e = await self.env()
        await e.play(meta("a"))
        await e.play(meta("a"))
        self.assertEqual(e.storage.calls["upload"], 1)
        self.assertEqual(len(e.db.cache_tracks.docs), 1)

    async def test_same_recording_under_another_id_is_aliased_not_uploaded(self):
        e = await self.env()
        await e.play(meta("a", "Artist - Song", 200))
        with self.assertLogs(LOGGER, "INFO") as logs:
            await e.play(meta("b", "Artist - Song (Official Video)", 201))
        self.assertIn("[cache:dedupe]", "\n".join(logs.output))
        self.assertEqual(e.storage.calls["upload"], 1)
        self.assertEqual(e.acquired, ["a"])              # not even downloaded again
        self.assertEqual((await e.doc("youtube:a"))["aliases"], ["youtube:b"])
        self.assertTrue(await e.manager.fetch(meta("b", "x"), os.path.join(self.tmp, "dl")))
        self.assertEqual((await e.doc("youtube:a"))["plays"], 2)

    async def test_versions_and_uncertain_matches_are_kept_apart(self):
        e = await self.env()
        await e.play(meta("a", "Artist - Song", 200))
        await e.play(meta("b", "Artist - Song (Remix)", 200))
        await e.play(meta("c", "Artist - Song (Live)", 200))
        await e.play(meta("d", "Artist - Song", 320))     # same title, different length
        await e.play(meta("e", "Song", 200))              # no artist: cannot be sure
        self.assertEqual(e.storage.calls["upload"], 5)

    async def test_unique_index_stops_a_racing_insert(self):
        e = await self.env()
        from smartcache.normalize import build_identity
        ident = build_identity(meta("a"))
        kw = dict(size=10, channel_id=-1001, now=1.0)
        self.assertTrue(await e.store.reserve(ident, token="t1", **kw))
        self.assertFalse(await e.store.reserve(ident, token="t2", **kw))   # duplicate key handled
        self.assertEqual(len(e.db.cache_tracks.docs), 1)


class Concurrency(CacheTestCase):
    async def test_simultaneous_requests_cause_one_acquisition_and_upload(self):
        e = await self.env()
        e.storage.upload_delay = 0.02
        for _ in range(6):
            e.manager.played(meta("hot"))
        await e.manager.drain()
        self.assertEqual((e.acquired, e.storage.calls["upload"]), (["hot"], 1))
        self.assertEqual((await e.doc("youtube:hot"))["plays"], 6)

    async def test_two_bot_processes_do_not_duplicate_work(self):
        a = await self.env()
        b = a.another_process()
        a.storage.upload_delay = 0.02
        with self.assertLogs(LOGGER, "INFO") as logs:
            a.manager.played(meta("hot"))
            b.manager.played(meta("hot"))
            await asyncio.gather(a.manager.drain(), b.manager.drain())
        self.assertEqual((a.acquired, a.storage.calls["upload"]), (["hot"], 1))
        self.assertIn("[cache:dedupe]", "\n".join(logs.output))
        self.assertEqual(len(a.db.cache_tracks.docs), 1)

    async def test_two_ids_of_one_recording_racing_store_one_copy(self):
        a = await self.env()
        b = a.another_process()
        a.manager.played(meta("a", "Artist - Song", 200))
        b.manager.played(meta("b", "Artist - Song (Official Audio)", 200))
        await asyncio.gather(a.manager.drain(), b.manager.drain())
        self.assertEqual(a.storage.calls["upload"], 1)

    async def test_different_tracks_do_not_wait_for_each_other(self):
        e = await self.env()
        e.storage.upload_delay = 0.05
        for i in range(4):
            e.manager.played(meta(f"t{i}", f"Artist{i} - Song{i}"))
        await e.manager.drain()
        self.assertEqual(e.storage.calls["upload"], 4)

    async def test_failed_shared_attempt_does_not_poison_the_key(self):
        e = await self.env(acquire_error=RuntimeError("down"))
        with self.assertLogs(LOGGER, "WARNING"):
            for _ in range(3):
                e.manager.played(meta("a"))
            await e.manager.drain()
        e.acquire_error = None
        await e.play(meta("a"))
        self.assertEqual((await e.doc("youtube:a"))["status"], S.READY)


class Limits(CacheTestCase):
    async def fill(self, e, n, start=0):
        for i in range(start, start + n):
            e.clock.advance(3600)
            await e.play(meta(f"t{i}", f"Artist{i} - Song{i}"))

    async def test_track_limit_is_enforced_and_oldest_unplayed_leave_first(self):
        e = await self.env(settings={"max_tracks": 3, "low_watermark": 1.0})
        with self.assertLogs(LOGGER, "INFO") as logs:
            await self.fill(e, 6)
        self.assertIn("[cache:cleanup]", "\n".join(logs.output))
        count, _ = await e.store.usage()
        self.assertEqual(count, 3)
        self.assertEqual(e.storage.count(), 3)            # evicted messages really deleted
        ready = {d["track_key"] for d in e.db.cache_tracks.docs if d["status"] == S.READY}
        self.assertEqual(ready, {"youtube:t3", "youtube:t4", "youtube:t5"})
        gone = await e.doc("youtube:t0")
        self.assertEqual(gone["status"], S.EVICTED)
        self.assertEqual(gone["plays"], 1)                # history survives eviction
        self.assertNotIn("message_id", gone)

    async def test_size_limit_is_independent(self):
        e = await self.env(settings={"max_tracks": 100, "max_bytes": 900, "low_watermark": 1.0})
        await self.fill(e, 4)                             # each file is ~400 bytes
        count, size = await e.store.usage()
        self.assertTrue(size <= 900 and count == 2, (count, size))

    async def test_concurrent_uploads_cannot_overshoot(self):
        e = await self.env(settings={"max_tracks": 3, "low_watermark": 1.0})
        e.storage.upload_delay = 0.01
        for i in range(10):
            e.manager.played(meta(f"t{i}", f"Artist{i} - Song{i}"))
        await e.manager.drain()
        count, _ = await e.store.usage()
        self.assertLessEqual(count, 3)
        self.assertEqual(e.storage.count(), count)        # no orphaned messages

    async def test_protected_entries_are_not_sacrificed(self):
        e = await self.env(settings={"max_tracks": 1, "protect_recent_hours": 24})
        await e.play(meta("a", "A - One"))
        with self.assertLogs(LOGGER, "WARNING") as logs:
            await e.play(meta("b", "B - Two"))
        self.assertIn("[cache:limit]", "\n".join(logs.output))
        self.assertEqual((await e.doc("youtube:a"))["status"], S.READY)
        self.assertEqual((await e.doc("youtube:b"))["status"], S.INVALID)
        self.assertEqual(e.storage.count(), 1)

    async def test_age_and_popularity_decide_the_victim(self):
        e = await self.env(settings={"max_tracks": 2, "low_watermark": 1.0})
        await e.play(meta("old", "A - Old"))              # cached, played once
        e.clock.advance(86400)
        await e.play(meta("loved", "B - Loved"))
        for _ in range(8):
            await e.store.record_play("youtube:loved", e.clock())
        e.clock.advance(20 * 86400)
        await e.play(meta("new", "C - New"))
        status = {d["track_key"]: d["status"] for d in e.db.cache_tracks.docs}
        self.assertEqual(status, {"youtube:old": S.EVICTED, "youtube:loved": S.READY, "youtube:new": S.READY})

    async def test_owner_changes_apply_at_once(self):
        e = await self.env()
        await e.settings.set("max_tracks", 1)
        self.assertEqual((await e.settings.get())["max_tracks"], 1)
        with self.assertRaises(KeyError):
            await e.settings.set("lease_seconds", 1)       # not owner-configurable


class Recovery(CacheTestCase):
    async def test_deleted_message_is_detected_and_rebuilt(self):
        e = await self.env()
        m = meta("a")
        dl = os.path.join(self.tmp, "dl")
        await e.play(m)
        first = await e.doc("youtube:a")
        e.storage.channels[first["channel_id"]].clear()    # someone deleted the message
        with self.assertLogs(LOGGER, "WARNING") as logs:
            self.assertIsNone(await e.manager.fetch(m, dl))
        self.assertIn("[cache:recover]", "\n".join(logs.output))
        self.assertEqual((await e.doc("youtube:a"))["status"], S.INVALID)
        gets = e.storage.calls["get"]
        self.assertIsNone(await e.manager.fetch(m, dl))     # invalid ref is not retried
        self.assertEqual(e.storage.calls["get"], gets)
        await e.play(m)                                     # playback from source, then rebuild
        again = await e.doc("youtube:a")
        self.assertEqual(again["status"], S.READY)
        self.assertNotEqual(again["message_id"], first["message_id"])
        self.assertEqual(e.acquired, ["a", "a"])
        self.assertEqual(open(await e.manager.fetch(m, dl), "rb").read(), b"audio:a" * 50)

    async def test_failed_reacquisition_can_be_retried_later(self):
        e = await self.env()
        await e.play(meta("a"))
        e.storage.channels[(await e.doc("youtube:a"))["channel_id"]].clear()
        await e.manager.fetch(meta("a"), self.tmp)
        e.acquire_error = RuntimeError("down")
        with self.assertLogs(LOGGER, "WARNING"):
            await e.play(meta("a"))
        self.assertEqual((await e.doc("youtube:a"))["status"], S.INVALID)
        e.acquire_error = None
        await e.play(meta("a"))
        self.assertEqual((await e.doc("youtube:a"))["status"], S.READY)

    async def test_transient_download_error_does_not_invalidate(self):
        e = await self.env()
        await e.play(meta("a"))
        original = e.storage.download

        async def flaky(msg, dest):
            raise StorageError("network")
        e.storage.download = flaky
        with self.assertLogs(LOGGER, "WARNING"):
            self.assertIsNone(await e.manager.fetch(meta("a"), self.tmp))
        e.storage.download = original
        self.assertEqual((await e.doc("youtube:a"))["status"], S.READY)

    async def test_maintenance_finds_deleted_messages(self):
        e = await self.env()
        await e.play(meta("a"))
        e.storage.channels[(await e.doc("youtube:a"))["channel_id"]].clear()
        await e.manager.maintain_once()
        self.assertEqual((await e.doc("youtube:a"))["status"], S.INVALID)

    async def test_stale_upload_reservation_is_reset(self):
        e = await self.env()
        from smartcache.normalize import build_identity
        await e.store.reserve(build_identity(meta("a")), size=1, channel_id=-1001, token="x", now=e.clock())
        await e.manager.maintain_once()
        self.assertEqual((await e.doc("youtube:a"))["status"], S.UPLOADING)   # still fresh
        e.clock.advance(3600)
        await e.manager.maintain_once()
        self.assertEqual((await e.doc("youtube:a"))["status"], S.INVALID)

    async def test_media_edit_by_someone_else_is_not_trusted(self):
        e = await self.env()
        await e.play(meta("a"))
        d = await e.doc("youtube:a")
        e.storage.channels[d["channel_id"]][d["message_id"]].caption = "edited"
        self.assertIsNone(await e.manager.fetch(meta("a"), self.tmp))
        self.assertEqual((await e.doc("youtube:a"))["status"], S.INVALID)


class CleanupFailures(CacheTestCase):
    async def test_failed_delete_is_recorded_then_reconciled(self):
        e = await self.env(settings={"max_tracks": 5})
        await e.play(meta("a", "A - One"))
        e.clock.advance(100)
        await e.play(meta("b", "B - Two"))
        await e.settings.set("max_tracks", 1)
        e.storage.delete_error = StorageError("CHAT_ADMIN_REQUIRED")
        with self.assertLogs(LOGGER, "WARNING") as logs:
            await e.manager.cleanup(force=True)
        self.assertIn("will reconcile", "\n".join(logs.output))
        a = await e.doc("youtube:a")
        self.assertEqual(a["status"], S.EVICT_FAILED)       # not pretending it was removed
        self.assertEqual(e.storage.count(), 2)
        self.assertIsNone(await e.manager.fetch(meta("a"), self.tmp))
        e.storage.delete_error = None                        # rights fixed
        await e.manager.maintain_once()
        self.assertEqual((await e.doc("youtube:a"))["status"], S.EVICTED)
        self.assertEqual(e.storage.count(), 1)

    async def test_undeletable_message_is_restored_not_lied_about(self):
        e = await self.env(settings={"max_tracks": 5, "evict_max_failures": 2})
        await e.play(meta("a"))
        e.clock.advance(100)
        await e.play(meta("b", "B - Two"))
        await e.settings.set("max_tracks", 1)
        e.storage.delete_error = StorageError("denied")
        with self.assertLogs(LOGGER, "WARNING"):
            await e.manager.cleanup(force=True)
            for _ in range(3):
                await e.manager.maintain_once()
        a = await e.doc("youtube:a")
        self.assertEqual(a["status"], S.READY)               # the message does still exist
        self.assertGreater(a["evict_blocked_until"], e.clock())
        self.assertTrue(await e.manager.fetch(meta("a"), self.tmp))

    async def test_a_leased_entry_is_skipped(self):
        e = await self.env(settings={"max_tracks": 5})
        await e.play(meta("a", "A - One"))
        await e.store.lease("youtube:a", e.clock() + 600)    # being served right now
        self.assertIsNone(await e.store.begin_evict("youtube:a", e.clock()))
        self.assertEqual((await e.doc("youtube:a"))["status"], S.READY)

    async def test_only_managed_messages_are_ever_deleted(self):
        e = await self.env(settings={"max_tracks": 5})
        await e.play(meta("a"))
        d = await e.doc("youtube:a")
        mine = d["message_id"]
        foreign = e.storage.put_foreign(d["channel_id"], "my personal message")
        await e.db.cache_tracks.update_one({"track_key": "youtube:a"}, {"$set": {"message_id": foreign}})
        await e.settings.set("max_tracks", 0)
        await e.manager.cleanup(force=True)
        self.assertIn(foreign, e.storage.channels[d["channel_id"]])     # untouched
        self.assertIn(mine, e.storage.channels[d["channel_id"]])
        self.assertEqual((await e.doc("youtube:a"))["status"], S.EVICTED)

    async def test_concurrent_cleanups_evict_once(self):
        e = await self.env(settings={"max_tracks": 5})
        for i in range(4):
            e.clock.advance(100)
            await e.play(meta(f"t{i}", f"A{i} - S{i}"))
        await e.settings.set("max_tracks", 2)
        other = e.another_process()
        await asyncio.gather(e.manager.cleanup(force=True), other.manager.cleanup(force=True))
        self.assertEqual((await e.store.usage())[0], 2)
        self.assertEqual(e.storage.count(), 2)


class Channels(CacheTestCase):
    async def test_unavailable_channel_is_skipped_and_cooled_down(self):
        e = await self.env(channels=(-1001, -1002))
        e.storage.down = {-1002}
        with self.assertLogs(LOGGER, "WARNING") as logs:
            await e.play(meta("a", "A - One"))
        self.assertIn("[cache:channel]", "\n".join(logs.output))
        self.assertEqual((await e.doc("youtube:a"))["channel_id"], -1001)
        rec = {c["_id"]: c for c in await e.store.list_channels()}
        self.assertEqual(rec[-1002]["status"], "unavailable")
        uploads = e.storage.calls["upload"]
        await e.play(meta("b", "B - Two"))                    # does not try -1002 again
        self.assertEqual(e.storage.calls["upload"], uploads + 1)
        e.storage.down = set()
        e.clock.advance(100000)                               # cooldown over
        await e.manager.maintain_once()
        self.assertEqual({c["_id"]: c["status"] for c in await e.store.list_channels()}[-1002], "ok")

    async def test_all_channels_down_never_breaks_playback(self):
        e = await self.env()
        e.storage.down = {-1001, -1002}
        with self.assertLogs(LOGGER, "WARNING"):
            await e.play(meta("a"))
        self.assertNotEqual((await e.doc("youtube:a") or {}).get("status"), S.READY)
        self.assertIsNone(await e.manager.fetch(meta("a"), self.tmp))

    async def test_cached_track_in_dead_channel_falls_back_to_source(self):
        e = await self.env()
        await e.play(meta("a"))
        ch = (await e.doc("youtube:a"))["channel_id"]
        e.storage.down = {ch}
        with self.assertLogs(LOGGER, "WARNING"):
            self.assertIsNone(await e.manager.fetch(meta("a"), self.tmp))
        self.assertEqual((await e.doc("youtube:a"))["status"], S.READY)   # may come back
        gets = e.storage.calls["get"]
        await e.manager.fetch(meta("a"), self.tmp)
        self.assertEqual(e.storage.calls["get"], gets)          # cooldown: not hammered

    async def test_allocation_spreads_and_respects_channel_capacity(self):
        e = await self.env(settings={"channel_max_tracks": 1})
        for i in range(3):
            await e.play(meta(f"t{i}", f"A{i} - S{i}"))
        used = sorted(d["channel_id"] for d in e.db.cache_tracks.docs if d["status"] == S.READY)
        self.assertEqual(used, [-1002, -1001])                  # one per channel, third refused
        self.assertEqual(e.storage.calls["upload"], 2)

    async def test_owner_added_channel_is_used(self):
        e = await self.env(channels=(-1001,))
        await e.store.add_channel(-1005, "owner")
        e.storage.channels[-1005] = {}
        await e.settings.set("max_tracks", 100)
        await e.registry.sync([-1001])
        await e.store.enable_channel(-1001, False)
        await e.play(meta("a"))
        self.assertEqual((await e.doc("youtube:a"))["channel_id"], -1005)


class Permissions(CacheTestCase):
    async def assertNotStored(self, e):
        await e.manager.drain()
        self.assertEqual((e.acquired, e.storage.calls["upload"], e.db.cache_tracks.docs), ([], 0, []))

    async def test_nothing_is_stored_until_a_source_is_allowed(self):
        e = await self.env(settings={"allowed_sources": ()})
        with self.assertLogs(LOGGER, "INFO") as logs:
            await e.play(meta("a"))
        self.assertIn("[cache:skip]", "\n".join(logs.output))
        await self.assertNotStored(e)

    async def test_restricted_tracks_are_never_stored(self):
        e = await self.env()
        await e.play(meta("a", cacheable=False))
        await e.play(meta("b", is_live=True))
        await e.play(meta("c", source="soundcloud"))
        await e.play(meta("d", duration=99999))
        await self.assertNotStored(e)

    async def test_owner_can_allow_and_deny_a_source(self):
        e = await self.env(settings={"allowed_sources": ()})
        await e.settings.set("allowed_sources", ["youtube"])
        await e.play(meta("a"))
        self.assertEqual((await e.doc("youtube:a"))["status"], S.READY)
        await e.settings.set("allowed_sources", [])
        await e.play(meta("b", "B - Two"))
        self.assertIsNone(await e.doc("youtube:b"))

    async def test_oversized_file_is_skipped(self):
        e = await self.env(settings={"max_file_bytes": 10})
        with self.assertLogs(LOGGER, "INFO"):
            await e.play(meta("a"))
        self.assertEqual(e.storage.calls["upload"], 0)


class Backup(CacheTestCase):
    async def test_backup_recorded_only_after_verified_copy(self):
        e = await self.env(channels=(-1001,), backup=-2000)
        await e.play(meta("a"))
        d = await e.doc("youtube:a")
        self.assertEqual(d["backup"]["channel_id"], -2000)
        self.assertIn(d["backup"]["message_id"], e.storage.channels[-2000])
        self.assertTrue(d["backup"]["verified_at"])

    async def test_failed_copy_means_no_backup_claim(self):
        e = await self.env(channels=(-1001,), backup=-2000)
        e.storage.corrupt_copy = True
        with self.assertLogs(LOGGER, "WARNING"):
            await e.play(meta("a"))
        d = await e.doc("youtube:a")
        self.assertEqual(d["status"], S.READY)
        self.assertNotIn("backup", d)
        e.storage.corrupt_copy = False
        await e.manager.maintain_once()                        # retried by the worker
        self.assertIn("backup", await e.doc("youtube:a"))

    async def test_backup_channel_is_never_used_as_primary(self):
        e = await self.env(channels=(-1001,), backup=-2000)
        self.assertEqual(await e.registry.pick(), -1001)
        await e.store.enable_channel(-1001, False)
        self.assertIsNone(await e.registry.pick())

    async def test_lost_primary_is_restored_from_backup(self):
        e = await self.env(channels=(-1001,), backup=-2000)
        await e.play(meta("a"))
        d = await e.doc("youtube:a")
        del e.storage.channels[-1001][d["message_id"]]
        with self.assertLogs(LOGGER, "INFO") as logs:
            path = await e.manager.fetch(meta("a"), os.path.join(self.tmp, "dl"))
        self.assertEqual(open(path, "rb").read(), b"audio:a" * 50)
        self.assertIn("restored from backup", "\n".join(logs.output))
        after = await e.doc("youtube:a")
        self.assertEqual((after["status"], after["channel_id"]), (S.READY, -2000))
        self.assertEqual(e.acquired, ["a"])                    # never went back to the source

    async def test_eviction_removes_both_copies(self):
        e = await self.env(channels=(-1001,), backup=-2000)
        await e.play(meta("a"))
        await e.settings.set("max_tracks", 0)
        await e.manager.cleanup(force=True)
        self.assertEqual(e.storage.count(), 0)
        self.assertEqual((await e.doc("youtube:a"))["status"], S.EVICTED)


class OwnerStatus(CacheTestCase):
    async def test_status_reports_usage(self):
        e = await self.env()
        await e.play(meta("a"))
        s = await e.manager.status()
        self.assertEqual((s["tracks"], s["by_status"]), (1, {S.READY: 1}))
        self.assertTrue(s["bytes"] > 0 and len(s["channels"]) == 2)


if __name__ == "__main__":
    import unittest
    unittest.main()
