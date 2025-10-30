from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from telegram.ext import CommandHandler, CallbackQueryHandler, ContextTypes
from telegram.error import BadRequest

from services.encrpytionservice import EncryptionHelper
from config import USER, KEY, IV, Auth_key, api_key, USER_PIN, GENERATE_CODE, CHANNEL_CODE

import uuid
import httpx
import re
import logging

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)  # or DEBUG in dev only

EMAIL_REGEX = re.compile(r"[^@]+@[^@]+\.[^@]+")



headers = {
    "Ocp-Apim-Subscription-Key": api_key,
    "Authorization": Auth_key
}

def build_keypad(input_value: str = "", prefix: str = "", max_digits: int = 10):
    
    return [
        [InlineKeyboardButton(str(i), callback_data=f"{prefix}_add_{input_value}{i}") for i in range(1, 4)],
        [InlineKeyboardButton(str(i), callback_data=f"{prefix}_add_{input_value}{i}") for i in range(4, 7)],
        [InlineKeyboardButton(str(i), callback_data=f"{prefix}_add_{input_value}{i}") for i in range(7, 10)],
        [
            
            InlineKeyboardButton("0", callback_data=f"{prefix}_add_{input_value}0"),
            InlineKeyboardButton("❌ Clear", callback_data=f"{prefix}_clear"),
            InlineKeyboardButton("✅ Submit", callback_data=f"{prefix}_enter")
        ]
    ]


def parse_callback_data(data: str):
    """
    Safely parse callback_data strings in the format:
    "{prefix}_{action}_{value?}"
    """
    try:
        parts = data.split("_", 2)  # only split into 3 max
        prefix = parts[0] if len(parts) > 0 else None
        action = parts[1] if len(parts) > 1 else None
        value = parts[2] if len(parts) > 2 else None
        return prefix, action, value
    except Exception:
        return None, None, None


async def generic_input_handler(
    update: Update, 
    context: ContextTypes.DEFAULT_TYPE, 
    prefix: str, 
    max_digits: int, 
    prompt_text: str, 
    on_submit_callback
):
    query = update.callback_query
    data = query.data

    # Get current input value from user_data
    current_value = context.user_data.get(prefix, "")

    # ✅ Use safe parser
    prefix_val, action, value = parse_callback_data(data)

    # Ensure prefix matches expected
    if prefix_val != prefix:
        await query.answer("⚠️ Invalid action detected!", show_alert=True)
        return

    # Actions
    if action == "add":
        new_digit = value[-1] if value else ""
        if new_digit and (max_digits == 0 or len(current_value) < max_digits):
            current_value += new_digit

    elif action == "clear":
        current_value = current_value[:-1]

    elif action == "enter":
        if max_digits == 0 or len(current_value) == max_digits:
            await on_submit_callback(update, context, current_value)
            return
        else:
            await query.answer(f"❌ Input must be exactly {max_digits} digits!", show_alert=True)

    # Save updated input
    context.user_data[prefix] = current_value

    # Build keypad
    keypad = build_keypad(current_value, prefix, max_digits)
    reply_markup = InlineKeyboardMarkup(keypad)

    # Display updated message
    display_text = (
        f"{prompt_text}\n\n"
        f"Current input: <code>{current_value or '(empty)'}</code>"
    )

    await query.edit_message_text(
        text=display_text,
        reply_markup=reply_markup,
        parse_mode="HTML"
    )

   
# --- PIN ---
async def pin_submit(update: Update, context: ContextTypes.DEFAULT_TYPE, pin: str):
    query = update.callback_query
    await query.answer()
    await submit_pin_to_api(update, context, pin)


async def pin_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await generic_input_handler(
        update, context,
        prefix="pin",
        max_digits=4,
        prompt_text="🔐 Enter your 4-digit PIN to confirm and secure this transaction:",
        on_submit_callback=pin_submit
    )


# --- Amount ---
async def amount_submit(update: Update, context: ContextTypes.DEFAULT_TYPE, amount: str):
    query = update.callback_query
    await query.answer()
    context.user_data["amount"] = amount


    await query.edit_message_text(
        text=f" Enter pin to complete <b>₦{amount}</b> transaction ",
        parse_mode="HTML",
         reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🔐 Enter Pin", callback_data="start_pin")]
        ])

    )

async def amount_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await generic_input_handler(
        update, context,
        prefix="amount",
        max_digits=0,  # Unlimited digits
        prompt_text="Please enter the amount for this transaction:",
        on_submit_callback=amount_submit
    )


# Entry point (/code command)
async def code_entry_point(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "<b>👋 Welcome to CuPay!</b>\n\n"

"⚡ <i>Fast, secure, and easy</i> payments for your school deliveries.\n\n " 
"Pay anywhere, anytime — all with just <b> one unique code</b>. \n\n "

"What would you like to do today? 👇"

    )

    buttons = [
        [InlineKeyboardButton("💰 Login to Wallet", callback_data="user_id")],
        [InlineKeyboardButton("👝 Create New Wallet-1", web_app=WebAppInfo(url="https://covenantpay.breezepay.io/"))],
        # [InlineKeyboardButton("👝 Create New Wallet-2", url="https://covenantpay.breezepay.io/")]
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


# ENTER PIN
async def start_pin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    context.user_data["pin"] = "" 
    text = f"🔐 Enter your 4-digit PIN to confirm and secure this transaction. \n\n <i>(Your PIN is encrypted and safe.)</i>"
    keypad = build_keypad("", prefix="pin", max_digits=4)
    await query.edit_message_text(text=text, reply_markup=InlineKeyboardMarkup(keypad), parse_mode="HTML")

# ENTER AMOUNT

async def start_amount(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    context.user_data["amount"] = "" 
    text =(f"💰 Please enter the amount for this transaction:\n\n <b>Only numbers, no symbols</b>") 
   
    keypad = build_keypad("", prefix="amount", max_digits=0)
    await query.edit_message_text(text=text, reply_markup=InlineKeyboardMarkup(keypad), parse_mode="HTML")

    
# Cancel process
async def cancel_wallet_login(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    await query.edit_message_text(
        text="❌ Wallet login process has been cancelled.",
        parse_mode="HTML"
    )


def generate_transaction_ref():
    # Generate a UUID4 and take only the first 24 characters
    return uuid.uuid4().hex[:12]

logger.info("Generated test transaction ref (len=%d)", len(generate_transaction_ref()))



async def submit_pin_to_api(update: Update, context: ContextTypes.DEFAULT_TYPE, pin: str):
    key = KEY
    iv = IV

    query = update.callback_query
    if query:
        await query.answer()
    else:
        query = None

    # Encrypt the PIN
    encrypted_pin = EncryptionHelper.encrypt(key, iv, pin)

    if not encrypted_pin:
        await safe_reply(update, "❌ Failed to encrypt PIN. Please try again. \n Tap /code to restart")
        return

    logger.info("Encrypted PIN generated (len=%d)", len(encrypted_pin))
    print(encrypted_pin)
    print("wallet name : ",context.user_data.get("wallet_name"))
    print("wallet id", context.user_data.get("wallet_id"))
    print("amount", context.user_data.get("amount"))
    # Prepare payload for PIN verification
    payload = {
        "merchant_code": "COVENANT",
        "user_id": context.user_data.get("user_id"),
        "pin": encrypted_pin
    }


    # Create async client
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            # --- Step 1: Verify PIN ---
            response = await client.post(USER_PIN, json=payload, headers=headers)
            response.raise_for_status()  # Raise error for 4xx/5xx
            data = response.json()
        except httpx.RequestError as e:
            await safe_reply(update, "❌ Network error. Please check your connection and try again. \n Tap /code to restart")
            print(f"Network error while verifying PIN: {e}")
            return
        except httpx.HTTPStatusError as e:
            await safe_reply(update, "❌ Server returned an error while verifying PIN. \n Tap /code to restart")
            print(f"Server error: {e}")
            return
        except ValueError as e:
            await safe_reply(update, "❌ Invalid response received from the server. \n Tap /code to restart")
            print(f"Invalid JSON: {e}")
            return


    print("response : ",data.get('response_message'))
    # --- Step 2: Handle PIN verification result ---
    if data.get("response_code") != "00":
        await safe_reply(
            update,
            "❌ Invalid PIN!\nClick on Proceed to continue.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("⏭ Proceed", callback_data="code_entry_point")]
            ])
        )
        return

    # --- Step 3: Proceed with transaction ---
    TRANSACTION_REF = generate_transaction_ref()
    print("wallet id", context.user_data.get("wallet_id"))
    print("amount", context.user_data.get("amount"))
    transaction_payload = { 
        "account_number": context.user_data.get("wallet_id"),
        "amount": context.user_data.get("amount"),
        "channel_code": CHANNEL_CODE,
        "phone_no": "",
        "transaction_ref": TRANSACTION_REF,
        "transaction_type": "WEB"
    }


    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            response = await client.post(GENERATE_CODE, json=transaction_payload, headers=headers)
            response.raise_for_status()
            transaction_data = response.json()
        except httpx.RequestError as e:
            await safe_reply(update, "❌ Network error during transaction. Please try again later. \n Tap /code to restart ")
            logger.error("Transaction network error: %s", e)
            return
        except httpx.HTTPStatusError as e:
            await safe_reply(update, "❌ Server error during transaction. Please try again later. \n Tap /code to restart")
            logger.error("Transaction server error: %s", e)
            return
        except ValueError as e:
            await safe_reply(update, "❌ Invalid response from transaction server. \n Tap /code to restart")
            logger.error("Invalid JSON in transaction response: %s", e)
            return
        logger.info("PIN verification response keys: %s", list(data.keys()))

    # --- Step 4: Finalize and send code ---
    code = (
        transaction_data
        .get('response_data', {})
        .get('payment_code')
    )
    error = (
        transaction_data
        .get('response_message')
        )
    
    if transaction_data.get("response_code") == "00" and code:
        await safe_reply(update, f"🎉 Success! \n\n Dear <b>{context.user_data.get('wallet_name')}</b>\n\n  Your secure CuPay Code is:<code>{code}</code>\n\n Use this code to complete your school delivery payment. 🛒")
    else:
        await safe_reply(update, f"❌ Transaction failed! \n\n Reason: <b>{error}.</b> \n  Tap /code to start over.")


# user log in
async def User_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query:
        await query.answer()  # ✅ stop the spinning "loading" state
    
    await safe_reply(
        update,
        "<b>👋 Welcome back!</b>\n\n Please enter your <b>registered email address</b> to log in securely. ✉️"
    )
   
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        if not update.message or not update.message.text:
            await safe_reply(update, "⚠️ Please send a valid email address as plain text.")
            return

        text: str = update.message.text.strip()

        if not EMAIL_REGEX.match(text):
            await safe_reply(update, f"❌ Invalid email format: <code>{text}</code>\n\nPlease enter a valid registered email address.")
            return

        user_email: str = text
        response: str = await handle_response(update, context, user_email)

        if response:
            await safe_reply(update, response)

    except Exception as e:
        # Catch any unexpected production errors
        print(f"❌ Error in handle_message: {e}")
        await safe_reply(update, "⚠️ An unexpected error occurred. Please try again later.")



async def handle_response(update: Update, context: ContextTypes.DEFAULT_TYPE, user_email):

#     # If this came from a button click
    if update.callback_query:
        query = update.callback_query
        await query.answer()
        target = query.message
    else:
#         # If it came from a normal message
        target = update.message
   
    payload = {
        "user_id": user_email,
        "merchant_code":"COVENANT"
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            # Make non-blocking API call
            response = await client.post(f"{USER}", json=payload, headers=headers)
            response.raise_for_status()  # Raises HTTPStatusError for 4xx/5xx responses

            # Safely parse JSON
            data = response.json()
            accounts = data.get('response_data', {}).get('accounts', [])

            if not accounts:
                print("⚠️ No accounts found in response.")
                await target.reply_text(
                    "❌ No account linked to this email.  \n\n Tap /code try again."
                )
                return
            first_account = accounts[0]
            context.user_data["wallet_name"] = first_account.get("wallet_name", "Unknown Wallet")
            context.user_data["wallet_id"] = first_account.get("wallet_id")
            context.user_data["user_id"] = user_email


        except httpx.RequestError as e:
            print(f"Network error during validation: {e}")
            await safe_reply(update, "❌ Network error while processing the validation. Tap /code try again.")
            return

        except httpx.HTTPStatusError as e:
            print(f"Server returned an error: {e}")
            await safe_reply(update, "❌ Server error while generating CuPay code. Tap /code try again.")
            return

        except ValueError as e:
            print(f"Invalid JSON from API: {e}")
            await safe_reply(update, "❌ Received invalid data from the server. Tap /code try again.")
            return

    print("Transaction data:", data)

    # --- Validate response structure safely ---
    response_code = data.get("response_code")

    if response_code == "00" :
        await safe_reply(
            update,
        text=f"✅ Login successful! \n\n Wallet found: <b>{context.user_data.get('wallet_name')}</b> 👝\n Next, enter the <b>amount you’d like to pay</b>. 💵",
        
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("💵 Enter amount", callback_data="start_amount")]
        ]  )          
            )
        return
    else:
        await safe_reply(
            text=f"❌ Invalid email <code>{user_email}</code> submitted!\nClick on Proceed to continue 😎.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("⏭ Proceed", callback_data="code_entry_point")]
            ])
        )


async def safe_reply(update, text, reply_markup=None, parse_mode="HTML"):
    try:
        if update.message:
            await update.message.reply_text(
                text=text,
                reply_markup=reply_markup,
                parse_mode=parse_mode
            )
        elif update.callback_query:
            await update.callback_query.edit_message_text(
                text=text,
                reply_markup=reply_markup,
                parse_mode=parse_mode
            )
    except BadRequest as e:
        if "message is not modified" in str(e):
            # Just ignore this instead of hanging
            return
        raise
