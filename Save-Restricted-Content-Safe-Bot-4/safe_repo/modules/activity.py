from pyrogram import filters

from safe_repo import app, report_event


@app.on_message(
    filters.regex(r"^/[A-Za-z0-9_]+(?:@[A-Za-z0-9_]+)?(?:\s|$)") & ~filters.me,
    group=-100,
)
async def log_command(_, message):
    text = message.text or message.caption or ""
    command = text.split(maxsplit=1)[0].split("@", 1)[0]
    await report_event("Bot command used", message, f"Command: {command}")
