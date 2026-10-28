#
# Copyright (C) 2021-2022 by TeamYukki, <  >.
#
# This file is part of <  > project,
# and is released under the "GNU v3.0 License Agreement".
# Please see <  >
#
# All rights reserved.

import asyncio
import speedtest
from pyrogram import filters
from strings import get_command
from Astraea import app
from Astraea.misc import SUDOERS

# Commands
SPEEDTEST_COMMAND = get_command("SPEEDTEST_COMMAND")


def testspeed(m):
    try:
        test = speedtest.Speedtest()
        test.get_best_server()
        m = m.edit("𝗥𝘂𝗻𝗻𝗶𝗻𝗴 𝗗𝗼𝘄𝗻𝗹𝗼𝗮𝗱 𝗦𝗽𝗲𝗲𝗱𝗧𝗲𝘀𝘁")
        test.download()
        m = m.edit("𝗥𝘂𝗻𝗻𝗶𝗻𝗴 𝗨𝗽𝗹𝗼𝗮𝗱 𝗦𝗽𝗲𝗲𝗱𝗧𝗲𝘀𝘁")
        test.upload()
        test.results.share()
        result = test.results.dict()
        m = m.edit("𝗦𝗵𝗮𝗿𝗶𝗻𝗴 𝗦𝗽𝗲𝗲𝗱𝗧𝗲𝘀𝘁 𝗥𝗲𝘀𝘂𝗹𝘁𝘀")
    except Exception as e:
        return m.edit(e)
    return result


@app.on_message(filters.command(SPEEDTEST_COMMAND) & SUDOERS)
async def speedtest_function(client, message):
    m = await message.reply_text("𝗥𝘂𝗻𝗻𝗶𝗻𝗴 𝗦𝗽𝗲𝗲𝗱 𝘁𝗲𝘀𝘁")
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
