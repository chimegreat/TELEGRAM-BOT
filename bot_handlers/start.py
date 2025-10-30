from telegram import Update
from telegram.ext import ContextTypes

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        f"👋 Welcome to CuPay, {update.effective_user.first_name}!\n\n"
        "⚡ With CuPay you can generate payment codes instantly.\n\n"
        "👉 Tap /code to create your own code."
    )

    # Example: define defaults in user_data
    context.user_data.setdefault("wallet_id", None)
    context.user_data.setdefault("amount", None)
    context.user_data.setdefault("user_id", None)
    context.user_data.setdefault("wallet_name", None)

    await update.message.reply_text(text)
