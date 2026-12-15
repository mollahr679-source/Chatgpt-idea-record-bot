
import os
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

TOKEN = os.getenv("BOT_TOKEN")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

user_data = {}
active_recordings = {}

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("🎬 Start Recording", callback_data="record")],
        [InlineKeyboardButton("📊 Status", callback_data="status")]
    ]

    await update.message.reply_text(
        "🎥 Welcome to Live Recorder Bot!\n\n"
        "Choose an option:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def record(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_data[update.effective_user.id] = {"step": "format"}

    keyboard = [
        [InlineKeyboardButton("M3U8", callback_data="m3u8")],
        [InlineKeyboardButton("MPD (DRM-free)", callback_data="mpd")]
    ]

    await update.effective_message.reply_text(
        "Select stream format:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    uid = query.from_user.id
    data = query.data

    if data == "record":
        await record(update, context)
        return

    if data == "status":
        status = "🔴 Recording" if uid in active_recordings else "⚪ Idle"
        await query.message.reply_text(status)
        return

    if data in ("m3u8", "mpd"):
        user_data[uid] = {"format": data, "step": "url"}
        await query.message.reply_text("🔗 Send your authorized stream URL:")
        return

async def receive_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid not in user_data:
        return

    data = user_data[uid]
    step = data["step"]
    value = update.message.text.strip()

    if step == "url":
        if not value.startswith("https://"):
            await update.message.reply_text("Please send a valid HTTPS URL.")
            return
        data["url"] = value
        data["step"] = "title"
        await update.message.reply_text("📝 Send recording title:")
        
    elif step == "title":
        data["title"] = value
        data["step"] = "duration"
        await update.message.reply_text("⏱ Send duration in minutes:")

    elif step == "duration":
        try:
            duration = int(value)
            if not 1 <= duration <= 60:
                raise ValueError
        except ValueError:
            await update.message.reply_text("Enter a duration from 1 to 60 minutes.")
            return

        data["duration"] = duration
        data["step"] = "confirm"

        await update.message.reply_text(
            f"📋 Recording Details\n\n"
            f"Format: {data['format']}\n"
            f"Title: {data['title']}\n"
            f"Duration: {duration} minutes\n\n"
            f"Recording execution will be added in the next version."
        )

async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid in active_recordings:
        await update.message.reply_text(
            "Stop request received."
        )
    else:
        await update.message.reply_text("No active recording.")

async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    msg = "🔴 Recording" if uid in active_recordings else "⚪ Idle"
    await update.message.reply_text(msg)

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_data.pop(update.effective_user.id, None)
    await update.message.reply_text("❌ Setup cancelled.")

def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN environment variable is missing.")

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("record", record))
    app.add_handler(CommandHandler("stop", stop))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("cancel", cancel))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, receive_message))

    print("Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
