#
# Copyright (c) 2026 Team Aqua. All rights reserved.
#
# This file is proprietary. See the LICENSE file in the project root.

from pyrogram import filters

from strings import get_command
from Astraea import app
from Astraea.misc import SUDOERS
from smartcache import runtime as smartcache
from smartcache.settings import format_size, parse_channel_ref, parse_size

CACHE_COMMAND = get_command("CACHE_COMMAND")

USAGE = (
    "**Smart cache** (owner only)\n\n"
    "/cache status\n"
    "/cache on | off\n"
    "/cache limit tracks <number>   (at least 1)\n"
    "/cache limit size <size>   e.g. 500MB, 20GB (0 = no limit)\n"
    "/cache addchannel <id | @username | t.me link>\n"
    "/cache delchannel <channel id>   (stops new uploads there)\n"
    "/cache backup <channel id> | off\n"
    "/cache allow <source>   e.g. youtube\n"
    "/cache deny <source>\n"
    "/cache cleanup"
)


def _int(text):
    try:
        return int(text)
    except (TypeError, ValueError):
        return None


async def _channel(m, text):
    """Numeric channel id from an id, @username or t.me link (None if unusable)."""
    ref = parse_channel_ref(text)
    if ref is None:
        return None
    return await smartcache.resolve_channel(m.storage.client, ref)


@app.on_message(filters.command(CACHE_COMMAND) & SUDOERS)
async def cache_control(client, message):
    m = smartcache.get()
    if m is None:
        return await message.reply_text(
            "Smart cache is not running. Set CACHE_CHANNELS (private channels "
            "where the bot is admin) and restart the bot."
        )
    args = message.command[1:]
    cmd = args[0].lower() if args else "status"
    try:
        if cmd == "status":
            return await message.reply_text(await _status(m))
        if cmd in ("on", "off"):
            await m.settings.set("enabled", cmd == "on")
            return await message.reply_text(f"Smart cache {cmd}.")
        if cmd == "limit" and len(args) == 3:
            kind, raw = args[1].lower(), args[2]
            if kind == "tracks" and _int(raw) is not None and _int(raw) >= 1:
                await m.settings.set("max_tracks", _int(raw))
                return await message.reply_text(f"Track limit set to {raw}.")
            if kind == "size":
                n = parse_size(raw)
                if n < 0:
                    raise ValueError
                await m.settings.set("max_bytes", n)
                return await message.reply_text(f"Size limit set to {format_size(n) if n else 'no limit'}.")
        if cmd == "addchannel" and len(args) == 2:
            cid = await _channel(m, args[1])
            if cid is None:
                return await message.reply_text("I could not find that channel. Use its id, @username or t.me link.")
            try:
                await m.storage.check_channel(cid)
            except Exception as e:
                return await message.reply_text(
                    f"Cannot use that channel: {e}\nMake the bot an admin (post + delete messages) and try again."
                )
            await m.store.add_channel(cid, "owner")
            await m.store.enable_channel(cid, True)
            return await message.reply_text(f"Storage channel {cid} added.")
        if cmd == "delchannel" and len(args) == 2:
            ok = await m.store.enable_channel(await _channel(m, args[1]), False)
            return await message.reply_text(
                "Channel disabled for new uploads (existing tracks stay readable)."
                if ok else "That channel is not registered."
            )
        if cmd == "backup" and len(args) == 2:
            if args[1].lower() == "off":
                await m.settings.set("backup_channel", None)
                return await message.reply_text("Backup channel removed.")
            cid = await _channel(m, args[1])
            if cid is None:
                raise ValueError
            try:
                await m.storage.check_channel(cid)
            except Exception as e:
                return await message.reply_text(f"Cannot use that channel: {e}")
            await m.store.add_channel(cid, "backup")
            await m.settings.set("backup_channel", cid)
            return await message.reply_text(
                f"Backup channel set to {cid}. A track counts as backed up only after "
                "its copy is verified."
            )
        if cmd in ("allow", "deny") and len(args) == 2:
            cfg = await m.settings.get()
            src = set(cfg["allowed_sources"])
            (src.add if cmd == "allow" else src.discard)(args[1].strip().lower())
            await m.settings.set("allowed_sources", sorted(src))
            return await message.reply_text(
                "Sources allowed to be stored: " + (", ".join(sorted(src)) or "none")
            )
        if cmd == "cleanup":
            n = await m.cleanup(force=True)
            return await message.reply_text(f"Cleanup finished, {n} track(s) removed.")
    except ValueError:
        pass
    await message.reply_text(USAGE)


async def _status(m):
    s = await m.status()
    cfg = s["cfg"]
    lines = [
        "**Smart cache** — " + ("on" if cfg["enabled"] else "off"),
        f"Tracks: {s['tracks']} / {cfg['max_tracks'] or '∞'}",
        f"Size: {format_size(s['bytes'])} / {format_size(cfg['max_bytes']) if cfg['max_bytes'] else '∞'}",
        "Allowed sources: " + (", ".join(cfg["allowed_sources"]) or "none (nothing is stored)"),
        "States: " + (", ".join(f"{k} {v}" for k, v in sorted(s["by_status"].items())) or "empty"),
        "Backup channel: " + (str(cfg["backup_channel"]) if cfg["backup_channel"] else "none"),
        "",
        "**Channels**",
    ]
    for ch in s["channels"]:
        n, b = s["by_channel"].get(ch["_id"], (0, 0))
        state = ch.get("status", "ok") if ch.get("enabled", True) else "disabled"
        lines.append(f"{ch['_id']}  {state}  {n} tracks  {format_size(b)}")
    if not s["channels"]:
        lines.append("none")
    return "\n".join(lines)
