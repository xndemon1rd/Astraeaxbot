# Astraea branding

The package directory and user-facing naming has been changed to Astraea. Repository workflow documentation was removed and the visible repository button was removed from the start interface.

The project is now under a proprietary all-rights-reserved license held by Team Aqua (see LICENSE); the previous license text and upstream file headers were replaced with the permission of the upstream team owner. Python source files remain in this archive because this is a source-based Python bot; deleting them would prevent it from running.

## Fix pass (compact start layout)
- requirements.txt: removed the invalid `git+` line, relaxed pyyaml pin.
- core/git.py: upstream sync is skipped when UPSTREAM_REPO is empty (no more startup crash).
- Start screen: Settings button now opens Settings; Channel/Group buttons only appear when links exist.
- Support links default to https://t.me/ASTRIXBOTSUPPORT and https://t.me/AstrixVeyra even if the env vars are blank.
- Hardcoded user-facing text and strings/helpers.py use the same bold "rich" Unicode style as en.yml.
- plugins/tools/lyrics.py: lyricsgenius is imported defensively (typing.Self shim for Python 3.10; /lyrics is disabled instead of crashing the bot if the import still fails).
- Thumbnail fonts switched to Inter (SIL OFL, see assets/Inter-LICENSE.txt); the old Raleway/Poppins files were removed.
- Start/group/welcome buttons follow the reference layout: wide Kidnap Me, then Developer + Support (green), then wide Help & Commands. Developer button is set with DEVELOPER_NAME / DEVELOPER_LINK.
- YouTube "Sign in to confirm you're not a bot": cookies are now read from cookies.txt, YT_COOKIES_FILE, YT_COOKIES_B64 or YT_COOKIES_URL (see sample.env).
- Backup audio: if the YouTube download fails, platforms/Fallback.py asks the API in FALLBACK_API_URL (Spotify, when configured, only cleans up the search text). See sample.env.
- YouTube PO token: set YT_PO_TOKEN and YT_VISITOR_DATA (optionally YT_PO_CLIENT); passed to every yt-dlp call via ytopts.py.
- Aqua PO-token generator: the bgutil provider (Node 22 server on 127.0.0.1:4416, started by `start`, built in the Dockerfile) creates YouTube PO tokens automatically; ytopts.py passes it to yt-dlp whenever it is running. Manual YT_PO_TOKEN still works.
