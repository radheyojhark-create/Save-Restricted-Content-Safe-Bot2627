#safe_repo

import sys
import asyncio
import html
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
from config import API_ID, API_HASH, BOT_TOKEN, LOG_GROUP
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
_startup_issues = []
try:
    _sex_client = TelegramClient(str(SEX_SESSION), API_ID, API_HASH)
    _sex_client.start(bot_token=BOT_TOKEN)
    sex = _sex_client
except FloodWaitError as exc:
    wait = getattr(exc, "seconds", 0) or 60
    _startup_issues.append(
        (
            "Telethon startup FloodWait",
            f"Required wait: {wait} seconds\nOptional Telethon handlers were skipped for this run.",
        )
    )
    logging.warning(
        "Telethon startup was rate-limited for %s seconds; continuing without "
        "optional Telethon handlers. Restart after the wait expires.",
        wait,
    )
except Exception as exc:
    logging.warning("Telethon client could not start: %s", exc)
    _startup_issues.append(
        ("Telethon startup error", f"Error: {type(exc).__name__}")
    )
gnbot = None
if DEFAULT_SESSION:
    gnbot = Client('babysss', api_id=API_ID, api_hash=API_HASH, session_string=DEFAULT_SESSION)
    try:
        gnbot.start()
    except Exception as e:
        print(f"Default userbot is not working: {e}")
        _startup_issues.append(
            ("Default userbot startup error", f"Error: {type(e).__name__}")
        )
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

_flood_wait_tasks = {}


def _actor_details(update):
    actor = getattr(update, "from_user", None) or getattr(update, "sender_chat", None)
    if actor is not None:
        name = " ".join(
            part for part in (
                getattr(actor, "first_name", None),
                getattr(actor, "last_name", None),
                getattr(actor, "title", None),
            ) if part
        ) or "Unknown"
        username = getattr(actor, "username", None)
        details = [f"Name: {html.escape(name)}"]
        if username:
            details.append(f"Username: @{html.escape(username)}")
        details.append(f"Telegram ID: <code>{actor.id}</code>")
        return "\n".join(details)

    chat = getattr(update, "chat", None)
    if chat is not None:
        title = html.escape(getattr(chat, "title", None) or "Unknown chat")
        return f"Chat: {title}\nTelegram chat ID: <code>{chat.id}</code>"
    return "User: unavailable"


async def report_event(action, update=None, detail=None):
    if not LOG_GROUP:
        return

    parts = [f"<b>{html.escape(str(action))}</b>"]
    if update is not None:
        parts.append(_actor_details(update))
    if detail:
        parts.append(html.escape(str(detail)))
    try:
        await app.send_message(
            LOG_GROUP,
            "\n".join(parts),
            parse_mode="html",
            disable_web_page_preview=True,
        )
    except Exception:
        logging.exception("Could not send an event report to LOG_GROUP")


async def report_error(update, source, error):
    detail = f"Source: {source}\nError: {type(error).__name__}"
    if isinstance(error, FloodWait):
        detail += f"\nTelegram wait: {error.value} seconds"
        await report_flood_wait(update, source, error.value)
        return
    await report_event("Unhandled bot error", update, detail)


async def report_flood_wait(update, source, seconds):
    if not LOG_GROUP:
        return
    wait = max(1, int(seconds))
    actor = getattr(update, "from_user", None)
    chat = getattr(update, "chat", None)
    actor_id = getattr(actor, "id", None) or getattr(chat, "id", None) or "service"
    key = (str(source), str(actor_id))
    active_task = _flood_wait_tasks.get(key)
    if active_task is not None and not active_task.done():
        return

    detail = f"Source: {source}\nRequired wait: {wait} seconds"
    await report_event("Telegram FloodWait detected", update, detail)

    async def report_elapsed_wait():
        await asyncio.sleep(wait + 1)
        await report_event(
            "Telegram FloodWait wait period elapsed",
            update,
            f"Source: {source}\nThe timer elapsed; operation success is not confirmed.",
        )

    task = asyncio.create_task(report_elapsed_wait())
    _flood_wait_tasks[key] = task

    def clear_task(completed):
        if _flood_wait_tasks.get(key) is completed:
            _flood_wait_tasks.pop(key, None)

    task.add_done_callback(clear_task)


class _PyrogramErrorReporter(logging.Handler):
    def emit(self, record):
        if not record.exc_info or not record.exc_info[1]:
            return
        error = record.exc_info[1]
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            logging.warning("Could not report a Pyrogram error: no active event loop")
            return
        loop.create_task(report_error(None, record.name, error))


logging.getLogger("pyrogram.dispatcher").addHandler(_PyrogramErrorReporter())



async def restrict_bot():
    global BOT_ID, BOT_NAME, BOT_USERNAME
    startup_waits = []
    while True:
        try:
            await app.start()
            break
        except FloodWait as exc:
            wait = max(1, int(exc.value))
            startup_waits.append(wait)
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

    for action, detail in _startup_issues:
        await report_event(action, detail=detail)
    if startup_waits:
        await report_event(
            "Bot login recovered after FloodWait",
            detail=(
                f"Waits encountered: {len(startup_waits)}\n"
                f"Total wait: {sum(startup_waits)} seconds\n"
                "Pyrogram authorization succeeded."
            ),
        )
    await report_event(
        "🤖 बॉट अब चालू और उपयोग के लिए तैयार है",
        detail=f"बॉट: @{BOT_USERNAME}" if BOT_USERNAME else f"बॉट आईडी: {BOT_ID}",
    )

