"""Pure-logic tests: identity, duplicates, policy, settings, locks, flood, ranking."""

import asyncio
import unittest

from smartcache.cleanup import eviction_score, is_protected, rank_for_eviction
from smartcache.errors import FloodWaitError
from smartcache.flood import with_flood_retry
from smartcache.locks import MongoLock, RequestCoordinator
from smartcache.normalize import (TrackMeta, build_identity, message_tag,
                                  normalize_text, same_recording)
from smartcache.policy import check_policy
from smartcache.settings import DEFAULTS, from_env, parse_size
from tests.fakes import FakeCollection
from tests.helpers import Clock, meta

DAY = 86400


def doc_of(m):
    i = build_identity(m)
    return {"norm_title": i.norm_title, "norm_artist": i.norm_artist,
            "tags": list(i.tags), "duration": i.duration}


class DuplicateDetection(unittest.TestCase):
    def test_source_id_is_the_primary_key(self):
        a = build_identity(meta("abc", "Artist - Song"))
        b = build_identity(meta("abc", "totally different title"))
        self.assertEqual(a.track_key, b.track_key)
        self.assertEqual(a.track_key, "youtube:abc")

    def test_noise_and_case_do_not_matter(self):
        a = build_identity(meta("1", "Daft Punk - One More Time (Official Video)"))
        b = build_identity(meta("2", "DAFT PUNK - one more time [HD]"))
        self.assertEqual((a.norm_artist, a.norm_title), (b.norm_artist, b.norm_title))
        self.assertTrue(same_recording(doc_of(meta("1", "Daft Punk - One More Time (Official Video)")), b))

    def test_versions_are_not_duplicates(self):
        base = doc_of(meta("1", "Artist - Song"))
        for variant in ("Artist - Song (Remix)", "Artist - Song (Live)",
                        "Artist - Song (Acoustic)", "Artist - Song (Sped Up)",
                        "Artist - Song (Instrumental)"):
            self.assertFalse(same_recording(base, build_identity(meta("2", variant))), variant)

    def test_uncertain_matches_stay_distinct(self):
        base = doc_of(meta("1", "Artist - Song", duration=200))
        self.assertFalse(same_recording(base, build_identity(meta("2", "Artist - Song", duration=260))))
        self.assertFalse(same_recording(base, build_identity(meta("2", "Artist - Song", duration=None))))
        self.assertFalse(same_recording(base, build_identity(meta("2", "Other - Song", duration=200))))
        no_artist = build_identity(meta("3", "Song", duration=200))
        self.assertFalse(same_recording(doc_of(meta("4", "Song", duration=200)), no_artist))

    def test_duration_tolerance(self):
        base = doc_of(meta("1", "Artist - Song", duration=200))
        self.assertTrue(same_recording(base, build_identity(meta("2", "Artist - Song", duration=202))))

    def test_normalize_text_unicode(self):
        self.assertEqual(normalize_text("  Ｓｏｎｇ!!  Ünï "), "song ünï")
        self.assertEqual(normalize_text(None), "")

    def test_message_tag_is_stable_and_key_specific(self):
        self.assertEqual(message_tag("youtube:a"), message_tag("youtube:a"))
        self.assertNotEqual(message_tag("youtube:a"), message_tag("youtube:b"))
        self.assertTrue(message_tag("youtube:a").startswith("#astraeacache "))


class Policy(unittest.TestCase):
    cfg = {"allowed_sources": ("youtube",), "max_track_seconds": 3600}

    def test_default_allows_nothing(self):
        self.assertFalse(check_policy(meta("a"), {"allowed_sources": ()}).allowed)

    def test_allowed_source(self):
        self.assertTrue(check_policy(meta("a"), self.cfg).allowed)

    def test_other_source_denied(self):
        self.assertFalse(check_policy(meta("a", source="soundcloud"), self.cfg).allowed)

    def test_source_flag_and_live_and_length(self):
        self.assertFalse(check_policy(meta("a", cacheable=False), self.cfg).allowed)
        self.assertFalse(check_policy(meta("a", is_live=True), self.cfg).allowed)
        self.assertFalse(check_policy(meta("a", duration=7200), self.cfg).allowed)


class SettingsParsing(unittest.TestCase):
    def test_env(self):
        e = from_env({"CACHE_CHANNELS": "-100111, -100222 -100111", "CACHE_MAX_TRACKS": "50",
                      "CACHE_MAX_BYTES": "2GB", "CACHE_ALLOWED_SOURCES": "YouTube, soundcloud",
                      "CACHE_BACKUP_CHANNEL": "-100999"})
        self.assertEqual(e["channels"], [-100111, -100222])
        self.assertEqual(e["max_tracks"], 50)
        self.assertEqual(e["max_bytes"], 2 * 1024 ** 3)
        self.assertEqual(e["allowed_sources"], ("soundcloud", "youtube"))
        self.assertEqual(e["backup_channel"], -100999)

    def test_bad_values_keep_defaults(self):
        e = from_env({"CACHE_MAX_TRACKS": "lots", "CACHE_CHANNELS": "abc"})
        self.assertNotIn("max_tracks", e)
        self.assertEqual(e["channels"], [])
        self.assertEqual(DEFAULTS["allowed_sources"], ())

    def test_parse_size(self):
        self.assertEqual(parse_size("500MB"), 500 * 1024 ** 2)
        self.assertEqual(parse_size("1048576"), 1048576)
        with self.assertRaises(ValueError):
            parse_size("big")


class Ranking(unittest.TestCase):
    cfg = {"protect_recent_hours": 24, "protect_min_plays": 10, "protect_window_days": 30}
    now = 1_700_000_000.0

    def d(self, key, cached_days, plays=0, played_days=None, **kw):
        return {"track_key": key, "cached_at": self.now - cached_days * DAY, "plays": plays,
                "last_played_at": None if played_days is None else self.now - played_days * DAY, **kw}

    def order(self, docs, **kw):
        return [d["track_key"] for d in rank_for_eviction(docs, self.now, self.cfg, **kw)]

    def test_old_and_unplayed_goes_first(self):
        docs = [self.d("new_unplayed", 3), self.d("old_unplayed", 90),
                self.d("old_popular", 90, plays=40, played_days=60),
                self.d("old_rare", 90, plays=1, played_days=80)]
        # a 40-play track outlives even a 3-day-old track nobody has played again
        self.assertEqual(self.order(docs), ["old_unplayed", "old_rare", "new_unplayed", "old_popular"])

    def test_popularity_outweighs_age(self):
        docs = [self.d("older_but_loved", 200, plays=50, played_days=40),
                self.d("younger_but_ignored", 60)]
        self.assertEqual(self.order(docs)[0], "younger_but_ignored")

    def test_recently_played_is_protected(self):
        docs = [self.d("old_but_played_today", 300, plays=1, played_days=0.2), self.d("x", 100)]
        self.assertEqual(self.order(docs), ["x"])

    def test_popular_within_window_is_protected(self):
        docs = [self.d("hit", 300, plays=12, played_days=10), self.d("x", 100)]
        self.assertEqual(self.order(docs), ["x"])

    def test_leased_and_blocked_are_protected(self):
        docs = [self.d("leased", 100, lease_until=self.now + 60),
                self.d("blocked", 100, evict_blocked_until=self.now + 60), self.d("x", 100)]
        self.assertEqual(self.order(docs), ["x"])

    def test_explicit_protection_and_determinism(self):
        docs = [self.d("a", 50), self.d("b", 50), self.d("c", 50)]
        self.assertEqual(self.order(docs, protect_keys=("a",)), ["b", "c"])
        self.assertEqual(self.order(docs), self.order(list(reversed(docs))))

    def test_each_play_lowers_score(self):
        s = [eviction_score(self.d("t", 30, plays=n, played_days=30), self.now) for n in (0, 1, 5)]
        self.assertTrue(s[0] > s[1] > s[2])


class Locks(unittest.IsolatedAsyncioTestCase):
    async def test_lock_is_exclusive_and_expires(self):
        clock, coll = Clock(), FakeCollection()
        await coll.create_index([("_id", 1)], unique=True)
        lock = MongoLock(coll, ttl=60, clock=clock)
        self.assertTrue(await lock.acquire("k", "a"))
        self.assertFalse(await lock.acquire("k", "b"))
        self.assertTrue(await lock.acquire("other", "b"))   # unrelated key unaffected
        clock.advance(61)                                     # holder crashed
        self.assertTrue(await lock.acquire("k", "b"))
        await lock.release("k", "a")                          # stale owner cannot release
        self.assertFalse(await lock.acquire("k", "c"))
        await lock.release("k", "b")
        self.assertTrue(await lock.acquire("k", "c"))

    async def test_hold_releases_on_error(self):
        coll = FakeCollection()
        lock = MongoLock(coll, ttl=60)
        with self.assertRaises(RuntimeError):
            async with lock.hold("k", "a") as got:
                self.assertTrue(got)
                raise RuntimeError("boom")
        self.assertTrue(await lock.acquire("k", "b"))

    async def test_coordinator_single_flight_and_failure_not_sticky(self):
        coord, calls = RequestCoordinator(), []

        async def work():
            calls.append(1)
            await asyncio.sleep(0.01)
            return "r"

        self.assertEqual(await asyncio.gather(*[coord.run("k", work) for _ in range(5)]), ["r"] * 5)
        self.assertEqual(len(calls), 1)

        async def bad():
            await asyncio.sleep(0.01)
            raise ValueError("x")

        res = await asyncio.gather(*[coord.run("k", bad) for _ in range(3)], return_exceptions=True)
        self.assertTrue(all(isinstance(r, ValueError) for r in res))
        self.assertEqual(await coord.run("k", work), "r")      # next attempt is free to run


class FloodWait(unittest.IsolatedAsyncioTestCase):
    async def test_short_wait_is_slept_through(self):
        class FloodWait(Exception):
            value = 3
        slept, n = [], {"i": 0}

        async def fn():
            n["i"] += 1
            if n["i"] == 1:
                raise FloodWait()
            return "ok"

        async def fake_sleep(s):
            slept.append(s)
        self.assertEqual(await with_flood_retry(fn, sleep=fake_sleep), "ok")
        self.assertEqual(slept, [4])

    async def test_long_wait_gives_up(self):
        class FloodWait(Exception):
            x = 900

        async def fn():
            raise FloodWait()
        with self.assertRaises(FloodWaitError) as cm:
            await with_flood_retry(fn, max_wait=120)
        self.assertEqual(cm.exception.seconds, 900)

    async def test_other_errors_pass_through(self):
        async def fn():
            raise KeyError("k")
        with self.assertRaises(KeyError):
            await with_flood_retry(fn)


if __name__ == "__main__":
    unittest.main()


class ChannelRefs(unittest.TestCase):
    def test_links_usernames_and_ids(self):
        from smartcache.settings import parse_channel_refs
        got = parse_channel_refs("https://t.me/xiioq, https://t.me/zsxib @xiioq -1001234 t.me/+invite junk/")
        self.assertEqual(got, ["@xiioq", "@zsxib", -1001234])
        self.assertEqual(parse_channel_refs("https://t.me/c/123456/7"), [-100123456])

    def test_env_uses_refs(self):
        from smartcache.settings import from_env
        self.assertEqual(from_env({"CACHE_CHANNELS": "https://t.me/xiioq https://t.me/zsxib"})["channels"],
                         ["@xiioq", "@zsxib"])


class Resolve(unittest.IsolatedAsyncioTestCase):
    async def test_usernames_become_numeric_ids(self):
        from smartcache.runtime import resolve_channel

        class App:
            async def get_chat(self, ref):
                if ref == "@gone":
                    raise RuntimeError("USERNAME_NOT_OCCUPIED")
                return type("C", (), {"id": -1009})()

        self.assertEqual(await resolve_channel(App(), "@xiioq"), -1009)
        self.assertEqual(await resolve_channel(App(), -1005), -1005)
        with self.assertLogs("smartcache", "WARNING"):
            self.assertIsNone(await resolve_channel(App(), "@gone"))
