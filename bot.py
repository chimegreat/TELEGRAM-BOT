from telegram.ext import Application, CommandHandler, MessageHandler, filters, CallbackQueryHandler
from config import BOT_TOKEN
import logging
from bot_handlers.start import start
from bot_handlers.code import User_id, handle_message, code_entry_point, start_pin, cancel_wallet_login, pin_handler, amount_handler, start_amount


# Create bot application
tg_app = Application.builder().token(BOT_TOKEN).build()


# logging.basicConfig(
#     format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
#     level=logging.INFO
# )
# logger = logging.getLogger(__name__)


# # Error Handler
# # ==========================
# async def error_handler(update, context):
#     logger.error("Exception occurred while handling update", exc_info=context.error)



# Register handlers
tg_app.add_handler(CommandHandler("start", start))
tg_app.add_handler(CommandHandler("code",  code_entry_point))
tg_app.add_handler(CallbackQueryHandler(code_entry_point, pattern=r"code_entry_point"))
# tg_app.add_handler(CallbackQueryHandler(start_wallet_id, pattern=r"start_wallet_id"))
tg_app.add_handler(CallbackQueryHandler(User_id, pattern=r"user_id_*"))
tg_app.add_handler(CallbackQueryHandler(start_pin, pattern=r"start_pin$"))
tg_app.add_handler(CallbackQueryHandler(cancel_wallet_login, pattern=r"cancel_wallet_login$"))
tg_app.add_handler(CallbackQueryHandler(start_amount, pattern=r"start_amount$"))
tg_app.add_handler(MessageHandler(filters.TEXT, handle_message))


# PIN
tg_app.add_handler(CallbackQueryHandler(pin_handler, pattern=r"pin_"))

# Amount
tg_app.add_handler(CallbackQueryHandler(amount_handler, pattern=r"amount_"))