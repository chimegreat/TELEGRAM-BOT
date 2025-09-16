from bot import tg_app
from telegram.ext import CommandHandler
from telegram import Update

async def start(update: Update, context):
    text = (
        f"Welcome to Cupay {update.effective_user.first_name}👋"
        "Would you like to generate a payment code?👉 /code"
    )
    await update.message.reply_text("Hello from FastAPI + PTB Webhook!")

tg_app.add_handler(CommandHandler("start", start))