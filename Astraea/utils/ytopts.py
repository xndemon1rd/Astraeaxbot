"""Shared yt-dlp options.

Current YouTube needs yt-dlp to run a JavaScript runtime (deno or node) with
the ``yt-dlp-ejs`` solver, and some servers also need cookies.  Everything that
talks to yt-dlp merges these options so it is configured in one place.
"""

import os

_COOKIE_CANDIDATES = (
    os.getenv("YT_COOKIES_FILE") or "",
    "cookies.txt",
    "/app/cookies.txt",
)


def cookie_file():
    for path in _COOKIE_CANDIDATES:
        if path and os.path.isfile(path):
            return path
    return None


def common_opts():
    opts = {
        "js_runtimes": {"deno": {}, "node": {}},
        "remote_components": ["ejs:github"],
    }
    cookies = cookie_file()
    if cookies:
        opts["cookiefile"] = cookies
    return opts


def cli_args():
    """Extra arguments for yt-dlp subprocess calls."""
    args = ["--js-runtimes", "deno", "--js-runtimes", "node"]
    cookies = cookie_file()
    if cookies:
        args += ["--cookies", cookies]
    return args
