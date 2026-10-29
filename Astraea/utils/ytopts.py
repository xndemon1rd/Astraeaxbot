"""Shared yt-dlp options.

Current YouTube needs yt-dlp to run a JavaScript runtime (deno or node) with
the ``yt-dlp-ejs`` solver, and some servers also need cookies.  Everything that
talks to yt-dlp merges these options so it is configured in one place.
"""

import base64
import functools
import logging
import os
import socket
import urllib.parse
import urllib.request

log = logging.getLogger("Astraea.ytopts")

_RUNTIME_COOKIES = "/tmp/astraea_yt_cookies.txt"

_COOKIE_CANDIDATES = (
    os.getenv("YT_COOKIES_FILE") or "",
    "cookies.txt",
    "/app/cookies.txt",
)


def _looks_like_netscape(text):
    return "\t" in text and ("youtube.com" in text or "google.com" in text)


def _cookies_from_env():
    """Write YouTube cookies given via env vars to a file and return its path.

    COOKIE_DATA_B64 base64 of the Netscape cookies.txt (works everywhere)
    YT_COOKIES_B64  same as COOKIE_DATA_B64 (older name, still works)
    YT_COOKIES_URL  private/raw link to the cookies.txt (e.g. a paste)
    YT_COOKIES      the cookies.txt text itself (tabs must survive)
    """
    text = None
    b64 = "".join(
        (os.getenv("COOKIE_DATA_B64") or os.getenv("YT_COOKIES_B64") or "").split()
    )
    b64 += "=" * (-len(b64) % 4)  # tolerate pasted values with lost padding
    url = (os.getenv("YT_COOKIES_URL") or "").strip()
    raw = os.getenv("YT_COOKIES") or ""
    try:
        if b64.strip("="):
            text = base64.b64decode(b64).decode("utf-8", "ignore")
        elif url:
            with urllib.request.urlopen(url, timeout=20) as r:
                text = r.read().decode("utf-8", "ignore")
        elif raw.strip():
            text = raw.replace("\\n", "\n").replace("\\t", "\t")
    except Exception as e:
        log.warning("Could not load YouTube cookies from env: %s", e)
        return None
    if not text:
        return None
    if not _looks_like_netscape(text):
        log.warning(
            "YouTube cookies from env do not look like a Netscape cookies.txt"
        )
        return None
    if not text.lstrip().startswith("# Netscape"):
        text = "# Netscape HTTP Cookie File\n" + text
    with open(_RUNTIME_COOKIES, "w", encoding="utf-8") as f:
        f.write(text)
    return _RUNTIME_COOKIES


@functools.lru_cache(maxsize=1)
def cookie_file():
    for path in _COOKIE_CANDIDATES:
        if path and os.path.isfile(path):
            log.info("Using YouTube cookies from %s", path)
            return path
    path = _cookies_from_env()
    if path:
        log.info("Using YouTube cookies from environment")
        return path
    log.warning(
        "No YouTube cookies configured. YouTube blocks many server IPs "
        "('Sign in to confirm you're not a bot'); set COOKIE_DATA_B64, "
        "YT_COOKIES_URL or add a cookies.txt."
    )
    return None


def _bgutil_base_url():
    """URL of the local PO-token generator if it is running, else None."""
    if (os.getenv("BGUTIL_DISABLED") or "").lower() == "true":
        return None
    url = (os.getenv("BGUTIL_BASE_URL") or "http://127.0.0.1:4416").strip()
    try:
        u = urllib.parse.urlparse(url)
        with socket.create_connection(
            (u.hostname, u.port or 80), timeout=0.3
        ):
            return url
    except Exception:
        return None


def _youtube_extractor_args():
    """YouTube PO token / visitor data from the environment.

    YT_PO_TOKEN      the PO token. Either the bare token (it is used for
                     YT_PO_CLIENT.gvs) or already in yt-dlp form
                     ``mweb.gvs+TOKEN``; several can be comma separated.
    YT_PO_CLIENT     client the bare token belongs to (default ``mweb``).
    YT_VISITOR_DATA  the visitor data the token was generated with.
    """
    token = (os.getenv("YT_PO_TOKEN") or "").strip()
    visitor = (os.getenv("YT_VISITOR_DATA") or "").strip()
    if not token and not visitor:
        return {}
    client = (os.getenv("YT_PO_CLIENT") or "mweb").strip()
    args = {}
    if token:
        tokens = []
        for t in token.split(","):
            t = t.strip()
            if not t:
                continue
            tokens.append(t if "+" in t else f"{client}.gvs+{t}")
        args["po_token"] = tokens
        # make sure the client the token was made for is actually used
        args["player_client"] = ["default", client]
    if visitor:
        args["visitor_data"] = [visitor]
    return args


def common_opts():
    opts = {
        "js_runtimes": {"deno": {}, "node": {}},
        "remote_components": ["ejs:github"],
    }
    cookies = cookie_file()
    if cookies:
        opts["cookiefile"] = cookies
    extractor_args = {}
    yt_args = _youtube_extractor_args()
    if yt_args:
        extractor_args["youtube"] = yt_args
    pot = _bgutil_base_url()
    if pot:
        extractor_args["youtubepot-bgutilhttp"] = {"base_url": [pot]}
    if extractor_args:
        opts["extractor_args"] = extractor_args
    return opts


def cli_args():
    """Extra arguments for yt-dlp subprocess calls."""
    args = ["--js-runtimes", "deno", "--js-runtimes", "node"]
    cookies = cookie_file()
    if cookies:
        args += ["--cookies", cookies]
    yt_args = _youtube_extractor_args()
    if yt_args:
        joined = ";".join(f"{k}={','.join(v)}" for k, v in yt_args.items())
        args += ["--extractor-args", f"youtube:{joined}"]
    pot = _bgutil_base_url()
    if pot:
        args += ["--extractor-args", f"youtubepot-bgutilhttp:base_url={pot}"]
    return args
