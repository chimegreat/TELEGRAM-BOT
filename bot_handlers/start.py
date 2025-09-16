from telegram.ext import CommandHandler
from telegram import Update

async def start(update: Update, context):
    text = (
        f"Welcome to Cupay {update.effective_user.first_name}👋\n"
        "Would you like to generate a payment code?👉 /code"
    )
    await update.message.reply_text(text)

