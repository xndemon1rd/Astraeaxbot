# Rich-text (HTML) message builders in the boxed small-caps style.

import html

_SMALL = "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀsᴛᴜᴠᴡxʏᴢ"
_SC = str.maketrans("abcdefghijklmnopqrstuvwxyz", _SMALL)

TOP = "┌──────────────────◆"
BOTTOM = "└──────────────────◆"


def sc(text) -> str:
    """Lower-case text converted to small caps."""
    return str(text).lower().translate(_SC)


def esc(text) -> str:
    return html.escape(str(text))


def mention(user_id, name) -> str:
    return f'<a href="tg://user?id={user_id}">{esc(name)}</a>'


def row(label, value, arrow="➥") -> str:
    return f"<b>├ {arrow} {sc(label)} :</b> {value}"


def box(rows) -> str:
    return "\n".join([f"<b>{TOP}</b>", *rows, f"<b>{BOTTOM}</b>"])


def link(label, url) -> str:
    return f'<a href="{html.escape(str(url), quote=True)}">{label}</a>'


def links_line(items, sep="  •  "):
    """[(label, url), ...] -> clickable links inside the text.

    Items without a url are skipped, so unset config links just disappear."""
    return sep.join(link(label, url) for label, url in items if url)


def links_block(rows, sep="  •  "):
    """Rows of (label, url) items -> one text line per non-empty row."""
    lines = (links_line(r, sep) for r in rows)
    return "\n".join(x for x in lines if x)


def start_text(user, bot_name, uptime, disk, cpu, ram, users, chats, owner, links=None):
    platforms = box(
        [
            f"<b>├ ◆ {sc('supporting platforms')} :</b> {sc('youtube, spotify,')}",
            f"<b>├ ◆</b> {sc('resso, applemusic, soundcloud etc.')}",
        ]
    )
    stats = box(
        [
            row("uptime", uptime),
            row("server storage", disk),
            row("cpu load", cpu),
            row("ram consumption", ram),
            row("users", users),
            row("chats", chats),
        ]
    )
    return (
        f"<b>{sc('hello')}</b> {user},\n\n"
        f"<b>{sc('it' + chr(39) + 's me')}</b> <b>{esc(bot_name)}</b> !\n\n"
        f"{platforms}\n\n{stats}\n\n"
        f"<b>✦ {sc('developer')} ➜</b> {owner}"
        + (f"\n\n{links}" if links else "")
    )


def group_start_text(chat_title, bot_name, links=None):
    return (
        f"<b>{sc('thanks for having me in')}</b> {esc(chat_title)}\n\n"
        + box(
            [
                row("bot", f"<b>{esc(bot_name)}</b> " + sc("is alive")),
                row("support", sc("check our support group and channel")),
            ]
        )
        + (f"\n\n{links}" if links else "")
    )


def welcome_text(bot_name, assistant_username, assistant_id, links=None):
    return (
        f"<b>{sc('welcome to')}</b> <b>{esc(bot_name)}</b>\n\n"
        + box(
            [
                row("admin permission", sc("not needed (until asked for)")),
                row("assistant username", f"@{esc(assistant_username)}"),
                row("assistant id", f"<code>{assistant_id}</code>"),
            ]
        )
        + (f"\n\n{links}" if links else "")
    )


def owner_joined_text(bot_name, user_mention, sudo=False):
    role = "sudo user" if sudo else "owner"
    return (
        f"<b>» {esc(bot_name)}'s {sc(role)}</b> {user_mention} "
        f"{sc('has just joined your chat.')}"
    )


def ping_text(bot_name, ping, uptime, disk, cpu, ram, pytgping):
    return (
        f"<b>» {esc(bot_name)}</b> {sc('is working good')}\n\n"
        + box(
            [
                row("ping", f"<code>{ping}</code> ms"),
                row("uptime", uptime),
                row("storage", disk),
                row("cpu load", cpu),
                row("ram", ram),
                row("pytgcalls ping", f"<code>{pytgping}</code> ms"),
            ]
        )
    )


def assistant_started_text(name, user_id, username):
    return box(
        [
            f"<b>├ ➥ » {sc('assistant started')} :</b> {mention(user_id, name)}",
            row("id", f"<code>{user_id}</code>"),
            row("username", f"@{esc(username)}" if username else "None"),
        ]
    )


def group_links(bot_username, support_group=None, support_channel=None):
    parts = [
        link("⌜ ꜰᴇᴀᴛᴜʀᴇꜱ ⌟", f"https://t.me/{bot_username}?start=help"),
    ]
    if support_group:
        parts.append(link("📨 sᴜᴘᴘᴏʀᴛ", support_group))
    if support_channel:
        parts.append(link("📢 ᴄʜᴀɴɴᴇʟ", support_channel))
    return "  •  ".join(parts)


def help_index(bot_username):
    cats = [
        ("ᴀᴅᴍɪɴ ᴄᴏᴍᴍᴀɴᴅs", "help_1"),
        ("ᴘʟᴀʏ ᴄᴏᴍᴍᴀɴᴅs", "help_2"),
        ("ʙᴏᴛ ᴄᴏᴍᴍᴀɴᴅs", "help_3"),
        ("ᴇxᴛʀᴀ ᴄᴏᴍᴍᴀɴᴅs", "help_4"),
        ("sᴜᴅᴏ ᴜsᴇʀ ᴄᴏᴍᴍᴀɴᴅs", "help_5"),
    ]
    rows = [
        row(label, link("ᴏᴘᴇɴ", f"https://t.me/{bot_username}?start={key}"), "➥")
        for label, key in cats
    ]
    return (
        f"<b>{sc('tap a category for more information')}</b>\n\n"
        + box(rows)
    )


def dm_start_text(first_name, level, links=None):
    return (
        "✦ <b>𝐀𝐒𝐓𝐑𝐀𝐄𝐀 𝐒𝐘𝐒𝐓𝐄𝐌</b> ✦\n"
        "◈ <b>𝐒𝐘𝐒𝐓𝐄𝐌 𝐎𝐍𝐋𝐈𝐍𝐄</b> ◈\n\n"
        "Welcome back.\n\n"
        f"◈ <b>𝐏𝐋𝐀𝐘𝐄𝐑</b> : {first_name}\n"
        f"◈ <b>𝐋𝐄𝐕𝐄𝐋</b> : {level}\n"
        "◈ <b>𝐒𝐓𝐀𝐓𝐔𝐒</b> : Alive\n\n"
        "⚡ Your music universe awaits.\n"
        "Use /play to begin your journey.\n\n"
        "✦ <b>𝐘𝐎𝐔𝐑 𝐌𝐔𝐒𝐈𝐂. 𝐘𝐎𝐔𝐑 𝐔𝐍𝐈𝐕𝐄𝐑𝐒𝐄.</b> ✦"
        + (f"\n\n{links}" if links else "")
    )
