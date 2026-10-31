import os
import tempfile
import unittest

from smartcache.channels import ChannelRegistry
from smartcache.locks import MongoLock
from smartcache.manager import CacheManager
from smartcache.normalize import TrackMeta
from smartcache.settings import Settings
from smartcache.store import CacheStore
from tests.fakes import FakeDB, FakeStorage


class Clock:
    def __init__(self, now=1_700_000_000.0):
        self.now = now

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def meta(vid, title="Artist - Song", duration=200, **kw):
    return TrackMeta(source=kw.pop("source", "youtube"), source_id=vid,
                     title=title, duration=duration, **kw)


class Env:
    """A complete cache wired to fakes.  ``acquire`` counts and logs calls."""

    def __init__(self, tmp, channels=(-1001, -1002), settings=None, backup=None,
                 db=None, storage=None, clock=None, acquire_error=None):
        self.tmp = tmp
        self.clock = clock or Clock()
        self.db = db or FakeDB()
        self.storage = storage or FakeStorage(list(channels) + ([backup] if backup else []))
        self.store = CacheStore(self.db)
        env = {
            "allowed_sources": ("youtube",), "protect_recent_hours": 0,
            "protect_min_plays": 0, "maintenance_interval": 1,
        }
        if backup:
            env["backup_channel"] = backup
        env.update(settings or {})
        self.settings = Settings(self.store, env, ttl=0, clock=self.clock)
        self.registry = ChannelRegistry(self.store, self.settings, clock=self.clock)
        self.acquired = []
        self.acquire_error = acquire_error
        self.manager = CacheManager(
            store=self.store, storage=self.storage, registry=self.registry,
            settings=self.settings, acquire=self._acquire,
            locks=MongoLock(self.db.cache_locks, clock=self.clock),
            stage_dir=os.path.join(tmp, "stage"), clock=self.clock,
        )
        self._channels, self._backup = list(channels), backup

    async def setup(self):
        await self.store.ensure_indexes()
        await self.registry.sync(self._channels)
        if self._backup:
            await self.store.add_channel(self._backup, "backup")
        return self

    def another_process(self):
        """A second manager sharing the same MongoDB and Telegram (multi-worker)."""
        other = Env(self.tmp, self._channels, backup=self._backup, db=self.db,
                    storage=self.storage, clock=self.clock)
        other.settings = self.settings
        other.manager.settings = self.settings
        other.acquire_error = self.acquire_error
        other.acquired = self.acquired
        return other

    async def _acquire(self, m):
        self.acquired.append(m.source_id)
        if self.acquire_error:
            raise self.acquire_error
        await __import__("asyncio").sleep(0.01)
        path = os.path.join(self.tmp, f"{m.source_id}.m4a")
        with open(path, "wb") as fh:
            fh.write(("audio:" + m.source_id).encode() * 50)
        return path

    async def play(self, m):
        """Playback started -> wait for the background caching to finish."""
        self.manager.played(m)
        await self.manager.drain()

    async def doc(self, key):
        return await self.db.cache_tracks.find_one({"track_key": key})


class CacheTestCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = self._tmp.name
        self.addCleanup(self._tmp.cleanup)

    async def env(self, **kw):
        return await Env(self.tmp, **kw).setup()
