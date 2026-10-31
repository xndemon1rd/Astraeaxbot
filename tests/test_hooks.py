"""The player-facing glue: queue parsing, lookup safety, non-blocking start."""

import asyncio
import os
import tempfile
import unittest

from smartcache import runtime
from smartcache import hooks as H
from tests.helpers import CacheTestCase, meta


class QueueEntryParsing(unittest.TestCase):
    def entry(self, **kw):
        base = {"vidid": "dQw4w9WgXcQ", "file": "vid_dQw4w9WgXcQ", "streamtype": "audio",
                "title": "Artist - Song", "dur": "3:45"}
        base.update(kw)
        return base

    def test_youtube_audio_is_cacheable(self):
        self.assertEqual(H.track_from_queue_entry(self.entry()),
                         ("dQw4w9WgXcQ", "Artist - Song", 225))

    def test_local_file_entries_work_too(self):
        e = self.entry(file="downloads/dQw4w9WgXcQ.m4a")
        self.assertIsNotNone(H.track_from_queue_entry(e))

    def test_everything_else_is_ignored(self):
        for bad in (self.entry(streamtype="video"),
                    self.entry(file="live_dQw4w9WgXcQ", dur="Live Track"),
                    self.entry(file="index_url", vidid="http://x/stream.m3u8"),
                    self.entry(vidid="telegram"), self.entry(vidid="soundcloud"),
                    {}, None):
            self.assertIsNone(H.track_from_queue_entry(bad), bad)

    def test_unparseable_duration_is_unknown_not_an_error(self):
        self.assertEqual(H.track_from_queue_entry(self.entry(dur="Live Track"))[2], None)
        self.assertEqual(H._seconds("1:02:03"), 3723)


class Fake:
    """Stands in for the running CacheManager."""

    def __init__(self, fetch=None, delay=0, boom=False):
        self._fetch, self.delay, self.boom, self.played_calls = fetch, delay, boom, []

    async def fetch(self, meta_, dest_dir):
        await asyncio.sleep(self.delay)
        if self.boom:
            raise RuntimeError("db down")
        return self._fetch

    def played(self, meta_):
        if self.boom:
            raise RuntimeError("scheduler down")
        self.played_calls.append(meta_)


class HookSafety(unittest.IsolatedAsyncioTestCase):
    def tearDown(self):
        runtime._manager = None

    async def test_no_manager_means_no_cache_and_no_errors(self):
        runtime._manager = None
        self.assertIsNone(await H.lookup("dQw4w9WgXcQ"))
        H.started("dQw4w9WgXcQ", "A - B", 100)             # must not raise

    async def test_hit_returns_the_local_file(self):
        runtime._manager = Fake(fetch="downloads/x.m4a")
        self.assertEqual(await H.lookup("dQw4w9WgXcQ"), "downloads/x.m4a")

    async def test_slow_storage_falls_back_to_the_source(self):
        os.environ["CACHE_FETCH_TIMEOUT"] = "1"
        try:
            runtime._manager = Fake(fetch="late.m4a", delay=5)
            with self.assertLogs("smartcache", "WARNING") as logs:
                self.assertIsNone(await H.lookup("dQw4w9WgXcQ"))
            self.assertIn("timed out", "\n".join(logs.output))
        finally:
            del os.environ["CACHE_FETCH_TIMEOUT"]

    async def test_lookup_and_start_errors_never_reach_the_player(self):
        runtime._manager = Fake(boom=True)
        with self.assertLogs("smartcache", "ERROR"):
            self.assertIsNone(await H.lookup("dQw4w9WgXcQ"))
            H.started("dQw4w9WgXcQ", "A - B", 100)

    async def test_started_records_the_track(self):
        f = Fake()
        runtime._manager = f
        H.started("dQw4w9WgXcQ", "Artist - Song", 225)
        self.assertEqual(f.played_calls[0].source_id, "dQw4w9WgXcQ")
        self.assertEqual(f.played_calls[0].duration, 225)


class SmallLimits(CacheTestCase):
    async def test_a_limit_of_one_keeps_one_track(self):
        e = await self.env(settings={"max_tracks": 5})
        await e.play(meta("a", "A - One"))
        e.clock.advance(100)
        await e.play(meta("b", "B - Two"))
        await e.settings.set("max_tracks", 1)
        self.assertEqual(await e.manager.cleanup(force=True), 1)   # not 2
        self.assertEqual((await e.store.usage())[0], 1)


if __name__ == "__main__":
    unittest.main()
