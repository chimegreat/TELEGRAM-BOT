from telegram.ext import CommandHandler, ContextTypes, CallbackQueryHandler
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup


# Function to show the keypad
async def walletId_keypad(update: Update, context: ContextTypes.DEFAULT_TYPE, text=None):
    query = update.callback_query

    # Default text
    text = text or "Enter your wallet ID using the keypad:"

    # Extract current input from callback data
    data_parts = query.data.split('_')
    input_value = data_parts[1] if len(data_parts) > 1 else ""


    # Handle clear (delete last digit)
    if "clear" in query.data:
        input_value = input_value[:-1]

    # Build keypad layout
    keypad = [
        [InlineKeyboardButton(str(i), callback_data=f'walletId_{input_value}{i}') for i in range(1, 4)],
        [InlineKeyboardButton(str(i), callback_data=f'walletId_{input_value}{i}') for i in range(4, 7)],
        [InlineKeyboardButton(str(i), callback_data=f'walletId_{input_value}{i}') for i in range(7, 10)],
        [
            # InlineKeyboardButton("Cancel", callback_data='walletId_cancel'),
            InlineKeyboardButton("0", callback_data=f'walletId_{input_value}0'),
            InlineKeyboardButton("Clear", callback_data=f'walletId_{input_value}_clear')
        ],
    ]

    # Show current input above the keypad
    display_text = f"{text}\n\nCurrent input: `{input_value}`"
    reply_markup = InlineKeyboardMarkup(keypad)

    await query.edit_message_text(text=display_text, reply_markup=reply_markup, parse_mode="Markdown")


# Command to start wallet ID entry
async def start_wallet_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = "Enter your wallet ID using the keypad:"
    keypad = [
        [InlineKeyboardButton(str(i), callback_data=f'walletId_{i}') for i in range(1, 4)],
        [InlineKeyboardButton(str(i), callback_data=f'walletId_{i}') for i in range(4, 7)],
        [InlineKeyboardButton(str(i), callback_data=f'walletId_{i}') for i in range(7, 10)],
        [
            # InlineKeyboardButton("Cancel", callback_data='walletID_cancel'),
            InlineKeyboardButton("0", callback_data='walletId_0'),
            InlineKeyboardButton("Clear", callback_data='walletId__clear')
        ],
    ]

    reply_markup = InlineKeyboardMarkup(keypad)
    await update.message.reply_text(text=text, reply_markup=reply_markup)


# Handler for wallet ID input
async def wallet_id_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await walletId_keypad(update, context)


# Register handlers
def register_handlers(application):
    application.add_handler(CommandHandler("walletid", start_wallet_id))
    application.add_handler(CallbackQueryHandler(wallet_id_handler, pattern=r"walletId_*"))
    application.add_handler(CallbackQueryHandler(lambda u, c: u.callback_query.edit_message_text("Cancelled."), pattern="^cancel$"))
