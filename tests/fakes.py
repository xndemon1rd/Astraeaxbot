"""In-memory stand-ins for MongoDB (motor) and Telegram, for unit tests.

No network, no credentials, no third-party packages.  The fake collection
yields to the event loop on every operation (like a real round trip) so
concurrent coroutines genuinely interleave, while each single operation is
atomic, as in MongoDB.
"""

import asyncio
import copy
import itertools
import os

from smartcache.errors import (ChannelUnavailable, MessageMissing,
                               StorageError)
from smartcache.storage import StoredRef


class DuplicateKeyError(Exception):
    code = 11000


def _cmp(op, a, b):
    if a is None:
        return False
    return {"$lt": a < b, "$lte": a <= b, "$gt": a > b, "$gte": a >= b}[op]


def _match(doc, q):
    for k, cond in q.items():
        if k == "$or":
            if not any(_match(doc, s) for s in cond):
                return False
            continue
        if k == "$and":
            if not all(_match(doc, s) for s in cond):
                return False
            continue
        val = doc.get(k)
        if isinstance(cond, dict) and cond and all(o.startswith("$") for o in cond):
            for op, arg in cond.items():
                if op == "$in":
                    vals = val if isinstance(val, list) else [val]
                    if not any(v in arg for v in vals):
                        return False
                elif op == "$ne":
                    if val == arg:
                        return False
                elif op == "$exists":
                    if (k in doc) != bool(arg):
                        return False
                elif op in ("$lt", "$lte", "$gt", "$gte"):
                    if not _cmp(op, val, arg):
                        return False
                else:
                    raise NotImplementedError(op)
        elif isinstance(val, list) and not isinstance(cond, list):
            if cond not in val:
                return False
        elif val != cond:
            return False
    return True


class Result:
    def __init__(self, matched=0, modified=0, inserted_id=None):
        self.matched_count, self.modified_count = matched, modified
        self.inserted_id = inserted_id


class Cursor:
    def __init__(self, rows):
        self._rows, self._sort, self._limit = rows, [], None

    def sort(self, spec):
        self._sort = spec
        return self

    def limit(self, n):
        self._limit = n
        return self

    def _final(self):
        rows = list(self._rows)
        for key, direction in reversed(self._sort):
            rows.sort(key=lambda d, k=key: (d.get(k) is not None, d.get(k) or 0), reverse=direction < 0)
        return rows[: self._limit] if self._limit else rows

    async def to_list(self, length=None):
        await asyncio.sleep(0)
        rows = self._final()
        return copy.deepcopy(rows[:length] if length else rows)


class FakeCollection:
    def __init__(self):
        self.docs = []
        self.unique = [("_id",)]
        self._ids = itertools.count(1)
        self.fail_next = None        # set an exception to raise on the next op

    def _check_fail(self):
        if self.fail_next:
            exc, self.fail_next = self.fail_next, None
            raise exc

    async def create_index(self, keys, unique=False, **_):
        if unique:
            self.unique.append(tuple(k for k, _d in keys))

    async def insert_one(self, doc):
        await asyncio.sleep(0)
        self._check_fail()
        doc = copy.deepcopy(doc)
        doc.setdefault("_id", next(self._ids))
        for idx in self.unique:
            if any(all(d.get(k) == doc.get(k) for k in idx) for d in self.docs):
                raise DuplicateKeyError(f"duplicate key {idx}")
        self.docs.append(doc)
        return Result(inserted_id=doc["_id"])

    def _first(self, q):
        return next((d for d in self.docs if _match(d, q)), None)

    async def find_one(self, q, projection=None):
        await asyncio.sleep(0)
        self._check_fail()
        d = self._first(q)
        return copy.deepcopy(d) if d else None

    def find(self, q=None, projection=None):
        return Cursor([d for d in self.docs if _match(d, q or {})])

    @staticmethod
    def _apply(doc, update):
        for op, fields in update.items():
            for k, v in fields.items():
                if op in ("$set", "$setOnInsert"):
                    doc[k] = copy.deepcopy(v)
                elif op == "$unset":
                    doc.pop(k, None)
                elif op == "$inc":
                    doc[k] = (doc.get(k) or 0) + v
                elif op == "$addToSet":
                    lst = doc.setdefault(k, [])
                    if v not in lst:
                        lst.append(v)
                else:
                    raise NotImplementedError(op)

    async def update_one(self, q, update, upsert=False):
        await asyncio.sleep(0)
        self._check_fail()
        d = self._first(q)
        if d is None:
            if not upsert:
                return Result(0, 0)
            d = {k: v for k, v in q.items() if not k.startswith("$") and not isinstance(v, dict)}
            self._apply(d, update)
            d.setdefault("_id", next(self._ids))
            self.docs.append(d)
            return Result(0, 1, d["_id"])
        update = {k: v for k, v in update.items() if k != "$setOnInsert"}
        self._apply(d, update)
        return Result(1, 1)

    async def find_one_and_update(self, q, update, return_document=False):
        await asyncio.sleep(0)
        self._check_fail()
        d = self._first(q)
        if d is None:
            return None
        before = copy.deepcopy(d)
        self._apply(d, update)
        return copy.deepcopy(d) if return_document else before

    async def delete_one(self, q):
        await asyncio.sleep(0)
        d = self._first(q)
        if d is not None:
            self.docs.remove(d)
        return Result(1 if d else 0)

    async def count_documents(self, q):
        await asyncio.sleep(0)
        return sum(1 for d in self.docs if _match(d, q))

    def aggregate(self, pipeline):
        rows = self.docs
        out = None
        for stage in pipeline:
            if "$match" in stage:
                rows = [d for d in rows if _match(d, stage["$match"])]
            elif "$group" in stage:
                spec = stage["$group"]
                groups = {}
                for d in rows:
                    gid = d.get(spec["_id"][1:]) if spec["_id"] else None
                    g = groups.setdefault(gid, {"_id": gid})
                    for name, acc in spec.items():
                        if name == "_id":
                            continue
                        inc = 1 if acc["$sum"] == 1 else (d.get(acc["$sum"][1:]) or 0)
                        g[name] = g.get(name, 0) + inc
                out = list(groups.values())
                rows = out
        return Cursor(rows)


class FakeDB:
    def __init__(self):
        self.cache_tracks = FakeCollection()
        self.cache_channels = FakeCollection()
        self.cache_settings = FakeCollection()
        self.cache_locks = FakeCollection()


class Msg:
    def __init__(self, mid, caption, data):
        self.id, self.caption, self.data = mid, caption, data


class FakeStorage:
    """Behaves like TelegramStorage but keeps messages in memory."""

    def __init__(self, channels):
        self.channels = {c: {} for c in channels}
        self.down = set()               # channels that raise ChannelUnavailable
        self.upload_error = None        # exception raised by the next upload(s)
        self.upload_errors_left = 0
        self.delete_error = None
        self.corrupt_copy = False
        self.upload_delay = 0
        self._ids = itertools.count(100)
        self.calls = {"upload": 0, "get": 0, "download": 0, "delete": 0, "copy": 0}

    def _chan(self, cid):
        if cid in self.down or cid not in self.channels:
            raise ChannelUnavailable(f"channel {cid} unavailable")
        return self.channels[cid]

    async def check_channel(self, cid):
        self._chan(cid)

    async def upload(self, cid, path, *, caption, title=None, performer=None, duration=0):
        self.calls["upload"] += 1
        await asyncio.sleep(self.upload_delay)
        if self.upload_errors_left:
            self.upload_errors_left -= 1
            raise self.upload_error
        chan = self._chan(cid)
        data = open(path, "rb").read()
        m = Msg(next(self._ids), caption, data)
        chan[m.id] = m
        return StoredRef(cid, m.id, f"fid{m.id}", f"uid{m.id}", len(data))

    async def get(self, cid, mid, tag):
        self.calls["get"] += 1
        await asyncio.sleep(0)
        m = self._chan(cid).get(mid)
        if m is None:
            raise MessageMissing(f"message {mid} not found in {cid}")
        if tag not in (m.caption or ""):
            raise MessageMissing(f"message {mid} in {cid} is not a managed cache message")
        return m

    async def download(self, msg, dest):
        self.calls["download"] += 1
        await asyncio.sleep(0)
        os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
        with open(dest, "wb") as fh:
            fh.write(msg.data)
        return dest

    async def delete(self, cid, mid, tag):
        self.calls["delete"] += 1
        try:
            await self.get(cid, mid, tag)
        except MessageMissing as e:
            if "not a managed" in str(e):
                raise
            return True
        if self.delete_error:
            raise self.delete_error
        del self._chan(cid)[mid]
        return True

    async def copy(self, src, mid, dst, tag):
        self.calls["copy"] += 1
        m = await self.get(src, mid, tag)
        chan = self._chan(dst)
        if self.corrupt_copy:
            raise StorageError("backup copy size differs from the original")
        c = Msg(next(self._ids), m.caption, m.data)
        chan[c.id] = c
        return StoredRef(dst, c.id, None, f"uid{c.id}", len(c.data))

    # test helpers
    def put_foreign(self, cid, text="my own message"):
        m = Msg(next(self._ids), text, b"x")
        self.channels[cid][m.id] = m
        return m.id

    def count(self):
        return sum(len(c) for c in self.channels.values())
