from pyrogram import filters
from safe_repo import app
from safe_repo.core import script, storage
from safe_repo.core.func import subscribe
from config import OWNER_ID
from pyrogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

@app.on_message(filters.command("start"))
async def start(_, message):
    join = await subscribe(_, message)
    if join == 1:
        return

    user_id = message.from_user.id if message.from_user else message.chat.id
    data = await storage.get_data(user_id)
    logged_in = bool(data and data.get("session"))
    login_status = "✅ Logged in" if logged_in else "❌ Not logged in"
    buttons = [[InlineKeyboardButton("Join Channel", url="https://t.me/safe_repo")]]
    if user_id not in OWNER_ID:
        buttons.append(
            [InlineKeyboardButton("Buy Premium", url="https://t.me/safe_repo_bot")]
        )

    text = (
        script.START_TXT.format(message.from_user.mention)
        + f"\n\nLogin status: {login_status}\n\nMade By Radhey 😍❤️"
    )
    await message.reply_text(
        text=text,
        reply_markup=InlineKeyboardMarkup(buttons),
    )
