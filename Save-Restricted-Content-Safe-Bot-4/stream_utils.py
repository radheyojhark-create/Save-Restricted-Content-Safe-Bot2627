#safe_repo

import mimetypes
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse, urlunsplit

from streamer import StreamError


def find_link(text):
    match = re.search(r"(?:https?://|tg://)\S+", text or "")
    if not match:
        if re.match(r"(?:t\.me|telegram\.me)/", text or ""):
            return text.strip()
        return None
    return match.group(0).rstrip(").,;:")


def extract_link(message):
    text = message.text or ""
    parts = text.split(maxsplit=1)
    if len(parts) < 2:
        return None
    rest = parts[1].strip()
    if not rest:
        return None
    if rest.startswith("tg://"):
        return rest
    return find_link(rest)


def stream_audit_detail(media_name, media_kind, size):
    return (
        f"Media: {media_name}\n"
        f"Type: {media_kind or 'unknown'}\n"
        f"Size: {size or 'unknown'}"
    )


def parse_link(link):
    if link.startswith("tg://"):
        parsed = urlparse(link)
        query = parse_qs(parsed.query)
        if parsed.netloc.lstrip("/") == "openmessage" or parsed.path.lstrip("/") == "openmessage":
            chat_id = query.get("chat_id", [None])[0]
            message_id = query.get("message_id", [None])[0]
            if chat_id and message_id:
                return int(chat_id), int(message_id)
        raise StreamError("Unsupported tg:// link.")

    link = link.split("?", 1)[0].split("#", 1)[0]
    match = re.match(
        r"https?://(?:t\.me|telegram\.me)/(c|s|b)/(\d+)/(?:\d+/)?(\d+)/?$",
        link,
    )
    if match:
        kind, chat_id, message_id = match.groups()
        if kind == "b":
            raise StreamError("Invite links don't contain media. Send a direct message link instead.")
        return int(f"-100{chat_id}"), int(message_id)

    match = re.match(
        r"https?://(?:t\.me|telegram\.me)/([A-Za-z0-9_]+)/(\d+)(?:/(\d+))?/?$",
        link,
    )
    if match:
        _, first_message, second_message = match.groups()
        return match.group(1), int(second_message or first_message)

    match = re.match(r"https?://(?:t\.me|telegram\.me)/([A-Za-z0-9_]+)/?$", link)
    if match:
        return match.group(1), None

    raise StreamError("Use a reply to a media message or a direct t.me link like https://t.me/channel/123.")


def parse_batch_links(start_link, end_link, max_messages=10):
    start_chat, first_message = parse_link(start_link)
    end_chat, last_message = parse_link(end_link)
    if first_message is None or last_message is None:
        raise StreamError("Batch start and end must both be direct message links.")
    same_chat = (
        start_chat.lower() == end_chat.lower()
        if isinstance(start_chat, str) and isinstance(end_chat, str)
        else start_chat == end_chat
    )
    if not same_chat:
        raise StreamError("Batch start and end links must belong to the same chat.")
    start_path = urlparse(start_link).path.rstrip("/")
    end_path = urlparse(end_link).path.rstrip("/")
    start_base_path = start_path.rsplit("/", 1)[0]
    end_base_path = end_path.rsplit("/", 1)[0]
    if start_base_path.casefold() != end_base_path.casefold():
        raise StreamError("Batch start and end links must use the same chat and topic.")
    if last_message < first_message:
        raise StreamError("The end message ID must be greater than or equal to the start ID.")
    if last_message - first_message + 1 > max_messages:
        raise StreamError(f"Batch size cannot exceed {max_messages} messages.")

    parsed = urlparse(start_link)
    if not parsed.scheme or not parsed.netloc or not start_base_path:
        raise StreamError("Use a direct public or private Telegram message link.")
    base_link = urlunsplit((parsed.scheme, parsed.netloc, start_base_path, "", ""))
    return [
        f"{base_link}/{message_id}"
        for message_id in range(first_message, last_message + 1)
    ]


def extension(mime):
    if not mime:
        return ""
    return {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
        "video/mp4": ".mp4",
        "video/webm": ".webm",
        "video/quicktime": ".mov",
        "audio/mpeg": ".mp3",
        "audio/ogg": ".ogg",
        "audio/mp4": ".m4a",
        "audio/wav": ".wav",
    }.get(mime) or (mimetypes.guess_extension(mime) or "")


def safe_name(name, fallback):
    cleaned = Path(name or fallback).name
    cleaned = re.sub(r'[\x00-\x1f<>:"/\\|?*]', "_", cleaned).strip(" .")
    if not cleaned:
        cleaned = fallback
    if len(cleaned) > 120:
        path = Path(cleaned)
        suffix = path.suffix[:20]
        stem = path.name[: 120 - len(suffix)]
        cleaned = stem + suffix
    return cleaned


def mime(msg):
    file_obj = getattr(msg, "file", None)
    if file_obj is not None and getattr(file_obj, "mime_type", None):
        return file_obj.mime_type
    if getattr(msg, "photo", None):
        return "image/jpeg"
    for attr in ("video", "animation", "audio", "voice", "document"):
        obj = getattr(msg, attr, None)
        if obj is not None and getattr(obj, "mime_type", None):
            return obj.mime_type
    return None


def filename(msg, fallback):
    file_obj = getattr(msg, "file", None)
    name = getattr(file_obj, "name", None) if file_obj is not None else None
    if not name:
        for attr in ("video", "animation", "audio", "voice", "document"):
            obj = getattr(msg, attr, None)
            if obj is not None:
                name = getattr(obj, "file_name", None)
                if name:
                    break
    if not name:
        name = f"file{extension(mime(msg))}"
    return safe_name(name, fallback)