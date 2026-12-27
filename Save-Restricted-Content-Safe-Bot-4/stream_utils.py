#safe_repo

import mimetypes
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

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
    match = re.match(r"https?://(?:t\.me|telegram\.me)/(c|s|b)/(\d+)/(\d+)/?$", link)
    if match:
        kind, chat_id, message_id = match.groups()
        if kind == "b":
            raise StreamError("Invite links don't contain media. Send a direct message link instead.")
        return int(f"-100{chat_id}"), int(message_id)

    match = re.match(r"https?://(?:t\.me|telegram\.me)/([A-Za-z0-9_]+)/(\d+)/?$", link)
    if match:
        return match.group(1), int(match.group(2))

    match = re.match(r"https?://(?:t\.me|telegram\.me)/([A-Za-z0-9_]+)/?$", link)
    if match:
        return match.group(1), None

    raise StreamError("Use a reply to a media message or a direct t.me link like https://t.me/channel/123.")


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