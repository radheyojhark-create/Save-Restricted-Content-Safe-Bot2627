import html
import os
import shutil
import traceback
from pathlib import Path

from pyrogram import Client, StopPropagation, filters
from pyrogram.enums import MessageMediaType
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from safe_repo import app, gnbot, report_error, report_event
from safe_repo.core import storage
from progress import Progress, humanbytes
from streamer import StreamError, build_stream
from stream_store import create_dir, delete, write_meta
from stream_utils import extract_link, filename, mime, parse_link, stream_audit_detail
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



async def _report_error(text, error):
    await report_error(None, "stream processing", error, detail=text)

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


async def _download(client, msg, dest_dir, progress=None):
    incoming = dest_dir / "incoming"
    incoming.mkdir(parents=True, exist_ok=True)
    download_path = incoming / filename(msg, "file")
    downloaded = await client.download_media(
        msg,
        file_name=str(download_path),
        progress=progress,
    )
    if not downloaded:
        raise StreamError("Media download failed.")
    downloaded_path = Path(downloaded)
    if not downloaded_path.is_file():
        raise StreamError("Media download did not produce a regular file.")
    source = dest_dir / "source"
    if source.is_dir():
        shutil.rmtree(source)
    else:
        source.unlink(missing_ok=True)
    shutil.move(str(downloaded_path), str(source))
    if not source.is_file() or source.stat().st_size == 0:
        raise StreamError("Downloaded media is missing or empty.")
    try:
        incoming.rmdir()
    except OSError:
        pass
    return source


def _format_duration(seconds):
    try:
        total = int(float(seconds))
    except (TypeError, ValueError):
        return ""
    if total <= 0:
        return ""
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def _format_size(size):
    try:
        value = float(size)
    except (TypeError, ValueError):
        return ""
    if value <= 0:
        return ""
    units = ["B", "KB", "MB", "GB", "TB"]
    index = 0
    while value >= 1024 and index < len(units) - 1:
        value /= 1024
        index += 1
    return f"{value:.1f} {units[index]}" if index else f"{int(value)} B"


def _build_caption(msg, meta, player_url, original_url):
    title = str(meta.get("title") or filename(msg, "file") or "Media")
    title = html.escape(title[:300])
    kind = meta.get("kind")
    details = []
    if meta.get("duration"):
        duration = _format_duration(meta["duration"])
        if duration:
            details.append(f"⏱ {duration}")
    if kind == "video" and meta.get("width") and meta.get("height"):
        details.append(f"🎞 {meta['width']}x{meta['height']}")
    if meta.get("size"):
        size = _format_size(meta["size"])
        if size:
            details.append(f"💾 {size}")
    if kind == "video" and meta.get("has_audio"):
        details.append("🎵 Audio")
    if kind == "video" and meta.get("qualities"):
        labels = [str(q.get("label") or q.get("key")) for q in meta["qualities"]]
        if labels:
            details.append("🎞 " + ", ".join(labels))
    detail_line = f" {' • '.join(details)}" if details else ""
    player = html.escape(player_url, quote=True)
    original = html.escape(original_url, quote=True)
    return (
        "🚀 <b>Your stream is ready</b>\n"
        f"🎬 <b>{title}</b>\n"
        f"{detail_line}\n"
        "▶ <b>Click to watch online:</b>\n"
        f'<a href="{player}">{player}</a>\n\n'
        f"⬇ <a href=\"{original}\">Download original</a>\n\n"
        "🌈 🔵 🟢 🟡 🟠 🔴 🟣 <b>Made By Radhey❤️😍💕</b> 🌈"
    )


async def _send_media_message(message, msg, meta, source, poster, player_url, original_url):
    chat_id = message.chat.id
    caption = _build_caption(msg, meta, player_url, original_url)
    kind = meta.get("kind")
    source = str(source)
    poster = str(poster) if poster and poster.exists() else None

    if kind == "video":
        kwargs = {"caption": caption, "supports_streaming": True, "parse_mode": "HTML"}
        if poster:
            kwargs["thumb"] = poster
        if meta.get("duration") is not None:
            kwargs["duration"] = meta["duration"]
        if meta.get("width") is not None:
            kwargs["width"] = meta["width"]
        if meta.get("height") is not None:
            kwargs["height"] = meta["height"]
        try:
            await app.send_video(chat_id, video=source, **kwargs)
            return True
        except Exception:
            pass
    elif kind == "image":
        try:
            await app.send_photo(chat_id, photo=source, caption=caption, parse_mode="HTML")
            return True
        except Exception:
            pass
    elif kind == "audio":
        kwargs = {"caption": caption, "parse_mode": "HTML"}
        if poster:
            kwargs["thumb"] = poster
        if meta.get("duration") is not None:
            kwargs["duration"] = meta["duration"]
        if meta.get("title"):
            kwargs["title"] = meta["title"]
        try:
            await app.send_audio(chat_id, audio=source, **kwargs)
            return True
        except Exception:
            pass
    else:
        kwargs = {"caption": caption, "parse_mode": "HTML"}
        if poster:
            kwargs["thumb"] = poster
        try:
            await app.send_document(chat_id, document=source, **kwargs)
            return True
        except Exception:
            pass

    if poster:
        try:
            await app.send_photo(chat_id, photo=poster, caption=caption, parse_mode="HTML")
            return True
        except Exception:
            pass
    try:
        await message.reply_text(
            caption,
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton("▶ Open player", url=player_url),
                        InlineKeyboardButton("⬇ Original", url=original_url),
                    ]
                ]
            ),
        )
        return True
    except Exception:
        return False


async def _send_stream(message, client, owned, msg):
    token = None
    ready = False
    status = None
    tracker = None
    try:
        status = await message.reply_text("Preparing your stream…")
        tracker = Progress(status)
        await tracker.update(1, "Starting stream…", force=True)
        token, dest_dir = create_dir()
        try:
            await tracker.update(4, "Downloading media…")

            async def on_download(current, total):
                os.utime(dest_dir, None)
                if total:
                    await tracker.update(
                        5 + 30 * current / total,
                        f"Downloading {humanbytes(current)} / {humanbytes(total)}",
                    )
                else:
                    await tracker.update(5, "Downloading media…")

            await _download(client, msg, dest_dir, progress=on_download)
            await tracker.update(38, "Creating adaptive HLS stream…")

            async def on_build(percent, note):
                os.utime(dest_dir, None)
                await tracker.update(40 + percent * 0.55, note)

            meta = await build_stream(
                dest_dir / "source",
                dest_dir,
                token,
                filename(msg, "file"),
                mime(msg),
                progress=on_build,
            )
            write_meta(token, meta)
            ready = True
            await tracker.finish("Stream ready")

            player_url = f"{_public_url()}/s/{token}/"
            original_url = f"{_public_url()}/s/{token}/original"
            poster = dest_dir / "poster.jpg"
            sent = await _send_media_message(
                message,
                msg,
                meta,
                dest_dir / "source",
                poster,
                player_url,
                original_url,
            )
            if not sent:
                caption = _build_caption(msg, meta, player_url, original_url)
                await message.reply_text(
                    caption,
                    reply_markup=InlineKeyboardMarkup(
                        [
                            [
                                InlineKeyboardButton("▶ Open player", url=player_url),
                                InlineKeyboardButton("⬇ Original", url=original_url),
                            ]
                        ]
                    ),
                )
            await report_event(
                "Stream link generated",
                message,
                stream_audit_detail(
                    meta.get("title") or filename(msg, "file"),
                    meta.get("kind"),
                    humanbytes(meta.get("size")),
                ),
            )
        finally:
            if token and not ready:
                delete(token)
    except Exception as exc:
        if tracker is not None:
            await tracker.fail(f"Could not create stream: {exc}")
        else:
            try:
                await message.reply_text(f"Could not create stream: {exc}")
            except Exception:
                pass
        _chat_id = getattr(message.chat, "id", "?")
        _tb = traceback.format_exc()[-1500:]
        await _report_error(
            "Stream failed in chat " + str(_chat_id) + ": " + str(exc) + "\n" + _tb,
            exc,
        )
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
        _chat_id = getattr(message.chat, "id", "?")
        _tb = traceback.format_exc()[-1500:]
        await _report_error(
            "Stream command failed in chat " + str(_chat_id) + ": " + str(exc) + "\n" + _tb,
            exc,
        )
        return
    except Exception as exc:
        await message.reply_text("Could not create stream. Please try again.")
        await _report_error("Stream command failed: unexpected error", exc)
        return
    await _send_stream(message, client, owned, msg)


@app.on_message(filters.media & ~filters.command("stream") & ~filters.me, group=-2)
async def auto_stream(_, message):
    if getattr(message, "outgoing", False):
        return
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
        _chat_id = getattr(message.chat, "id", "?")
        _tb = traceback.format_exc()[-1500:]
        await _report_error(
            "Auto stream failed in chat " + str(_chat_id) + ": " + str(exc) + "\n" + _tb,
            exc,
        )
        raise StopPropagation
    except Exception as exc:
        await message.reply_text("Could not create stream. Please try again.")
        _chat_id = getattr(message.chat, "id", "?")
        await _report_error(
            "Auto stream failed in chat " + str(_chat_id) + ": unexpected error",
            exc,
        )
        raise StopPropagation

    await _send_stream(message, client, owned, msg)
    raise StopPropagation
