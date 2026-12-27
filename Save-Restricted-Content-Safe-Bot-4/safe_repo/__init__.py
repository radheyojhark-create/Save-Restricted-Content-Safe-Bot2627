#safe_repo

import sys
import asyncio
import logging
from os import getenv
from pathlib import Path

try:
    asyncio.get_running_loop()
except RuntimeError:
    asyncio.set_event_loop(asyncio.new_event_loop())

from pyromod import listen
from safe_repo.compat import patch_pyromod_identifier

patch_pyromod_identifier()

from pyrogram import Client
from pyrogram.errors import FloodWait
from config import API_ID, API_HASH, BOT_TOKEN
from telethon.sync import TelegramClient
from telethon.errors import FloodWaitError


logging.basicConfig(
    format="[%(levelname) 5s/%(asctime)s] %(name)s: %(message)s",
    level=logging.INFO,
)

DEFAULT_SESSION = getenv("DEFAULT_SESSION", "")

SEX_SESSION = Path(__file__).resolve().parent.parent / "data" / "sex.session"
SEX_SESSION.parent.mkdir(parents=True, exist_ok=True)
sex = None
try:
    _sex_client = TelegramClient(str(SEX_SESSION), API_ID, API_HASH)
    _sex_client.start(bot_token=BOT_TOKEN)
    sex = _sex_client
except FloodWaitError as exc:
    wait = getattr(exc, "seconds", 0) or 60
    logging.warning(
        "Telethon startup was rate-limited for %s seconds; continuing without "
        "optional Telethon handlers. Restart after the wait expires.",
        wait,
    )
except Exception as exc:
    logging.warning("Telethon client could not start: %s", exc)
gnbot = None
if DEFAULT_SESSION:
    gnbot = Client('babysss', api_id=API_ID, api_hash=API_HASH, session_string=DEFAULT_SESSION)
    try:
        gnbot.start()
    except Exception as e:
        print(f"Default userbot is not working: {e}")
        gnbot = None
app = Client(
    "RestrictBot",
    workdir=str(SEX_SESSION.parent),
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN,
    workers=10,
    sleep_threshold=20,
    max_concurrent_transmissions=5
)



async def restrict_bot():
    global BOT_ID, BOT_NAME, BOT_USERNAME
    while True:
        try:
            await app.start()
            break
        except FloodWait as exc:
            wait = max(1, int(exc.value))
            logging.warning(
                "Telegram rate-limited bot authorization for %s seconds; "
                "retrying after the required wait.",
                wait,
            )
            await asyncio.sleep(wait + 1)

    getme = await app.get_me()
    BOT_ID = getme.id
    BOT_USERNAME = getme.username
    if getme.last_name:
        BOT_NAME = getme.first_name + " " + getme.last_name
    else:
        BOT_NAME = getme.first_name


