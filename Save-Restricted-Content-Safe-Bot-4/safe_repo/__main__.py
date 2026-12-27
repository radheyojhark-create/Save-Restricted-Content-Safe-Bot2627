#safe_repo

import asyncio
import importlib
from datetime import datetime, timedelta, timezone
import pyrogram.utils
from pyrogram import idle
from safe_repo.modules import ALL_MODULES
from safe_repo import restrict_bot, send_daily_issue_summary
from aiojobs import create_scheduler
pyrogram.utils.MIN_CHANNEL_ID = -1009999999999
from safe_repo.core.storage import check_and_remove_expired_users

loop = asyncio.get_event_loop()

async def schedule_expiry_check():
    scheduler = await create_scheduler()
    while True:
        await scheduler.spawn(check_and_remove_expired_users())
        await asyncio.sleep(3600)  # Check every hour

async def schedule_daily_issue_summary():
    while True:
        now = datetime.now(timezone.utc)
        tomorrow = now.date() + timedelta(days=1)
        next_run = datetime.combine(tomorrow, datetime.min.time(), tzinfo=timezone.utc)
        await asyncio.sleep(max(1, (next_run - now).total_seconds()))
        await send_daily_issue_summary()

async def safe_repo_boot():
    for all_module in ALL_MODULES:
        importlib.import_module("safe_repo.modules." + all_module)
    print("»»»» ʙᴏᴛ ᴅᴇᴘʟᴏʏ sᴜᴄᴄᴇssғᴜʟʟʏ ✨ 🎉")

    await restrict_bot()
    await send_daily_issue_summary()

    # Start the background task for checking expired users
    asyncio.create_task(schedule_expiry_check())
    asyncio.create_task(schedule_daily_issue_summary())

    await idle()
    print("»» ɢᴏᴏᴅ ʙʏᴇ ! sᴛᴏᴘᴘɪɴɢ ʙᴏᴛ.")

if __name__ == "__main__":
    loop.run_until_complete(safe_repo_boot())
