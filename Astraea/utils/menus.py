"""Start screen and help menu (photo + category grid + footer row)."""

import html
import re

import config
from Astraea import app
from Astraea.core import richtext
from Astraea.utils import botapi
from Astraea.utils.levels import get_plays, level_for

sc = richtext.sc

HOME_CB = "hm:home"
HELP_CB = "hm:help"

CATEGORIES = [
    ("ᴀᴅᴍɪɴ", "hb1"),
    ("ᴘʟᴀʏ", "hb2"),
    ("ʙᴏᴛ", "hb3"),
    ("ᴇxᴛʀᴀ", "hb4"),
    ("sᴜᴅᴏ", "hb5"),
]


def help_photo():
    return getattr(config, "HELP_IMG_URL", None) or config.START_IMG_URL or None


def help_to_html(text):
    """helpers.HELP_* use **bold** and <u>; turn them into safe HTML."""
    t = html.escape(text, quote=False)
    t = t.replace("&lt;u&gt;", "<u>").replace("&lt;/u&gt;", "</u>")
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t, flags=re.S)


def _footer(left_text, left_cb, right_text, right_cb):
    return [
        # style=None -> auto: "close" turns red, back / menu stay blue
        botapi.callback_button(left_text, left_cb),
        botapi.callback_button(right_text, right_cb),
    ]


def help_menu_rows():
    buttons = [
        botapi.callback_button(label, f"help_callback {key}")
        for label, key in CATEGORIES
    ]
    rows = [buttons[i : i + 3] for i in range(0, len(buttons), 3)]
    rows.append(_footer("⊙ ʙᴀᴄᴋ ⊙", HOME_CB, "⊙ ᴄʟᴏsᴇ ⊙", "close"))
    return rows


def help_page_rows():
    return [_footer("⊙ ʙᴀᴄᴋ ⊙", HELP_CB, "⊙ ᴍᴇɴᴜ ⊙", HOME_CB)]


def help_menu_text():
    lines = [f"<b>{sc('choose the category for which you wanna get help.')}</b>"]
    if config.SUPPORT_GROUP:
        lines.append(
            f"<b>{sc('ask your doubts at')}</b> "
            + richtext.link(f"<b>{sc('support chat')}</b>", config.SUPPORT_GROUP)
        )
    lines.append("")
    lines.append(f"<b>{sc('all commands can be used with')} : /</b>")
    return "\n".join(lines)


async def send_help_menu(chat_id, reply_to=None):
    return await botapi.deliver(
        chat_id,
        help_menu_text(),
        help_menu_rows(),
        photo=help_photo(),
        reply_to=reply_to,
    )


async def send_help_page(chat_id, text):
    return await botapi.deliver(
        chat_id, help_to_html(text), help_page_rows()
    )


def link_rows(dm=False):
    """Start-message buttons, attached under the text (reference layout):

        [        ⌜ kidnap me ⌟        ]
        [ developer ✔ ][ ❄ support ❄ ]
        [    help & commands ❓       ]

    In a private chat the help button opens the help menu in place; in groups
    it deep-links to the bot's DM.
    """
    username = app.username
    rows = [
        [
            botapi.url_button(
                "⌜ ᴋɪᴅɴᴀᴩ ᴍᴇ ⌟",
                f"https://t.me/{username}?startgroup=true",
                botapi.BLUE,
            )
        ]
    ]
    second = []
    dev_link = getattr(config, "DEVELOPER_LINK", None) or config.SUPPORT_CHANNEL
    if dev_link:
        second.append(
            botapi.url_button(
                f"{sc(getattr(config, 'DEVELOPER_NAME', 'Team Aqua'))} ✔",
                dev_link,
                botapi.BLUE,
            )
        )
    if config.SUPPORT_GROUP:
        second.append(
            botapi.url_button(
                "❄ ꜱᴜᴩᴩᴏʀᴛ ❄", config.SUPPORT_GROUP, botapi.BLUE
            )
        )
    if second:
        rows.append(second)
    help_label = "ʜᴇʟᴘ & ᴄᴏᴍᴍᴀɴᴅꜱ ❓"
    if dm:
        rows.append([botapi.callback_button(help_label, HELP_CB, botapi.BLUE)])
    else:
        rows.append(
            [
                botapi.url_button(
                    help_label,
                    f"https://t.me/{username}?start=help",
                    botapi.BLUE,
                )
            ]
        )
    return rows


async def send_home(chat_id, user_id, first_name, reply_to=None):
    rows = link_rows(dm=True)
    try:
        level = level_for(await get_plays(user_id))
    except Exception:
        level = 0
    text = richtext.dm_start_text(richtext.mention(user_id, first_name), level)
    return await botapi.deliver(
        chat_id,
        text,
        rows,
        photo=config.START_IMG_URL or None,
        reply_to=reply_to,
    )


async def send_group_start(chat_id, chat_title, reply_to=None):
    text = richtext.group_start_text(chat_title, config.MUSIC_BOT_NAME)
    return await botapi.deliver(
        chat_id, text, link_rows(), reply_to=reply_to
    )


async def send_group_welcome(chat_id, assistant_username, assistant_id, reply_to=None):
    text = richtext.welcome_text(
        config.MUSIC_BOT_NAME, assistant_username, assistant_id
    )
    return await botapi.deliver(
        chat_id, text, link_rows(), reply_to=reply_to
    )
