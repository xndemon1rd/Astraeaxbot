#
# Copyright (C) 2021-2022 by TeamYukki, <  >.
#
# This file is part of <  > project,
# and is released under the "GNU v3.0 License Agreement".
# Please see <  >
#
# All rights reserved.

import asyncio

from pyrogram import filters
from pyrogram.types import (InlineKeyboardButton,
                            InlineKeyboardMarkup, Message)
from Astraea.utils.ytsearch import VideosSearch

import config
from config import BANNED_USERS
from config.config import OWNER_ID
from strings import get_command, get_string
from Astraea import Telegram, YouTube, app
from Astraea.core import richtext
from Astraea.misc import SUDOERS
from Astraea.plugins.play.playlist import del_plist_msg
from Astraea.plugins.sudo.sudoers import sudoers_list
from Astraea.utils import bot_sys_stats, botapi
from Astraea.utils.database import (add_served_chat,
                                       add_served_user,
                                       blacklisted_chats,
                                       get_assistant, get_lang,
                                       get_served_chats,
                                       get_served_users,
                                       get_userss, is_on_off,
                                       is_served_private_chat)
from Astraea.utils.decorators.language import LanguageStart
from Astraea.utils.inline import (help_pannel, private_panel,
                                     start_pannel)

loop = asyncio.get_running_loop()


@app.on_message(
    filters.command(get_command("START_COMMAND"))
    & filters.private
    & ~filters.edited
    & ~BANNED_USERS
)
@LanguageStart
async def start_comm(client, message: Message, _):
    await add_served_user(message.from_user.id)
    if len(message.text.split()) > 1:
        name = message.text.split(None, 1)[1]
        if name[0:4] == "help":
            from strings import helpers

            cat = {
                "help_1": helpers.HELP_1,
                "help_2": helpers.HELP_2,
                "help_3": helpers.HELP_3,
                "help_4": helpers.HELP_4,
            }
            if name == "help_5":
                if message.from_user.id not in SUDOERS:
                    return await message.reply_text(
                        "𝗢𝗻𝗹𝘆 𝗳𝗼𝗿 𝗦𝘂𝗱𝗼 𝗨𝘀𝗲𝗿𝘀"
                    )
                return await message.reply_text(helpers.HELP_5)
            if name in cat:
                return await message.reply_text(cat[name])
            return await message.reply_text(
                richtext.help_index(app.username),
                parse_mode="html",
                disable_web_page_preview=True,
            )
        if name[0:4] == "song":
            return await message.reply_text(_["song_2"])
        if name[0:3] == "sta":
            m = await message.reply_text(
                "🔎 𝗙𝗲𝘁𝗰𝗵𝗶𝗻𝗴 𝘆𝗼𝘂𝗿 𝗽𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝘀𝘁𝗮𝘁𝘀.!"
            )
            stats = await get_userss(message.from_user.id)
            tot = len(stats)
            if not stats:
                await asyncio.sleep(1)
                return await m.edit(_["ustats_1"])

            def get_stats():
                msg = ""
                limit = 0
                results = {}
                for i in stats:
                    top_list = stats[i]["spot"]
                    results[str(i)] = top_list
                    list_arranged = dict(
                        sorted(
                            results.items(),
                            key=lambda item: item[1],
                            reverse=True,
                        )
                    )
                tota = 0
                videoid = None
                for vidid, count in list_arranged.items():
                    tota += count
                    if limit == 10:
                        continue
                    if limit == 0:
                        videoid = vidid
                    limit += 1
                    details = stats.get(vidid)
                    title = (details["title"][:35]).title()
                    if vidid == "telegram":
                        msg += f"🔗[Telegram Files and Audios](https://t.me/telegram) ** played {count} times**\n\n"
                    else:
                        msg += f"🔗 [{title}](https://www.youtube.com/watch?v={vidid}) ** played {count} times**\n\n"
                msg = _["ustats_2"].format(tot, tota, limit) + msg
                return videoid, msg

            try:
                videoid, msg = await loop.run_in_executor(
                    None, get_stats
                )
            except Exception as e:
                print(e)
                return
            thumbnail = await YouTube.thumbnail(videoid, True)
            await m.delete()
            await message.reply_photo(photo=thumbnail, caption=msg)
            return
        if name[0:3] == "sud":
            await sudoers_list(client=client, message=message, _=_)
            if await is_on_off(config.LOG):
                sender_id = message.from_user.id
                sender_name = message.from_user.first_name
                return await app.send_message(
                    config.LOG_GROUP_ID,
                    f"{message.from_user.mention} has just started bot to check <code>SUDOLIST</code>\n\n**USER ID:** {sender_id}\n**USER NAME:** {sender_name}",
                )
            return
        if name[0:3] == "lyr":
            query = (str(name)).replace("lyrics_", "", 1)
            lyrical = config.lyrical
            lyrics = lyrical.get(query)
            if lyrics:
                return await Telegram.send_split_text(message, lyrics)
            else:
                return await message.reply_text(
                    "𝗙𝗮𝗶𝗹𝗲𝗱 𝘁𝗼 𝗴𝗲𝘁 𝗹𝘆𝗿𝗶𝗰𝘀."
                )
        if name[0:3] == "del":
            await del_plist_msg(client=client, message=message, _=_)
        if name[0:3] == "inf":
            m = await message.reply_text("🔎 𝗙𝗲𝘁𝗰𝗵𝗶𝗻𝗴 𝗜𝗻𝗳𝗼!")
            query = (str(name)).replace("info_", "", 1)
            query = f"https://www.youtube.com/watch?v={query}"
            results = VideosSearch(query, limit=1)
            found = (await results.next())["result"]
            if not found:
                return await m.edit("𝗙𝗮𝗶𝗹𝗲𝗱 𝘁𝗼 𝗳𝗲𝘁𝗰𝗵 𝘃𝗶𝗱𝗲𝗼 𝗶𝗻𝗳𝗼𝗿𝗺𝗮𝘁𝗶𝗼𝗻.")
            for result in found:
                title = result["title"]
                duration = result["duration"]
                views = result["viewCount"]["short"]
                thumbnail = result["thumbnails"][0]["url"].split("?")[
                    0
                ]
                channellink = result["channel"]["link"]
                channel = result["channel"]["name"]
                link = result["link"]
                published = result["publishedTime"]
            searched_text = f"""
🔍__**𝗩𝗶𝗱𝗲𝗼 𝗧𝗿𝗮𝗰𝗸 𝗜𝗻𝗳𝗼𝗿𝗺𝗮𝘁𝗶𝗼𝗻**__

❇️**𝗧𝗶𝘁𝗹𝗲:** {title}

⏳**𝗗𝘂𝗿𝗮𝘁𝗶𝗼𝗻:** {duration} 𝗠𝗶𝗻𝘀
👀**𝗩𝗶𝗲𝘄𝘀:** `{views}`
⏰**𝗣𝘂𝗯𝗹𝗶𝘀𝗵𝗲𝗱 𝗧𝗶𝗺𝗲:** {published}
🎥**𝗖𝗵𝗮𝗻𝗻𝗲𝗹 𝗡𝗮𝗺𝗲:** {channel}
📎**𝗖𝗵𝗮𝗻𝗻𝗲𝗹 𝗟𝗶𝗻𝗸:** [𝗩𝗶𝘀𝗶𝘁 𝗙𝗿𝗼𝗺 𝗛𝗲𝗿𝗲]({channellink})
🔗**𝗩𝗶𝗱𝗲𝗼 𝗟𝗶𝗻𝗸:** [𝗟𝗶𝗻𝗸]({link})

⚡️ __𝗦𝗲𝗮𝗿𝗰𝗵𝗲𝗱 𝗣𝗼𝘄𝗲𝗿𝗲𝗱 𝗕𝘆 {config.MUSIC_BOT_NAME}__"""
            key = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            text="🎥 𝗪𝗮𝘁𝗰𝗵 ", url=f"{link}"
                        ),
                        InlineKeyboardButton(
                            text="🔄 𝗖𝗹𝗼𝘀𝗲", callback_data="close"
                        ),
                    ],
                ]
            )
            await m.delete()
            await app.send_photo(
                message.chat.id,
                photo=thumbnail,
                caption=searched_text,
                parse_mode="markdown",
                reply_markup=key,
            )
            if await is_on_off(config.LOG):
                sender_id = message.from_user.id
                sender_name = message.from_user.first_name
                return await app.send_message(
                    config.LOG_GROUP_ID,
                    f"{message.from_user.mention} has just started bot to check <code>VIDEO INFORMATION</code>\n\n**USER ID:** {sender_id}\n**USER NAME:** {sender_name}",
                )
    else:
        username = app.username
        rows = [
            [
                botapi.url_button(
                    "⌜ ᴋɪᴅɴᴀᴩ ᴍᴇ ⌟",
                    f"https://t.me/{username}?startgroup=true",
                    botapi.BLUE,
                ),
                botapi.url_button(
                    "⌜ ꜰᴇᴀᴛᴜʀᴇꜱ ⌟",
                    f"https://t.me/{username}?start=help",
                    botapi.RED,
                ),
            ]
        ]
        second = []
        if config.SUPPORT_GROUP:
            second.append(
                botapi.url_button(
                    "⌜ ꜱᴜᴩᴩᴏʀᴛ ⌟", config.SUPPORT_GROUP, botapi.RED
                )
            )
        if config.SUPPORT_CHANNEL:
            second.append(
                botapi.url_button(
                    "⌜ ᴄʜᴀɴɴᴇʟ ⌟", config.SUPPORT_CHANNEL, botapi.BLUE
                )
            )
        if second:
            rows.append(second)
        from Astraea.utils.levels import get_plays, level_for

        try:
            user_level = level_for(await get_plays(message.from_user.id))
        except Exception:
            user_level = 0
        text = richtext.dm_start_text(
            richtext.mention(
                message.from_user.id, message.from_user.first_name
            ),
            user_level,
        )
        sent = await botapi.send_styled(
            message.chat.id,
            text,
            rows,
            photo=config.START_IMG_URL or None,
            reply_to_message_id=message.message_id,
        )
        if not sent and config.START_IMG_URL:
            sent = await botapi.send_styled(
                message.chat.id,
                text,
                rows,
                reply_to_message_id=message.message_id,
            )
        if not sent:
            # Plain (uncoloured) buttons if the Bot API call failed.
            plain = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(b["text"], url=b["url"])
                        for b in r
                    ]
                    for r in rows
                ]
            )
            if config.START_IMG_URL:
                try:
                    await message.reply_photo(
                        photo=config.START_IMG_URL,
                        caption=text,
                        parse_mode="html",
                        reply_markup=plain,
                    )
                except Exception:
                    await message.reply_text(
                        text,
                        parse_mode="html",
                        disable_web_page_preview=True,
                        reply_markup=plain,
                    )
            else:
                await message.reply_text(
                    text,
                    parse_mode="html",
                    disable_web_page_preview=True,
                    reply_markup=plain,
                )
        if await is_on_off(config.LOG):
            sender_id = message.from_user.id
            sender_name = message.from_user.first_name
            return await app.send_message(
                config.LOG_GROUP_ID,
                f"{message.from_user.mention} has just started Bot.\n\n**USER ID:** {sender_id}\n**USER NAME:** {sender_name}",
            )


@app.on_message(
    filters.command(get_command("START_COMMAND"))
    & filters.group
    & ~filters.edited
    & ~BANNED_USERS
)
@LanguageStart
async def testbot(client, message: Message, _):
    return await message.reply_text(
        richtext.group_start_text(
            message.chat.title,
            config.MUSIC_BOT_NAME,
            richtext.group_links(
                app.username,
                config.SUPPORT_GROUP,
                config.SUPPORT_CHANNEL,
            ),
        ),
        parse_mode="html",
        disable_web_page_preview=True,
    )


welcome_group = 2


@app.on_message(filters.new_chat_members, group=welcome_group)
async def welcome(client, message: Message):
    chat_id = message.chat.id
    if config.PRIVATE_BOT_MODE == str(True):
        if not await is_served_private_chat(message.chat.id):
            await message.reply_text(
                "**𝗣𝗿𝗶𝘃𝗮𝘁𝗲 𝗠𝘂𝘀𝗶𝗰 𝗕𝗼𝘁**\n\n𝗢𝗻𝗹𝘆 𝗳𝗼𝗿 𝗮𝘂𝘁𝗵𝗼𝗿𝗶𝘇𝗲𝗱 𝗰𝗵𝗮𝘁𝘀 𝗳𝗿𝗼𝗺 𝘁𝗵𝗲 𝗼𝘄𝗻𝗲𝗿. 𝗔𝘀𝗸 𝗺𝘆 𝗼𝘄𝗻𝗲𝗿 𝘁𝗼 𝗮𝗹𝗹𝗼𝘄 𝘆𝗼𝘂𝗿 𝗰𝗵𝗮𝘁 𝗳𝗶𝗿𝘀𝘁."
            )
            return await app.leave_chat(message.chat.id)
    else:
        await add_served_chat(chat_id)
    for member in message.new_chat_members:
        try:
            language = await get_lang(message.chat.id)
            _ = get_string(language)
            if member.id == app.id:
                chat_type = message.chat.type
                if chat_type != "supergroup":
                    await message.reply_text(_["start_6"])
                    return await app.leave_chat(message.chat.id)
                if chat_id in await blacklisted_chats():
                    await message.reply_text(
                        _["start_7"].format(
                            f"https://t.me/{app.username}?start=sudolist"
                        )
                    )
                    return await app.leave_chat(chat_id)
                userbot = await get_assistant(message.chat.id)
                await message.reply_text(
                    richtext.welcome_text(
                        config.MUSIC_BOT_NAME,
                        userbot.username,
                        userbot.id,
                        richtext.group_links(
                            app.username,
                            config.SUPPORT_GROUP,
                            config.SUPPORT_CHANNEL,
                        ),
                    ),
                    parse_mode="html",
                    disable_web_page_preview=True,
                )
            if member.id in config.OWNER_ID:
                return await message.reply_text(
                    richtext.owner_joined_text(
                        config.MUSIC_BOT_NAME,
                        richtext.mention(member.id, member.first_name),
                    ),
                    parse_mode="html",
                )
            if member.id in SUDOERS:
                return await message.reply_text(
                    richtext.owner_joined_text(
                        config.MUSIC_BOT_NAME,
                        richtext.mention(member.id, member.first_name),
                        sudo=True,
                    ),
                    parse_mode="html",
                )
            return
        except:
            return
