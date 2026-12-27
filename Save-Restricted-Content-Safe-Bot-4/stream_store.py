#safe_repo

import json
import os
import re
import secrets
import shutil
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE_DIR = Path(
    os.environ.get("STREAM_DIR")
    or (Path(__file__).resolve().parent / "data" / "stream")
)
TTL_SECONDS = int(os.environ.get("STREAM_TTL", str(24 * 60 * 60)))
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{32,128}$")
_lock = threading.Lock()


def _now():
    return datetime.now(timezone.utc)


def _path(token):
    return BASE_DIR / token


def new_token():
    return secrets.token_hex(32)


def _prepare():
    BASE_DIR.mkdir(parents=True, exist_ok=True)


def _write_json(path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, default=str)
    os.replace(tmp, path)


def _read_json(path):
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return None


def create_dir():
    _prepare()
    cleanup_expired()
    token = new_token()
    path = _path(token)
    path.mkdir(parents=True, exist_ok=False)
    return token, path


def write_meta(token, meta):
    if not TOKEN_RE.match(token):
        raise ValueError("Invalid stream token")
    _prepare()
    data = {
        "token": token,
        "created_at": _now().isoformat(),
        "expires_at": (_now() + timedelta(seconds=TTL_SECONDS)).isoformat(),
        **meta,
    }
    _write_json(_path(token) / "meta.json", data)
    return data


def get(token):
    if not TOKEN_RE.match(token or ""):
        return None
    path = _path(token)
    meta = _read_json(path / "meta.json")
    if not meta:
        return None
    try:
        expires = datetime.fromisoformat(meta.get("expires_at", ""))
    except ValueError:
        return None
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires < _now():
        delete(token)
        return None
    return meta


def delete(token):
    if not TOKEN_RE.match(token or ""):
        return
    shutil.rmtree(_path(token), ignore_errors=True)


def cleanup_expired():
    _prepare()
    removed = 0
    with _lock:
        for child in BASE_DIR.iterdir():
            if not child.is_dir():
                continue
            meta = _read_json(child / "meta.json")
            if meta is None:
                continue
            try:
                expires = datetime.fromisoformat(meta.get("expires_at", ""))
            except ValueError:
                expires = None
            if expires is None:
                continue
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=timezone.utc)
            if expires < _now():
                shutil.rmtree(child, ignore_errors=True)
                removed += 1
    return removed


def iter_dirs():
    _prepare()
    return [child for child in BASE_DIR.iterdir() if child.is_dir()]