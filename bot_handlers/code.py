from telegram.ext import CommandHandler, ContextTypes, CallbackQueryHandler
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo


def wallet_keypad(input_value: str = ""):
    keypad = [
        [InlineKeyboardButton(str(i), callback_data=f'walletId_{input_value}{i}') for i in range(1, 4)],
        [InlineKeyboardButton(str(i), callback_data=f'walletId_{input_value}{i}') for i in range(4, 7)],
        [InlineKeyboardButton(str(i), callback_data=f'walletId_{input_value}{i}') for i in range(7, 10)],
        [
            InlineKeyboardButton("⬅️ Back", callback_data="walletId_back"),
            InlineKeyboardButton("0", callback_data=f'walletId_{input_value}0'),
            InlineKeyboardButton("❌ Clear", callback_data=f'walletId_{input_value}_clear'),
        ],
    ]
    return keypad


# Show keypad with current input
async def wallet_id_handler(update: Update, context: ContextTypes.DEFAULT_TYPE, text=None):
    query = update.callback_query
    data = query.data

    input_value = ""

    if data.startswith("walletId_"):
        parts = data.split("_")
        if "back" in parts:
            return await code_entry_point(update, context)

        elif "clear" in parts:
            # Drop last character from before `_clear`
            input_value = parts[1][:-1]

        else:
            input_value = parts[1]

    keypad = wallet_keypad(input_value)

    display_text = f"{text or 'Enter your wallet ID using the keypad:'}\n\nCurrent input: <code>{input_value}</code>"

    await query.edit_message_text(
        text=display_text,
        reply_markup=InlineKeyboardMarkup(keypad),
        parse_mode="HTML"
    )


# Entry point (/code command)
async def code_entry_point(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "<s>Sport Code</s> ke?, <b>Cu Pay Code</b> jor👍\n\n"
        "⚡ Pay anywhere and anytime with just one code.\n\n"
        "Pick your move 👇"
    )

    buttons = [
        [InlineKeyboardButton("💰 Login to Wallet", callback_data="start_wallet_id")],
        [InlineKeyboardButton("👝 Create New Wallet-1", web_app=WebAppInfo(url="https://covenantpay.breezepay.io/"))],
        [InlineKeyboardButton("👝 Create New Wallet-2", url="https://covenantpay.breezepay.io/")]
    ]

    if update.callback_query:
        await update.callback_query.edit_message_text(
            text=text,
            reply_markup=InlineKeyboardMarkup(buttons),
            parse_mode="HTML"
        )
    else:
        await update.message.reply_text(
            text=text,
            reply_markup=InlineKeyboardMarkup(buttons),
            parse_mode="HTML"
        )


# Start wallet ID entry
async def start_wallet_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query

    text = "Enter your wallet ID using the keypad:"
    keypad = wallet_keypad()

    reply_markup = InlineKeyboardMarkup(keypad)
    await query.edit_message_text(text=text, reply_markup=reply_markup)
