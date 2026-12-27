import os
import shutil

from pyrogram import Client, StopPropagation, filters
from pyrogram.enums import MessageMediaType
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from safe_repo import app, gnbot
from safe_repo.core import storage
from streamer import StreamError, build_stream
from stream_store import create_dir, delete, write_meta
from stream_utils import extract_link, filename, mime, parse_link
from config import API_ID, API_HASH


def _public_url():
    for key in ("STREAM_PUBLIC_URL", "PUBLIC_URL"):
        value = os.getenv(key)
        if value:
            return value.rstrip("/")
    domain = os.getenv("RAILWAY_PUBLIC_DOMAIN")
    if domain:
        return domain if domain.startswith(("http://", "https://")) else f"https://{domain}"
    port = os.getenv("PORT", "8080")
    return f"http://localhost:{port}"


async def _get_client(user_id):
    session = await storage.load_user_session(user_id)
    if session:
        client = Client(
            f":stream:{user_id}:",
            api_id=API_ID,
            api_hash=API_HASH,
            session_string=session,
        )
        await client.start()
        return client, True
    if gnbot is not None:
        return gnbot, False
    return app, False


async def _prepare(message, user_id, msg_override=None, client=None, owned=False):
    if client is None:
        try:
            client, owned = await _get_client(user_id)
        except Exception as exc:
            raise StreamError("Could not load the user session. Please /login again.") from exc
    try:
        if msg_override is not None:
            msg = msg_override
        else:
            reply = message.reply_to_message
            if reply is not None:
                if owned:
                    msg = await client.get_messages(reply.chat.id, reply.id)
                else:
                    msg = reply
            else:
                link = extract_link(message)
                if link is None:
                    raise StreamError("No media found.")
                chat, message_id = parse_link(link)
                if message_id is None:
                    result = await client.get_messages(chat, limit=1)
                    msg = result[0] if result else None
                else:
                    msg = await client.get_messages(chat, message_id)

        if msg is None or getattr(msg, "empty", False):
            raise StreamError("Message not found. Check the link and try again.")
        if getattr(msg, "service", None):
            raise StreamError("That message is not media.")
        if msg.media == MessageMediaType.WEB_PAGE:
            raise StreamError("That message is a web page, not media.")
        if not getattr(msg, "media", None):
            raise StreamError("That message is not media. Reply to a photo, video, audio or document.")
        return client, owned, msg
    except Exception:
        if owned:
            await client.disconnect()
        raise


async def _download(client, msg, dest_dir):
    incoming = dest_dir / "incoming"
    incoming.mkdir(parents=True, exist_ok=True)
    downloaded = await client.download_media(msg, file=str(incoming))
    if not downloaded:
        raise StreamError("Media download failed.")
    source = dest_dir / "source"
    source.unlink(missing_ok=True)
    shutil.move(str(downloaded), str(source))
    try:
        incoming.rmdir()
    except OSError:
        pass
    return source

async def _send_stream(message, client, owned, msg):
    token = None
    ready = False
    status = None
    try:
        status = await message.reply_text("Preparing your stream…")
        token, dest_dir = create_dir()
        try:
            await status.edit_text("Downloading media…")
            await _download(client, msg, dest_dir)
            await status.edit_text("Creating adaptive HLS stream… this may take a few minutes.")
            meta = await build_stream(
                dest_dir / "source",
                dest_dir,
                token,
                filename(msg, "file"),
                mime(msg),
            )
            write_meta(token, meta)

            player_url = f"{_public_url()}/s/{token}/"
            original_url = f"{_public_url()}/s/{token}/original"
            await message.reply_text(
                f"Your stream is ready:\n\n{player_url}",
                reply_markup=InlineKeyboardMarkup(
                    [
                        [
                            InlineKeyboardButton("▶ Open player", url=player_url),
                            InlineKeyboardButton("⬇ Original", url=original_url),
                        ]
                    ]
                ),
            )
            try:
                await status.delete()
            except Exception:
                pass
            ready = True
        finally:
            if token and not ready:
                delete(token)
    except Exception as exc:
        if isinstance(exc, StreamError):
            message_text = f"Could not create stream: {exc}"
        else:
            message_text = "Could not create stream. Please try again."
        try:
            if status is not None:
                await status.edit_text(message_text)
            else:
                await message.reply_text(message_text)
        except Exception:
            pass
    finally:
        if token and not ready:
            delete(token)
        if client is not None and owned:
            try:
                await client.disconnect()
            except Exception:
                pass


@app.on_message(filters.command("stream"), group=-1)
async def stream_command(_, message):
    reply = message.reply_to_message
    link = None if reply is not None else extract_link(message)

    if reply is None and link is None:
        await message.reply_text(
            "Media sent directly is streamed automatically. "
            "For a link, send /stream followed by a direct t.me link."
        )
        return

    user_id = message.from_user.id if message.from_user else message.chat.id
    try:
        client, owned, msg = await _prepare(message, user_id)
    except StreamError as exc:
        await message.reply_text(f"Could not create stream: {exc}")
        return
    except Exception:
        await message.reply_text("Could not create stream. Please try again.")
        return
    await _send_stream(message, client, owned, msg)


@app.on_message(filters.media & ~filters.command("stream"), group=-2)
async def auto_stream(_, message):
    if getattr(message, "service", None):
        return
    if not getattr(message, "media", None):
        return
    if message.media == MessageMediaType.WEB_PAGE:
        return

    user_id = message.from_user.id if message.from_user else message.chat.id
    client, owned = app, False
    try:
        _, _, msg = await _prepare(
            message,
            user_id,
            msg_override=message,
            client=client,
            owned=owned,
        )
    except StreamError as exc:
        await message.reply_text(f"Could not create stream: {exc}")
        raise StopPropagation
    except Exception:
        await message.reply_text("Could not create stream. Please try again.")
        raise StopPropagation

    await _send_stream(message, client, owned, msg)
    raise StopPropagation
