#safe_repo

import asyncio
from pyrogram import filters, Client
from safe_repo import app, gnbot, report_error, report_flood_wait
from config import API_ID, API_HASH
from safe_repo.core.get_func import get_msg
from safe_repo.core.func import *
from safe_repo.core.storage import get_data
from pyrogram.errors import FloodWait
from stream_utils import StreamError, parse_batch_links, parse_link


users_loop = {}
batch_prompt_users = set()



@app.on_message(filters.regex(r'https?://[^\s]+'))
async def single_link(_, message):
    if message.text:
        command = message.text.split(maxsplit=1)[0].split("@")[0].lstrip("/")
        if command == "stream":
            return

    user_id = message.chat.id
    if user_id in batch_prompt_users:
        return
    lol = await chk_user(message, user_id)
    if lol == 1:
        return
    
    link = get_link(message.text) 
    
    try:
        join = await subscribe(_, message)
        if join == 1:
            return
     
        msg = await message.reply("Processing...")
        data = await get_data(user_id)
        
        if data and data.get("session"):
            session = data.get("session")
            try:
                userbot = Client(":userbot:", api_id=API_ID, api_hash=API_HASH, session_string=session)
                await userbot.start()                
            except:
                return await msg.edit_text("Login expired /login again...")
        else:
            if gnbot is None:
                return await msg.edit_text("Please /login first to save this content...")
            userbot = gnbot
        try:
            if 't.me/+' in link:
                q = await userbot_join(userbot, link, report_update=message)
                await msg.edit_text(q)
                return
                                        
            if 't.me/' in link:
                await get_msg(userbot, user_id, msg.id, link, 0, message)
        except Exception as e:
            await report_error(message, "link retrieval", e)
            await msg.edit_text(f"Link: `{link}`\n\n**Error:** {str(e)}")
                    
    except FloodWait as fw:
        await report_flood_wait(message, "link retrieval", fw.value)
        await msg.edit_text(f'Try again after {fw.value} seconds due to floodwait from telegram.')
    except Exception as e:
        await report_error(message, "link retrieval", e)
        await msg.edit_text(f"Link: `{link}`\n\n**Error:** {str(e)}")


@app.on_message(filters.command("batch"))
async def batch_link(_, message):
    user_id = message.chat.id    
    lol = await chk_user(message, user_id)
    if lol == 1:
        return
    if user_id in batch_prompt_users or user_id in users_loop:
        await app.send_message(message.chat.id, "आपका एक batch पहले से चल रहा है।")
        return

    batch_prompt_users.add(user_id)
    reply_filter = filters.text
    if message.from_user is not None:
        reply_filter = reply_filter & filters.user(message.from_user.id)
    try:
        try:
            start = await app.ask(
                message.chat.id,
                text="शुरुआती Telegram message link भेजें:",
                filters=reply_filter,
                timeout=120,
            )
            last = await app.ask(
                message.chat.id,
                text="आख़िरी Telegram message link भेजें:",
                filters=reply_filter,
                timeout=120,
            )
            start_link = get_link(start.text or "")
            end_link = get_link(last.text or "")
            if not start_link or not end_link:
                raise StreamError("दोनों message links भेजना ज़रूरी है।")
            links = parse_batch_links(start_link, end_link)
        except asyncio.TimeoutError:
            await app.send_message(message.chat.id, "समय पूरा हो गया। `/batch` दोबारा चलाएँ।")
            return
        except StreamError as exc:
            await app.send_message(message.chat.id, f"Batch links सही नहीं हैं: {exc}")
            return

        try:
            destination_choice = await app.ask(
                message.chat.id,
                text="क्या सभी media किसी दूसरे chat में भेजने हैं? हाँ के लिए Y, नहीं के लिए N भेजें:",
                filters=reply_filter,
                timeout=120,
            )
        except asyncio.TimeoutError:
            await app.send_message(message.chat.id, "समय पूरा हो गया। `/batch` दोबारा चलाएँ।")
            return

        choice = (destination_choice.text or "").strip().lower()
        target_chat_id = None
        if choice in {"y", "yes"}:
            try:
                destination = await app.ask(
                    message.chat.id,
                    text=(
                        "Destination का public link या private message link भेजें।\n"
                        "उदाहरण: `https://t.me/channelname/123` या "
                        "`https://t.me/c/1234567890/123`\n"
                        "Bot को group में जोड़ें; user को पहले bot पर /start करना होगा; "
                        "channel में post permission चाहिए।"
                    ),
                    filters=reply_filter,
                    timeout=120,
                )
            except asyncio.TimeoutError:
                await app.send_message(message.chat.id, "समय पूरा हो गया। `/batch` दोबारा चलाएँ।")
                return
            destination_link = get_link(destination.text or "")
            if not destination_link:
                await app.send_message(message.chat.id, "कृपया सही Telegram destination link भेजें।")
                return
            try:
                destination_ref, _ = parse_link(destination_link)
            except StreamError as exc:
                await app.send_message(
                    message.chat.id,
                    f"यह direct chat/message link नहीं है: {exc}\n"
                    "Private invite link (`t.me/+...`) के बजाय private message link "
                    "`https://t.me/c/<chat_id>/<message_id>` भेजें।",
                )
                return
            try:
                destination_chat = await app.get_chat(destination_ref)
            except Exception as exc:
                await report_error(message, "batch destination validation", exc)
                await app.send_message(
                    message.chat.id,
                    "Bot इस destination को access नहीं कर पा रहा। Bot को group/channel में जोड़ें "
                    "और channel में post permission दें, फिर `/batch` दोबारा चलाएँ।",
                )
                return
            target_chat_id = destination_chat.id
        elif choice not in {"n", "no"}:
            await app.send_message(message.chat.id, "सिर्फ Y या N भेजें। `/batch` दोबारा चलाएँ।")
            return
    finally:
        batch_prompt_users.discard(user_id)

    userbot = None
    owned_userbot = False
    try:
        data = await get_data(user_id)

        if data and data.get("session"):
            session = data.get("session")
            try:
                userbot = Client(
                    ":userbot:",
                    api_id=API_ID,
                    api_hash=API_HASH,
                    session_string=session,
                )
                await userbot.start()
                owned_userbot = True
            except Exception:
                return await app.send_message(message.chat.id, "Your login expired ... /login again")
        else:
            if gnbot is None:
                return await app.send_message(
                    message.chat.id,
                    "Please /login first to save this content...",
                )
            userbot = gnbot

        users_loop[user_id] = True
        for index, link in enumerate(links):
            if not users_loop.get(user_id):
                break
            if index:
                sleep_msg = await app.send_message(
                    message.chat.id,
                    "FloodWait से बचने के लिए 10 सेकंड रुक रहा हूँ…",
                )
                await asyncio.sleep(10)
                await sleep_msg.delete()
            if not users_loop.get(user_id):
                break
            status = await app.send_message(message.chat.id, "मीडिया प्राप्त किया जा रहा है…")
            try:
                await get_msg(
                    userbot,
                    user_id,
                    status.id,
                    link,
                    0,
                    message,
                    target_chat_id=target_chat_id,
                )
            except Exception as exc:
                await report_error(message, "batch link retrieval", exc)
                await app.send_message(
                    message.chat.id,
                    f"इस link की media नहीं भेजी जा सकी:\n{link}\nError: {exc}",
                )
    except FloodWait as fw:
        await report_flood_wait(message, "batch link retrieval", fw.value)
        await app.send_message(
            message.chat.id,
            f"Telegram FloodWait: {fw.value} सेकंड बाद दोबारा कोशिश करें।",
        )
    except Exception as exc:
        await report_error(message, "batch link retrieval", exc)
        await app.send_message(message.chat.id, f"Error: {str(exc)}")
    finally:
        users_loop.pop(user_id, None)
        if owned_userbot and userbot is not None:
            try:
                await userbot.stop()
            except Exception as exc:
                await report_error(message, "batch user session shutdown", exc)


@app.on_message(filters.command("cancel"))
async def stop_batch(_, message):
    user_id = message.chat.id
    if user_id in users_loop:
        users_loop[user_id] = False
        await app.send_message(message.chat.id, "Batch processing stopped.")
    else:
        await app.send_message(message.chat.id, "No active batch processing to stop.")

