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


def start_text(user, bot_name, uptime, disk, cpu, ram, users, chats, owner):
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
    )


def group_start_text(chat_title, bot_name):
    return (
        f"<b>{sc('thanks for having me in')}</b> {esc(chat_title)}\n\n"
        + box(
            [
                row("bot", f"<b>{esc(bot_name)}</b> " + sc("is alive")),
                row("support", sc("check our support group and channel")),
            ]
        )
    )


def welcome_text(bot_name, assistant_username, assistant_id):
    return (
        f"<b>{sc('welcome to')}</b> <b>{esc(bot_name)}</b>\n\n"
        + box(
            [
                row("admin permission", sc("not needed (until asked for)")),
                row("assistant username", f"@{esc(assistant_username)}"),
                row("assistant id", f"<code>{assistant_id}</code>"),
            ]
        )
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
