
import os
import logging
import requests

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

BOT_TOKEN = os.getenv("BOT_TOKEN")
GH_TOKEN = os.getenv("GH_TOKEN")
GH_REPO = os.getenv("GH_REPO")

logging.basicConfig(level=logging.INFO)

sessions = {}

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🎬 LIVE RECORDER BOT\n\n"
        "/record - New recording\n"
        "/status - Status\n"
        "/stop - Stop request\n"
        "/cancel - Cancel setup"
    )

async def record(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    sessions[uid] = {"step": "format"}

    keyboard = [
        [InlineKeyboardButton("M3U8", callback_data="m3u8")],
        [InlineKeyboardButton("MPD (DRM-free)", callback_data="mpd")]
    ]

    await update.message.reply_text(
        "Select stream format:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def choose(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()

    uid = q.from_user.id

    if uid not in sessions:
        return

    sessions[uid]["format"] = q.data
    sessions[uid]["step"] = "url"

    await q.message.reply_text("Send authorized stream URL:")

async def receive(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id

    if uid not in sessions:
        return

    s = sessions[uid]
    value = update.message.text.strip()

    if s["step"] == "url":
        if not value.startswith("https://"):
            await update.message.reply_text("Send a valid HTTPS URL.")
            return

        s["url"] = value
        s["step"] = "title"
        await update.message.reply_text("Send recording title:")

    elif s["step"] == "title":
        s["title"] = value
        s["step"] = "duration"
        await update.message.reply_text("Send duration in minutes (1-60):")

    elif s["step"] == "duration":
        try:
            duration = int(value)
            if not 1 <= duration <= 60:
                raise ValueError
        except ValueError:
            await update.message.reply_text("Enter 1-60 minutes.")
            return

        s["duration"] = duration
        s["step"] = "confirm"

        keyboard = [[
            InlineKeyboardButton("Confirm", callback_data="confirm"),
            InlineKeyboardButton("Cancel", callback_data="cancel")
        ]]

        await update.message.reply_text(
            f"Title: {s['title']}\n"
            f"Format: {s['format']}\n"
            f"Duration: {duration} minutes\n\n"
            "Confirm recording setup?",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

async def confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()

    uid = q.from_user.id
    s = sessions.get(uid)

    if not s or s.get("step") != "confirm":
        return

    if q.data == "cancel":
        sessions.pop(uid, None)
        await q.message.reply_text("Setup cancelled.")
        return

    if not GH_TOKEN or not GH_REPO:
        await q.message.reply_text("GitHub configuration missing.")
        return

    await q.message.reply_text(
        "Configuration received. Recording runner integration "
        "is not installed yet."
    )

async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Recorder status: Runner integration pending."
    )

async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Stop control integration is pending."
    )

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    sessions.pop(update.effective_user.id, None)
    await update.message.reply_text("Setup cancelled.")

def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN missing")

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("record", record))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("stop", stop))
    app.add_handler(CommandHandler("cancel", cancel))

    app.add_handler(CallbackQueryHandler(
        choose, pattern="^(m3u8|mpd)$"
    ))
    app.add_handler(CallbackQueryHandler(
        confirm, pattern="^(confirm|cancel)$"
    ))

    app.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND, receive
    ))

    app.run_polling()

if __name__ == "__main__":
    main()
