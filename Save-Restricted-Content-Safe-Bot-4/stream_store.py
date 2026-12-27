#safe_repo

import json
import logging
import os
import re
import secrets
import shutil
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE_DIR = Path(
    os.environ.get("STREAM_DIR")
    or (Path(tempfile.gettempdir()) / "safe_repo_stream")
)
TTL_SECONDS = int(os.environ.get("STREAM_TTL", str(60 * 60)))
CLEANUP_INTERVAL_SECONDS = 5 * 60
PLAYBACK_CLEANUP_GRACE_SECONDS = 30
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{32,128}$")
_lock = threading.Lock()
_cleanup_thread_lock = threading.Lock()
_cleanup_thread = None
_logger = logging.getLogger(__name__)


def _now():
    return datetime.now(timezone.utc)


def _path(token):
    return BASE_DIR / token


def new_token():
    return secrets.token_hex(32)


def _prepare():
    BASE_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not os.environ.get("STREAM_DIR"):
        BASE_DIR.chmod(0o700)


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
    path.mkdir(parents=True, exist_ok=False, mode=0o700)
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
    if not meta or meta.get("playback_completed"):
        return None
    try:
        expires = datetime.fromisoformat(meta.get("expires_at", ""))
    except (TypeError, ValueError):
        return None
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires < _now():
        delete(token)
        return None
    return meta


def mark_playback_complete(token):
    if not TOKEN_RE.match(token or ""):
        return False
    with _lock:
        path = _path(token)
        meta = _read_json(path / "meta.json")
        if not meta:
            return False
        try:
            expires = datetime.fromisoformat(meta.get("expires_at", ""))
        except (TypeError, ValueError):
            return False
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        completed_at = _now()
        if expires < completed_at:
            return False
        if not meta.get("playback_completed"):
            meta["playback_completed"] = True
            meta["playback_completed_at"] = completed_at.isoformat()
            meta["expires_at"] = (
                completed_at
                + timedelta(seconds=PLAYBACK_CLEANUP_GRACE_SECONDS)
            ).isoformat()
            _write_json(path / "meta.json", meta)
    return True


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
                try:
                    stale = child.stat().st_mtime < (
                        _now().timestamp() - TTL_SECONDS
                    )
                except OSError:
                    continue
                if stale:
                    shutil.rmtree(child, ignore_errors=True)
                    removed += 1
                continue
            try:
                expires = datetime.fromisoformat(meta.get("expires_at", ""))
            except (TypeError, ValueError):
                expires = None
            if expires is None:
                continue
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=timezone.utc)
            if expires < _now():
                shutil.rmtree(child, ignore_errors=True)
                removed += 1
    return removed


def _cleanup_loop():
    while True:
        try:
            removed = cleanup_expired()
            if removed:
                _logger.info("Removed %s expired stream folder(s)", removed)
        except OSError:
            _logger.exception("Could not clean expired stream files")
        time.sleep(CLEANUP_INTERVAL_SECONDS)


def start_cleanup_worker():
    global _cleanup_thread
    with _cleanup_thread_lock:
        if _cleanup_thread is not None and _cleanup_thread.is_alive():
            return
        _cleanup_thread = threading.Thread(
            target=_cleanup_loop,
            name="stream-cleanup",
            daemon=True,
        )
        _cleanup_thread.start()


def iter_dirs():
    _prepare()
    return [child for child in BASE_DIR.iterdir() if child.is_dir()]