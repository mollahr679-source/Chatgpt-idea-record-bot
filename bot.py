
import os
import logging
import asyncio
import requests

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ContextTypes, filters
)

TOKEN = os.getenv("BOT_TOKEN")
GH_TOKEN = os.getenv("GH_TOKEN")
GH_REPO = os.getenv("GH_REPO")
WORKFLOW = "recorder.yml"
BRANCH = "main"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

user_data = {}

def github_request(method, endpoint, payload=None):
    if not GH_TOKEN or not GH_REPO:
        raise RuntimeError("GH_TOKEN or GH_REPO missing")

    url = f"https://api.github.com/repos/{GH_REPO}/{endpoint}"
    headers = {
        "Authorization": f"Bearer {GH_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28"
    }

    response = requests.request(
        method, url, headers=headers,
        json=payload, timeout=30
    )
    response.raise_for_status()

    if response.content:
        return response.json()
    return None


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("🎬 Start Recording", callback_data="record")],
        [InlineKeyboardButton("📊 Status", callback_data="status")]
    ]

    await update.message.reply_text(
        "🎥 LIVE RECORDER BOT\n\nChoose an option:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def record(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    user_data[uid] = {"step": "format"}

    keyboard = [
        [InlineKeyboardButton("M3U8", callback_data="m3u8")],
        [InlineKeyboardButton("MPD (DRM-free)", callback_data="mpd")]
    ]

    await update.effective_message.reply_text(
        "Select stream format:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def dispatch_recording(data, chat_id):
    inputs = {
        "title": data["title"],
        "format": data["format"],
        "stream_url": data["url"],
        "duration": str(data["duration"]),
        "chat_id": str(chat_id)
    }

    payload = {
        "ref": BRANCH,
        "inputs": inputs
    }

    await asyncio.to_thread(
        github_request,
        "POST",
        f"actions/workflows/{WORKFLOW}/dispatches",
        payload
    )


async def get_active_run():
    result = await asyncio.to_thread(
        github_request,
        "GET",
        f"actions/workflows/{WORKFLOW}/runs?per_page=10"
    )

    runs = result.get("workflow_runs", [])

    for run in runs:
        if run.get("status") in ("queued", "in_progress"):
            return run

    return None


async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    uid = query.from_user.id
    choice = query.data

    if choice == "record":
        await record(update, context)
        return

    if choice == "status":
        try:
            run = await get_active_run()
            if run:
                await query.message.reply_text(
                    f"🔴 Runner: {run['status']}\n"
                    f"Run ID: {run['id']}"
                )
            else:
                await query.message.reply_text("⚪ No active recording job.")
        except Exception as e:
            logger.exception(e)
            await query.message.reply_text("GitHub status check failed.")
        return

    if choice in ("m3u8", "mpd"):
        user_data[uid] = {"format": choice, "step": "url"}
        await query.message.reply_text(
            "🔗 Send your authorized HTTPS stream URL:"
        )
        return

    if choice == "confirm":
        data = user_data.get(uid)

        if not data or data.get("step") != "confirm":
            await query.message.reply_text("Setup expired. Send /record again.")
            return

        try:
            await dispatch_recording(data, query.message.chat_id)
            user_data.pop(uid, None)
            await query.message.reply_text(
                "✅ Recording job request sent to GitHub Actions!\n"
                "The runner must be configured before actual recording starts."
            )
        except Exception as e:
            logger.exception(e)
            await query.message.reply_text(
                "❌ Could not start GitHub Actions.\n"
                "Check GH_TOKEN, GH_REPO and workflow permissions."
            )
        return

    if choice == "cancel_setup":
        user_data.pop(uid, None)
        await query.message.reply_text("❌ Setup cancelled.")


async def receive_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id

    if uid not in user_data:
        return

    data = user_data[uid]
    value = (update.message.text or "").strip()

    if data["step"] == "url":
        if not value.startswith("https://"):
            await update.message.reply_text("Please send a valid HTTPS URL.")
            return

        data["url"] = value
        data["step"] = "title"
        await update.message.reply_text("📝 Send recording title:")

    elif data["step"] == "title":
        if not value or len(value) > 80:
            await update.message.reply_text("Title must be 1-80 characters.")
            return

        data["title"] = value
        data["step"] = "duration"
        await update.message.reply_text(
            "⏱ Send duration in minutes (1-360):"
        )

    elif data["step"] == "duration":
        try:
            duration = int(value)
            if not 1 <= duration <= 360:
                raise ValueError
        except ValueError:
            await update.message.reply_text(
                "Enter a number from 1 to 360."
            )
            return

        data["duration"] = duration
        data["step"] = "confirm"

        keyboard = [
            [InlineKeyboardButton("✅ Confirm", callback_data="confirm")],
            [InlineKeyboardButton("❌ Cancel", callback_data="cancel_setup")]
        ]

        await update.message.reply_text(
            f"📋 Recording Details\n\n"
            f"Title: {data['title']}\n"
            f"Format: {data['format']}\n"
            f"Duration: {duration} minutes\n\n"
            "Confirm setup?",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        run = await get_active_run()
        if run:
            await update.message.reply_text(
                f"🔴 Runner: {run['status']}\nRun ID: {run['id']}"
            )
        else:
            await update.message.reply_text("⚪ No active recording job.")
    except Exception as e:
        logger.exception(e)
        await update.message.reply_text("GitHub status check failed.")


async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        run = await get_active_run()

        if not run:
            await update.message.reply_text("⚪ No active runner found.")
            return

        run_id = run["id"]

        await asyncio.to_thread(
            github_request,
            "POST",
            f"actions/runs/{run_id}/cancel"
        )

        await update.message.reply_text("🛑 Stop request sent to GitHub Actions.")

    except Exception as e:
        logger.exception(e)
        await update.message.reply_text("Could not send stop request.")


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_data.pop(update.effective_user.id, None)
    await update.message.reply_text("❌ Setup cancelled.")


def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN missing")

    if not GH_TOKEN or not GH_REPO:
        raise RuntimeError("GH_TOKEN or GH_REPO missing")

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("record", record))
    app.add_handler(CommandHandler("stop", stop))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("cancel", cancel))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, receive_message)
    )

    print("Bot is running...")
    app.run_polling()


if __name__ == "__main__":
    main()
