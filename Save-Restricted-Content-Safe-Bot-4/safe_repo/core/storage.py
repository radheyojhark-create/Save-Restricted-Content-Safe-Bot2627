#safe_repo

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"
_lock = threading.Lock()


def _path(name):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR / f"{name}.json"


def _read(name, default):
    try:
        with _path(name).open("r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except (json.JSONDecodeError, OSError) as e:
        print(f"Error reading {name}.json: {e}")
        return default


def _write(name, data):
    path = _path(name)
    tmp = path.with_suffix(".json.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, default=str)
    os.replace(tmp, path)


async def _mutate(name, mutator, default=None):
    default = {} if default is None else default
    with _lock:
        data = _read(name, default)
        mutator(data)
        _write(name, data)


async def _update_user(user_id, fields):
    def mutate(data):
        key = str(user_id)
        entry = dict(data.get(key, {}))
        entry.update(fields)
        data[key] = entry

    await _mutate("user_data", mutate, {})


async def _update_existing(user_id, fields):
    def mutate(data):
        key = str(user_id)
        if key not in data:
            return
        data[key].update(fields)

    await _mutate("user_data", mutate, {})


async def get_data(user_id):
    data = _read("user_data", {})
    entry = data.get(str(user_id))
    return dict(entry) if entry else None


async def set_thumbnail(user_id, thumb):
    await _update_user(user_id, {"thumb": thumb})


async def set_caption(user_id, caption):
    await _update_user(user_id, {"caption": caption})


async def replace_caption(user_id, replace_txt, to_replace):
    await _update_user(
        user_id, {"replace_txt": replace_txt, "to_replace": to_replace}
    )


async def set_session(user_id, session):
    await _update_user(user_id, {"session": session})


async def delete_session(user_id):
    def mutate(data):
        key = str(user_id)
        if key in data:
            data[key].pop("session", None)

    await _mutate("user_data", mutate, {})


async def clean_words(user_id, new_clean_words):
    def mutate(data):
        key = str(user_id)
        entry = dict(data.get(key, {}))
        existing = entry.get("clean_words") or []
        entry["clean_words"] = list(set(existing + new_clean_words))
        data[key] = entry

    await _mutate("user_data", mutate, {})


async def remove_clean_words(user_id, words_to_remove):
    def mutate(data):
        key = str(user_id)
        entry = dict(data.get(key, {}))
        existing = entry.get("clean_words") or []
        entry["clean_words"] = [w for w in existing if w not in words_to_remove]
        data[key] = entry

    await _mutate("user_data", mutate, {})


async def set_channel(user_id, chat_id):
    await _update_user(user_id, {"chat_id": chat_id})


async def all_words_remove(user_id):
    await _update_existing(user_id, {"clean_words": None})


async def remove_thumbnail(user_id):
    await _update_existing(user_id, {"thumb": None})


async def remove_caption(user_id):
    await _update_existing(user_id, {"caption": None})


async def remove_replace(user_id):
    await _update_existing(user_id, {"replace_txt": None, "to_replace": None})


async def remove_channel(user_id):
    await _update_existing(user_id, {"chat_id": None})


async def reset_delete_words(user_id):
    def mutate(data):
        key = str(user_id)
        if key in data:
            data[key].pop("delete_words", None)

    await _mutate("user_data", mutate, {})


async def load_delete_words(user_id):
    data = await get_data(user_id)
    return set(data.get("delete_words", [])) if data else set()


async def save_delete_words(user_id, delete_words):
    await _update_user(user_id, {"delete_words": list(delete_words)})


async def load_replacement_words(user_id):
    data = await get_data(user_id)
    return data.get("replacement_words", {}) if data else {}


async def save_replacement_words(user_id, replacements):
    await _update_user(user_id, {"replacement_words": replacements})


async def load_user_session(sender_id):
    data = await get_data(sender_id)
    return data.get("session") if data else None


async def load_authorized_users():
    data = _read("authorized_users", [])
    return [int(user_id) for user_id in data]


async def save_authorized_users(authorized_users):
    def mutate(data):
        data.clear()
        data.extend(int(user_id) for user_id in authorized_users)

    await _mutate("authorized_users", mutate, [])


async def add_premium(user_id, expire_date):
    if expire_date.tzinfo is None:
        expire_date = expire_date.astimezone()

    def mutate(data):
        data[str(user_id)] = {
            "expire_date": expire_date.astimezone(timezone.utc).isoformat()
        }

    await _mutate("premium", mutate, {})


async def remove_premium(user_id):
    def mutate(data):
        data.pop(str(user_id), None)

    await _mutate("premium", mutate, {})


async def check_premium(user_id):
    data = _read("premium", {})
    entry = data.get(str(user_id))
    if not entry or not entry.get("expire_date"):
        return None
    expire_date = datetime.fromisoformat(entry["expire_date"])
    if expire_date.tzinfo is None:
        expire_date = expire_date.replace(tzinfo=timezone.utc)
    return {"_id": user_id, "expire_date": expire_date}


async def premium_users():
    data = _read("premium", {})
    return [int(user_id) for user_id in data]


async def check_and_remove_expired_users():
    now = datetime.now(timezone.utc)
    removed = []

    def mutate(data):
        for user_id in list(data):
            expire_date = data[user_id].get("expire_date")
            if not expire_date:
                continue
            try:
                expire_dt = datetime.fromisoformat(expire_date)
            except ValueError:
                continue
            if expire_dt.tzinfo is None:
                expire_dt = expire_dt.replace(tzinfo=timezone.utc)
            if expire_dt < now:
                removed.append(int(user_id))
                data.pop(user_id, None)

    await _mutate("premium", mutate, {})
    for user_id in removed:
        print(f"Removed user {user_id} due to expired plan.")


async def get_users():
    data = _read("users", [])
    return [int(user_id) for user_id in data]


async def get_user(user):
    return user in await get_users()


async def add_user(user):
    def mutate(data):
        if user not in data:
            data.append(user)

    await _mutate("users", mutate, [])


async def del_user(user):
    def mutate(data):
        if user in data:
            data.remove(user)

    await _mutate("users", mutate, [])