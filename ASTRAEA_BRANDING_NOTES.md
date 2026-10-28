# Astraea branding

The package directory and user-facing Yukki naming have been changed to Astraea. Repository workflow documentation was removed and the visible repository button was removed from the start interface.

The upstream LICENSE and copyright attribution are retained as required. Python source files remain in this archive because this is a source-based Python bot; deleting them would prevent it from running. This archive is not a compiled or tamper-proof binary.

## Fix pass (compact start layout)
- requirements.txt: removed the invalid `git+` line, relaxed pyyaml pin.
- core/git.py: upstream sync is skipped when UPSTREAM_REPO is empty (no more startup crash).
- Start screen: Settings button now opens Settings; Channel/Group buttons only appear when links exist.
- Support links default to https://t.me/ASTRIXBOTSUPPORT and https://t.me/AstrixVeyra even if the env vars are blank.
- Hardcoded user-facing text and strings/helpers.py use the same bold "rich" Unicode style as en.yml.
