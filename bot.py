from telegram.ext import Application, CommandHandler, MessageHandler, filters, CallbackQueryHandler
from config import BOT_TOKEN
from bot_handlers.start import start
from bot_handlers.code import wallet_id_handler, start_wallet_id, code_entry_point


# Create bot application
tg_app = Application.builder().token(BOT_TOKEN).build()

# Register handlers
tg_app.add_handler(CommandHandler("start", start))
tg_app.add_handler(CommandHandler("code",  code_entry_point))
tg_app.add_handler(CallbackQueryHandler(start_wallet_id, pattern=r"start_wallet_id"))
tg_app.add_handler(CallbackQueryHandler(wallet_id_handler, pattern=r"walletId_*"))

