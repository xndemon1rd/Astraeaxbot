# Astraea branding

The package directory and user-facing naming has been changed to Astraea. Repository workflow documentation was removed and the visible repository button was removed from the start interface.

The project is now under a proprietary all-rights-reserved license held by Team Aqua (see LICENSE); the previous license text and upstream file headers were replaced with the permission of the upstream team owner. Python source files remain in this archive because this is a source-based Python bot; deleting them would prevent it from running.

## Fix pass (compact start layout)
- requirements.txt: removed the invalid `git+` line, relaxed pyyaml pin.
- core/git.py: upstream sync is skipped when UPSTREAM_REPO is empty (no more startup crash).
- Start screen: Settings button now opens Settings; Channel/Group buttons only appear when links exist.
- Support links default to https://t.me/+ulDZVDjgyMBlMjQ1 and https://t.me/AstrixVeyra even if the env vars are blank.
- Hardcoded user-facing text and strings/helpers.py use the same bold "rich" Unicode style as en.yml.
- plugins/tools/lyrics.py: lyricsgenius is imported defensively (typing.Self shim for Python 3.10; /lyrics is disabled instead of crashing the bot if the import still fails).
- Thumbnail fonts switched to Inter (SIL OFL, see assets/Inter-LICENSE.txt); the old Raleway/Poppins files were removed.
- Start/group/welcome buttons follow the reference layout: wide Kidnap Me, then Developer + Support (green), then wide Help & Commands. Developer button is set with DEVELOPER_NAME / DEVELOPER_LINK.
- YouTube "Sign in to confirm you're not a bot": cookies are now read from cookies.txt, YT_COOKIES_FILE, COOKIE_DATA_B64 (or the older YT_COOKIES_B64) or YT_COOKIES_URL (see sample.env).
- Backup audio: if the YouTube download fails, platforms/Fallback.py asks the API in FALLBACK_API_URL (Spotify, when configured, only cleans up the search text). See sample.env.
- YouTube PO token: set YT_PO_TOKEN and YT_VISITOR_DATA (optionally YT_PO_CLIENT); passed to every yt-dlp call via ytopts.py.
- Aqua PO-token generator: the bgutil provider (Node 22 server on 127.0.0.1:4416, started by `start`, built in the Dockerfile) creates YouTube PO tokens automatically; ytopts.py passes it to yt-dlp whenever it is running. Manual YT_PO_TOKEN still works.

## Button colours (red and blue only)
- `Astraea/core/button_style.py` holds the colour rules in one place; the Pyrogram patch (normal `InlineKeyboardButton`s) and `utils/botapi.py` (start / help messages) both use it.
- Red: Close and destructive buttons (close, delete, cancel, stop-downloading). Blue: everything else, including player controls and Support. There is no green; `style="success"` is treated as blue.
- Matching is by exact callback name or whole word, so text like "Recommend" or "Bank" is no longer caught by accident.
- An explicit `style="primary" | "danger"` on a button still wins. `BUTTON_COLORS=False` turns all colours off.

## Rich Messages (Bot API 10.1 `sendRichMessage`)
- `utils/botapi.py` `deliver()` now tries a Rich Message first: image + text + red/blue buttons in ONE message, with no 1024-character caption limit (same idea as ShizuMusic's `rich_ui.py`). Used by the DM / group start, welcome and help screens.
- Fallback order: rich message -> `sendPhoto` with caption -> `sendMessage` -> plain Pyrogram. If the image cannot be fetched the rich message is retried without it; if Telegram says the method does not exist, rich sending switches itself off until restart.
- `RICH_MESSAGES=False` in the environment turns it off. Rich messages carry their buttons INSIDE the bubble: `botapi.rows_to_rich()` turns the button rows into `<tg-button-row>` / `<tg-button type="url"|"callback_data" ...>` (no `reply_markup`), like ShizuMusic. `botapi.delete_pressed()` removes the pressed message through the Bot API when Pyrogram cannot parse it (used by help/home/close).
- `plugins/bot/help.py`: the help / home callbacks no longer depend on Pyrogram parsing the pressed message (Pyrogram 1.4.16 may not understand rich messages); the chat id falls back to the user id in private chats.

## Play card (text-only, Aqua-style layout)
- `Astraea/utils/card.py` builds the "now playing" caption from the track at the head of the queue (`db[chat_id][0]`); every place that sends the card (`core/call.py`, `utils/stream/stream.py`, `/skip`, skip callback) calls `card_caption(_, chat_id)`.
- Layout: Name / Duration / Artist / PLAYER (clickable mention), then tappable `/pause /resume /skip /stop /loop /queue`, then `/close` and `/autoplay` with the current ON/OFF state. No inline keyboard.
- Artist = YouTube channel/uploader name (looked up once and cached in the queue entry; "Unknown" for Telegram files / URLs). Queue entries now store `by_id` so PLAYER links to the user.
- Autoplay (`utils/autoplay.py`, `plugins/admins/autoplay.py`): `/autoplay` toggles (or `/autoplay on|off`), saved per chat. When the queue runs out (track ended, `/skip`) a random song is queued; max 6 refills / 2 min per chat as a loop guard.
