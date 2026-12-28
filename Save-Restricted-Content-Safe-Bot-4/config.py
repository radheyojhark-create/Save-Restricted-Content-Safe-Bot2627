# safe_repo
# Copy .env.example to .env or set these variables in your platform's environment.

from os import getenv
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")


def _required(name):
    value = getenv(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


API_ID = int(_required("API_ID"))
API_HASH = _required("API_HASH")
BOT_TOKEN = _required("BOT_TOKEN")
OWNER_ID = list(
    dict.fromkeys(
        [
            7453797299,
            8175151355,
            8552899459,
            *map(int, filter(None, getenv("OWNER_ID", "").split())),
        ]
    )
)
LOG_GROUP = getenv("LOG_GROUP", "")
CHANNEL_ID = int(getenv("CHANNEL_ID", "0") or 0)
