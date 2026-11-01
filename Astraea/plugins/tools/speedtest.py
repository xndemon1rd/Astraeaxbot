#
# Copyright (c) 2026 Team Aqua. All rights reserved.
#
# This file is proprietary. See the LICENSE file in the project root.

import asyncio
import speedtest
from pyrogram import filters
from strings import get_command
from Astraea import app
from Astraea.misc import SUDOERS
from strings.rich import say as _say

# Commands
SPEEDTEST_COMMAND = get_command("SPEEDTEST_COMMAND")


def testspeed(m):
    try:
        test = speedtest.Speedtest()
        test.get_best_server()
        m = m.edit(_say("𝗥𝘂𝗻𝗻𝗶𝗻𝗴 𝗗𝗼𝘄𝗻𝗹𝗼𝗮𝗱 𝗦𝗽𝗲𝗲𝗱𝗧𝗲𝘀𝘁", "SPEEDTEST"))
        test.download()
        m = m.edit(_say("𝗥𝘂𝗻𝗻𝗶𝗻𝗴 𝗨𝗽𝗹𝗼𝗮𝗱 𝗦𝗽𝗲𝗲𝗱𝗧𝗲𝘀𝘁", "SPEEDTEST"))
        test.upload()
        test.results.share()
        result = test.results.dict()
        m = m.edit(_say("𝗦𝗵𝗮𝗿𝗶𝗻𝗴 𝗦𝗽𝗲𝗲𝗱𝗧𝗲𝘀𝘁 𝗥𝗲𝘀𝘂𝗹𝘁𝘀", "SPEEDTEST"))
    except Exception as e:
        return m.edit(e)
    return result


@app.on_message(filters.command(SPEEDTEST_COMMAND) & SUDOERS)
async def speedtest_function(client, message):
    m = await message.reply_text(_say("𝗥𝘂𝗻𝗻𝗶𝗻𝗴 𝗦𝗽𝗲𝗲𝗱 𝘁𝗲𝘀𝘁", "SPEEDTEST"))
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(None, testspeed, m)
    output = f"""**Speedtest Results**
    
<u>**Client:**</u>
**__ISP:__** {result['client']['isp']}
**__Country:__** {result['client']['country']}
  
<u>**Server:**</u>
**__Name:__** {result['server']['name']}
**__Country:__** {result['server']['country']}, {result['server']['cc']}
**__Sponsor:__** {result['server']['sponsor']}
**__Latency:__** {result['server']['latency']}  
**__Ping:__** {result['ping']}"""
    msg = await app.send_photo(
        chat_id=message.chat.id, 
        photo=result["share"], 
        caption=output
    )
    await m.delete()
