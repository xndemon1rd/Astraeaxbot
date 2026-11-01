#
# Copyright (c) 2026 Team Aqua. All rights reserved.
#
# This file is proprietary. See the LICENSE file in the project root.

import asyncio
import glob
import os
import re
import time
from typing import Union

import aiohttp
import yt_dlp
from pyrogram.types import Message
from Astraea.utils.ytsearch import VideosSearch, cache_put

import config
from Astraea.utils.database import is_on_off
from Astraea.utils.formatters import time_to_seconds
from Astraea.utils.ytopts import cli_args, common_opts


_ID_RE = re.compile(r"(?:v=|youtu\.be/|shorts/|live/)([0-9A-Za-z_-]{11})")
_PARTIAL = (".part", ".ytdl", ".temp", ".tmp")
_inflight = {}  # video id -> asyncio.Task (background cache downloads)
_url_cache = {}  # video id -> (expiry, stream url)
_resolving = {}  # video id -> asyncio.Task (stream URL being looked up now)
_URL_TTL = 20 * 60
_STREAM_FMT = (
    "bestaudio[ext=m4a][protocol^=http]/bestaudio[protocol^=http]"
    "/bestaudio/best"
)


async def probe_audio(url: str, timeout: float = 8.0) -> bool:
    """True if ffprobe can open ``url`` and finds an audio stream.

    This is exactly what py-tgcalls needs; when it fails the call would raise
    NoAudioSourceFound, so such URLs are never handed to it.
    """
    proc = None
    try:
        proc = await asyncio.create_subprocess_exec(
            "ffprobe", "-v", "error",
            "-rw_timeout", str(int(timeout * 1_000_000)),
            "-select_streams", "a:0",
            "-show_entries", "stream=codec_type",
            "-of", "csv=p=0",
            url,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
        return b"audio" in out
    except Exception:
        if proc and proc.returncode is None:
            try:
                proc.kill()
            except Exception:
                pass
        return False


def _fast_play() -> bool:
    return os.getenv("FAST_PLAY", "True").strip().lower() not in (
        "0", "false", "no", "off",
    )


def _probe_stream() -> bool:
    """Check every stream URL with ffprobe before use (slower, off by default).

    The check cost 0.5-2 s on every play.  It is not needed: when ffmpeg
    cannot read a URL, ``Call.join_call`` / ``Call._change`` already catch
    NoAudioSourceFound and fall back to the downloaded file.
    """
    return os.getenv("PROBE_STREAM", "False").strip().lower() in (
        "1", "true", "yes", "on",
    )


def _video_id(link: str):
    m = _ID_RE.search(link or "")
    return m.group(1) if m else None


def cached_file(vid):
    """Finished audio file for ``vid`` in downloads/, or None.  No network."""
    if not vid:
        return None
    for f in glob.glob(os.path.join("downloads", f"{vid}.*")):
        if not f.endswith(_PARTIAL) and os.path.getsize(f) > 0:
            return f
    return None


class YouTubeAPI:
    def __init__(self):
        self.base = "https://www.youtube.com/watch?v="
        self.regex = r"(?:youtube\.com|youtu\.be)"
        self.status = "https://www.youtube.com/oembed?url="
        self.listbase = "https://youtube.com/playlist?list="
        self.reg = re.compile(
            r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])"
        )

    async def exists(
        self, link: str, videoid: Union[bool, str] = None
    ):
        if videoid:
            link = self.base + link
        if re.search(self.regex, link):
            return True
        else:
            return False

    async def url(self, message_1: Message) -> Union[str, None]:
        messages = [message_1]
        if message_1.reply_to_message:
            messages.append(message_1.reply_to_message)
        text = ""
        offset = None
        length = None
        for message in messages:
            if offset:
                break
            if message.entities:
                for entity in message.entities:
                    if entity.type == "url":
                        text = message.text or message.caption
                        offset, length = entity.offset, entity.length
                        break
            elif message.caption_entities:
                for entity in message.caption_entities:
                    if entity.type == "text_link":
                        return entity.url
        if offset in (None,):
            return None
        return text[offset : offset + length]

    async def details(
        self, link: str, videoid: Union[bool, str] = None
    ):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        results = VideosSearch(link, limit=1)
        for result in (await results.next())["result"]:
            title = result["title"]
            duration_min = result["duration"]
            thumbnail = result["thumbnails"][0]["url"].split("?")[0]
            vidid = result["id"]
            if str(duration_min) == "None":
                duration_sec = 0
            else:
                duration_sec = int(time_to_seconds(duration_min))
        return title, duration_min, duration_sec, thumbnail, vidid

    async def title(
        self, link: str, videoid: Union[bool, str] = None
    ):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        results = VideosSearch(link, limit=1)
        for result in (await results.next())["result"]:
            title = result["title"]
        return title

    async def duration(
        self, link: str, videoid: Union[bool, str] = None
    ):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        results = VideosSearch(link, limit=1)
        for result in (await results.next())["result"]:
            duration = result["duration"]
        return duration

    async def thumbnail(
        self, link: str, videoid: Union[bool, str] = None
    ):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        results = VideosSearch(link, limit=1)
        for result in (await results.next())["result"]:
            thumbnail = result["thumbnails"][0]["url"].split("?")[0]
        return thumbnail

    async def video(
        self, link: str, videoid: Union[bool, str] = None
    ):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        proc = await asyncio.create_subprocess_exec(
            "yt-dlp",
            *cli_args(),
            "-g",
            "-f",
            "best[height<=?720][width<=?1280]",
            f"{link}",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        if stdout:
            return 1, stdout.decode().split("\n")[0]
        else:
            return 0, stderr.decode()

    async def playlist(
        self, link, limit, user_id, videoid: Union[bool, str] = None
    ):
        if videoid:
            link = self.listbase + link
        if "&" in link:
            link = link.split("&")[0]
        proc = await asyncio.create_subprocess_exec(
            "yt-dlp",
            *cli_args(),
            "-i",
            "--get-id",
            "--flat-playlist",
            "--playlist-end",
            str(limit),
            "--skip-download",
            link,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await proc.communicate()
        return [x for x in stdout.decode("utf-8", "ignore").split("\n") if x]

    async def track(
        self, link: str, videoid: Union[bool, str] = None
    ):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        results = VideosSearch(link, limit=1)
        data = await results.next()
        for result in data["result"]:
            title = result["title"]
            duration_min = result["duration"]
            vidid = result["id"]
            yturl = result["link"]
            cache_put(self.base + vidid, 1, data)
            thumbnail = result["thumbnails"][0]["url"].split("?")[0]
        track_details = {
            "title": title,
            "link": yturl,
            "vidid": vidid,
            "duration_min": duration_min,
            "thumb": thumbnail,
        }
        return track_details, vidid

    async def formats(
        self, link: str, videoid: Union[bool, str] = None
    ):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        ytdl_opts = {**common_opts(), "quiet": True}
        ydl = yt_dlp.YoutubeDL(ytdl_opts)
        with ydl:
            formats_available = []
            r = ydl.extract_info(link, download=False)
            for format in r["formats"]:
                try:
                    str(format["format"])
                except:
                    continue
                if not "dash" in str(format["format"]).lower():
                    try:
                        format["format"]
                        format["filesize"]
                        format["format_id"]
                        format["ext"]
                        format["format_note"]
                    except:
                        continue
                    formats_available.append(
                        {
                            "format": format["format"],
                            "filesize": format["filesize"],
                            "format_id": format["format_id"],
                            "ext": format["ext"],
                            "format_note": format["format_note"],
                            "yturl": link,
                        }
                    )
        return formats_available, link

    async def slider(
        self,
        link: str,
        query_type: int,
        videoid: Union[bool, str] = None,
    ):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        a = VideosSearch(link, limit=10)
        result = (await a.next()).get("result")
        title = result[query_type]["title"]
        duration_min = result[query_type]["duration"]
        vidid = result[query_type]["id"]
        thumbnail = result[query_type]["thumbnails"][0]["url"].split(
            "?"
        )[0]
        return title, duration_min, thumbnail, vidid

    async def download(
        self,
        link: str,
        mystic,
        video: Union[bool, str] = None,
        videoid: Union[bool, str] = None,
        songaudio: Union[bool, str] = None,
        songvideo: Union[bool, str] = None,
        format_id: Union[bool, str] = None,
        title: Union[bool, str] = None,
    ) -> str:
        if videoid:
            link = self.base + link
        loop = asyncio.get_running_loop()

        def audio_dl():
            ydl_optssx = {
                "format": "bestaudio[ext=m4a]/bestaudio/best",
                "outtmpl": "downloads/%(id)s.%(ext)s",
                "geo_bypass": True,
                "nocheckcertificate": True,
                "quiet": True,
                "no_warnings": True,
                "concurrent_fragment_downloads": 4,
            }
            x = yt_dlp.YoutubeDL({**common_opts(), **ydl_optssx})
            # a single extract+download pass (it used to extract twice)
            info = x.extract_info(link, download=True)
            return x.prepare_filename(info)

        def video_dl():
            ydl_optssx = {
                "format": "(bestvideo[height<=?720][width<=?1280][ext=mp4])+(bestaudio[ext=m4a])",
                "outtmpl": "downloads/%(id)s.%(ext)s",
                "geo_bypass": True,
                "nocheckcertificate": True,
                "quiet": True,
                "no_warnings": True,
            }
            x = yt_dlp.YoutubeDL({**common_opts(), **ydl_optssx})
            info = x.extract_info(link, False)
            xyz = os.path.join(
                "downloads", f"{info['id']}.{info['ext']}"
            )
            if os.path.exists(xyz):
                return xyz
            x.download([link])
            return xyz

        def song_video_dl():
            formats = f"{format_id}+140"
            fpath = f"downloads/{title}"
            ydl_optssx = {
                "format": formats,
                "outtmpl": fpath,
                "geo_bypass": True,
                "nocheckcertificate": True,
                "quiet": True,
                "no_warnings": True,
                "prefer_ffmpeg": True,
                "merge_output_format": "mp4",
            }
            x = yt_dlp.YoutubeDL({**common_opts(), **ydl_optssx})
            x.download([link])

        def song_audio_dl():
            fpath = f"downloads/{title}.%(ext)s"
            ydl_optssx = {
                "format": format_id,
                "outtmpl": fpath,
                "geo_bypass": True,
                "nocheckcertificate": True,
                "quiet": True,
                "no_warnings": True,
                "prefer_ffmpeg": True,
                "postprocessors": [
                    {
                        "key": "FFmpegExtractAudio",
                        "preferredcodec": "mp3",
                        "preferredquality": "192",
                    }
                ],
            }
            x = yt_dlp.YoutubeDL({**common_opts(), **ydl_optssx})
            x.download([link])

        if songvideo:
            await loop.run_in_executor(None, song_video_dl)
            fpath = f"downloads/{title}.mp4"
            return fpath
        elif songaudio:
            await loop.run_in_executor(None, song_audio_dl)
            fpath = f"downloads/{title}.mp3"
            return fpath
        elif video:
            if await is_on_off(config.YTDOWNLOADER):
                direct = True
                downloaded_file = await loop.run_in_executor(
                    None, video_dl
                )
            else:
                proc = await asyncio.create_subprocess_exec(
                    "yt-dlp",
                    *cli_args(),
                    "-g",
                    "-f",
                    "best[height<=?720][width<=?1280]",
                    f"{link}",
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                stdout, stderr = await proc.communicate()
                if stdout:
                    downloaded_file = stdout.decode().split("\n")[0]
                    direct = None
                else:
                    return
        else:
            direct = True
            vid = _video_id(link)
            hit = cached_file(vid)
            if hit:  # already on disk: starts instantly, no network
                return hit, True
            # the stream URL is looked up while the smart cache is asked, not
            # after it (it is usually already resolved by ``warm``)
            fast = bool(vid) and _fast_play()
            if fast:
                self.preresolve(vid)
            if vid:
                # smart cache: a copy in the private storage channel means the
                # original source is not contacted at all
                from smartcache.hooks import lookup

                hit = await lookup(vid)
                if hit:
                    return hit, True
            if fast:
                hit = cached_file(vid)  # finished while we were asking
                if hit:
                    return hit, True
                url = await self._wait_url(vid)
                if url:
                    # play from the stream right away, cache in the background
                    self.prefetch(vid)
                    return url, None
            downloaded_file = await self.download_file(link)
        return downloaded_file, direct

    def _fresh_url(self, vid):
        hit = _url_cache.get(vid)
        if hit and hit[0] > time.time():
            return hit[1]
        return None

    async def _resolve_url(self, vid):
        """Look the stream URL up once (cached for ``_URL_TTL``)."""
        url = self._fresh_url(vid)
        if url:
            return url
        loop = asyncio.get_running_loop()
        try:
            url = await loop.run_in_executor(
                None, self._audio_url, self.base + vid
            )
        except Exception:
            url = None
        if url and _probe_stream() and not await probe_audio(url):
            url = None
        if url:
            _url_cache[vid] = (time.time() + _URL_TTL, url)
        return url

    def preresolve(self, vid):
        """Start looking up ``vid``'s stream URL in the background.

        Returns the running task (shared by every caller), or None when the
        track is already on disk.  Safe to call any number of times.
        """
        if not vid or cached_file(vid):
            return None
        task = _resolving.get(vid)
        if task is not None:
            return task
        if self._fresh_url(vid):
            return None
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return None
        task = loop.create_task(self._resolve_url(vid))

        def _done(t, v=vid):
            _resolving.pop(v, None)
            if not t.cancelled():
                t.exception()  # mark retrieved

        task.add_done_callback(_done)
        _resolving[vid] = task
        return task

    async def _wait_url(self, vid, task=None):
        url = self._fresh_url(vid)
        if url:
            return url
        task = task or _resolving.get(vid)
        if task is None:
            return await self._resolve_url(vid)
        try:
            return await asyncio.shield(task)
        except Exception:
            return None

    def warm(self, query, link=None):
        """Get a track ready before the command has even been processed.

        Called the moment a /play message arrives: it runs the search and
        looks up the stream URL while the bot is still reading settings and
        sending its status message, so ``download`` finds everything ready.
        Fire and forget, never raises.
        """
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return None

        async def _go():
            try:
                vid = _video_id(link) if link else None
                if not vid and not link:
                    # same normalisation as ``track`` so both share one search
                    q = query.split("&")[0] if "&" in query else query
                    data = await VideosSearch(q, limit=1).next()
                    results = (data or {}).get("result") or []
                    vid = results[0]["id"] if results else None
                if vid:
                    self.preresolve(vid)
            except Exception:
                pass

        return loop.create_task(_go())

    async def download_file(self, link: str):
        """Local audio file for ``link`` (yt-dlp, then the backup API)."""
        loop = asyncio.get_running_loop()
        vid = _video_id(link)
        hit = cached_file(vid)
        if hit:
            return hit

        def audio_dl():
            opts = {
                "format": "bestaudio[ext=m4a]/bestaudio/best",
                "outtmpl": "downloads/%(id)s.%(ext)s",
                "geo_bypass": True,
                "nocheckcertificate": True,
                "quiet": True,
                "no_warnings": True,
                "noplaylist": True,
                "concurrent_fragment_downloads": 4,
            }
            x = yt_dlp.YoutubeDL({**common_opts(), **opts})
            info = x.extract_info(link, download=True)
            return x.prepare_filename(info)

        try:
            path = await loop.run_in_executor(None, audio_dl)
            if path and os.path.exists(path) and os.path.getsize(path) > 0:
                return path
        except Exception:
            pass
        from Astraea.platforms import Fallback

        path = await Fallback.fetch(link, is_id=False, video=False)
        if not path:
            raise RuntimeError("could not get an audio source for " + link)
        return path

    async def ensure_file(self, vid):
        """Local audio file for ``vid`` for the smart cache to upload.

        Reuses the finished download or the in-flight background prefetch, so
        caching never downloads a track a second time.
        """
        hit = cached_file(vid)
        if hit:
            return hit
        task = _inflight.get(vid)
        if task is not None:
            try:
                await asyncio.shield(task)
            except Exception:
                pass
            hit = cached_file(vid)
            if hit:
                return hit
        return await self.download_file(self.base + vid)

    async def recover(self, link: str):
        """A playable local file for a stream URL / link that just failed."""
        vid = _video_id(link)
        if not vid:  # a resolved stream URL: find which track it belonged to
            for k, (_, u) in list(_url_cache.items()):
                if u == link:
                    vid = k
                    break
        if vid:
            _url_cache.pop(vid, None)
            _resolving.pop(vid, None)
            return await self.download_file(self.base + vid)
        return None

    def _audio_url(self, link: str):
        """Direct audio stream URL (no download).  Runs in a thread."""
        opts = {
            "format": _STREAM_FMT,
            "geo_bypass": True,
            "nocheckcertificate": True,
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "skip_download": True,
        }
        with yt_dlp.YoutubeDL({**common_opts(), **opts}) as ydl:
            info = ydl.extract_info(link, download=False)
        url = info.get("url")
        if not url and info.get("requested_formats"):
            url = info["requested_formats"][0].get("url")
        return url

    def prefetch(self, vid):
        """Cache a track's audio in the background (safe to call twice)."""
        if not vid or cached_file(vid) or vid in _inflight:
            return None
        link = self.base + vid
        loop = asyncio.get_running_loop()

        def _dl():
            opts = {
                "format": "bestaudio[ext=m4a]/bestaudio/best",
                "outtmpl": "downloads/%(id)s.%(ext)s",
                "geo_bypass": True,
                "nocheckcertificate": True,
                "quiet": True,
                "no_warnings": True,
                "noplaylist": True,
                "concurrent_fragment_downloads": 4,
            }
            with yt_dlp.YoutubeDL({**common_opts(), **opts}) as ydl:
                ydl.download([link])

        async def _run():
            try:
                from smartcache.hooks import lookup

                if await lookup(vid):  # cached copy saved to downloads/
                    return
                await loop.run_in_executor(None, _dl)
            except Exception:
                pass
            finally:
                _inflight.pop(vid, None)

        _inflight[vid] = loop.create_task(_run())
        return _inflight[vid]

    def prefetch_next(self, chat_id):
        """Warm the cache for the track after the one now playing."""
        try:
            from Astraea.misc import db

            q = db.get(chat_id) or []
            if len(q) > 1 and str(q[1].get("streamtype")) == "audio":
                if str(q[1].get("file", "")).startswith("vid_"):
                    self.prefetch(q[1].get("vidid"))
        except Exception:
            pass
