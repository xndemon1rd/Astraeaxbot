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
