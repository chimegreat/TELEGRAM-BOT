from telegram.ext import CommandHandler
from telegram import Update

async def start(update: Update, context):
    text = (
        f"👋 Welcome to CuPay, {update.effective_user.first_name}!\n\n"
        "⚡ With CuPay you can generate payment codes instantly.\n\n"
        "👉 Tap /code to create your own code."
    )
    await update.message.reply_text(text)
