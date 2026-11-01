"""Instant play: shared search, early stream-URL lookup, no ffprobe delay."""

import asyncio
import importlib.util
import sys
import time
import types
import unittest
from unittest import mock


def _load(name, path, stubs):
    with mock.patch.dict(sys.modules, stubs):
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    return mod


def _stub(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    return m


_opts = _stub("Astraea.utils.ytopts", common_opts=lambda: {}, cli_args=lambda: [])
ytsearch = _load(
    "ytsearch_t",
    "Astraea/utils/ytsearch.py",
    {"yt_dlp": _stub("yt_dlp"), "Astraea.utils.ytopts": _opts},
)

_stubs = {
    "aiohttp": _stub("aiohttp"),
    "yt_dlp": _stub("yt_dlp"),
    "pyrogram": _stub("pyrogram"),
    "pyrogram.types": _stub("pyrogram.types", Message=object),
    "config": _stub("config", YTDOWNLOADER="x"),
    "Astraea.utils.ytsearch": ytsearch,
    "Astraea.utils.ytopts": _opts,
    "Astraea.utils.database": _stub("Astraea.utils.database", is_on_off=None),
    "Astraea.utils.formatters": _stub(
        "Astraea.utils.formatters", time_to_seconds=lambda x: 0
    ),
}
yt = _load("youtube_t", "Astraea/platforms/Youtube.py", _stubs)


class SharedSearch(unittest.IsolatedAsyncioTestCase):
    async def test_same_query_runs_one_search(self):
        calls = []

        async def fake(self):
            calls.append(self.query)
            await asyncio.sleep(0.05)
            return {"result": [{"id": "abcdefghijk"}]}

        ytsearch._CACHE.clear()
        with mock.patch.object(ytsearch.VideosSearch, "_next_uncached", fake):
            a, b = await asyncio.gather(
                ytsearch.VideosSearch("lofi", limit=1).next(),
                ytsearch.VideosSearch("lofi", limit=1).next(),
            )
            c = await ytsearch.VideosSearch("lofi", limit=1).next()
        self.assertEqual(calls, ["lofi"])
        self.assertEqual(a, b)
        self.assertEqual(a, c)
        self.assertEqual(ytsearch._INFLIGHT, {})


class StreamStart(unittest.IsolatedAsyncioTestCase):
    VID = "abcdefghijk"

    def setUp(self):
        yt._url_cache.clear()
        yt._resolving.clear()
        self.api = yt.YouTubeAPI()
        self.urls = []

        def audio_url(link):
            self.urls.append(link)
            time.sleep(0.05)
            return "https://stream.example/a.m4a"

        async def no_lookup(_vid):
            return None

        async def probe(_url, timeout=8.0):
            raise AssertionError("ffprobe must not run on the play path")

        import smartcache.hooks as hooks

        self.patches = [
            mock.patch.object(self.api, "_audio_url", audio_url),
            mock.patch.object(self.api, "prefetch", lambda vid: None),
            mock.patch.object(yt, "cached_file", lambda vid: None),
            mock.patch.object(yt, "probe_audio", probe),
            mock.patch.object(hooks, "lookup", no_lookup),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    async def test_plays_from_stream_without_probe(self):
        url, direct = await self.api.download(self.VID, None, videoid=True)
        self.assertEqual(url, "https://stream.example/a.m4a")
        self.assertIsNone(direct)
        self.assertEqual(len(self.urls), 1)

    async def test_warm_then_download_looks_up_once(self):
        link = f"https://www.youtube.com/watch?v={self.VID}"
        await self.api.warm("ignored", link=link)
        url, _ = await self.api.download(self.VID, None, videoid=True)
        self.assertEqual(url, "https://stream.example/a.m4a")
        self.assertEqual(len(self.urls), 1)

    async def test_download_joins_a_running_lookup(self):
        self.api.preresolve(self.VID)
        url, _ = await self.api.download(self.VID, None, videoid=True)
        self.assertTrue(url)
        self.assertEqual(len(self.urls), 1)

    async def test_second_play_uses_cached_url_and_still_streams(self):
        await self.api.download(self.VID, None, videoid=True)
        t = time.perf_counter()
        url, direct = await self.api.download(self.VID, None, videoid=True)
        self.assertLess(time.perf_counter() - t, 0.03)
        self.assertEqual((url, direct), ("https://stream.example/a.m4a", None))
        self.assertEqual(len(self.urls), 1)

    async def test_warm_searches_with_the_same_key_as_track(self):
        seen = []

        class FakeSearch:
            def __init__(self, q, limit=1):
                seen.append((q, limit))

            async def next(self):
                return {"result": [{"id": TestVid}]}

        TestVid = self.VID
        with mock.patch.object(yt, "VideosSearch", FakeSearch):
            await self.api.warm("tom & jerry")
        self.assertEqual(seen, [("tom ", 1)])  # track() cuts at "&" too
        self.assertEqual(len(self.urls), 1)

    async def test_failed_lookup_falls_back_to_download(self):
        def boom(link):
            raise RuntimeError("blocked")

        async def dl(link):
            return "downloads/x.m4a"

        with mock.patch.object(self.api, "_audio_url", boom), mock.patch.object(
            self.api, "download_file", dl
        ):
            path, direct = await self.api.download(self.VID, None, videoid=True)
        self.assertEqual((path, direct), ("downloads/x.m4a", True))


if __name__ == "__main__":
    unittest.main()
