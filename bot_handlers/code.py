from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from telegram.ext import CommandHandler, CallbackQueryHandler, ContextTypes
from telegram.error import BadRequest

from services.encrpytionservice import EncryptionHelper
from config import USER, KEY, IV, Auth_key, api_key, USER_PIN, GENERATE_CODE, CHANNEL_CODE

import uuid
import httpx
import re
import logging
import asyncio
import time

# ==========================================================
# 🔐 LOGGING CONFIGURATION (File + Console)
# ==========================================================


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

logger = logging.getLogger(__name__)

# Console Handler
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.DEBUG)

# # Log Format
# formatter = logging.Formatter(
#     "%(asctime)s | %(levelname)s | %(name)s | %(funcName)s | Line %(lineno)d | %(message)s"
# )
# # file_handler.setFormatter(formatter)
# console_handler.setFormatter(formatter)

if not logger.hasHandlers():
    # logger.addHandler(file_handler)
    logger.addHandler(console_handler)


EMAIL_REGEX = re.compile(r"[^@]+@[^@]+\.[^@]+")

headers = {
    "Ocp-Apim-Subscription-Key": api_key,
    "Authorization": Auth_key
}

# 🔐 Global user locks (timestamp-based)
# user_locks[user_id] = {"timestamp": float}
user_locks = {}
LOCK_TIMEOUT = 30  # Reduced from 60 to 30 seconds


def get_user_id(update: Update = None, context: ContextTypes.DEFAULT_TYPE = None):
    """Safely obtain a user_id from update or context."""
    if update and getattr(update, "effective_user", None):
        return update.effective_user.id
    if context and hasattr(context, "_user_id_and_data"):
        try:
            return getattr(context, "_user_id_and_data")[0]
        except Exception:
            return None
    return None


def is_user_locked(user_id: int) -> bool:
    """Return True if user is currently locked (and not expired)."""
    if user_id is None:
        return False
    entry = user_locks.get(user_id)
    if not entry:
        return False
    elapsed = time.time() - entry.get("timestamp", 0)
    if elapsed > LOCK_TIMEOUT:
        # expired — cleanup
        user_locks.pop(user_id, None)
        logger.info(f"[locks] expired lock for {user_id} cleaned up (elapsed {elapsed:.1f}s)")
        return False
    logger.debug(f"[locks] user {user_id} lock check -> {'locked' if entry else 'free'}")
    return True


def set_user_lock(user_id: int):
    """Place a lock for this user with a timestamp."""
    if user_id is None:
        return
    user_locks[user_id] = {"timestamp": time.time()}
    logger.info(f"[locks] set lock for user {user_id}")


def pop_user_lock(user_id: int):
    """Remove lock immediately (if present)."""
    if user_id is None:
        return
    user_locks.pop(user_id, None)
    logger.info(f"[locks] removed lock for user {user_id}")


def build_keypad(input_value: str = "", prefix: str = "", max_digits: int = 10, disabled: bool = False, processing_label: str = "⏳ Processing..."):
    def make_btn(text, data):
        if disabled:
            return InlineKeyboardButton(processing_label, callback_data="ignore")
        return InlineKeyboardButton(text, callback_data=data)
    return [
        [make_btn(str(i), f"{prefix}_add_{input_value}{i}") for i in range(1, 4)],
        [make_btn(str(i), f"{prefix}_add_{input_value}{i}") for i in range(4, 7)],
        [make_btn(str(i), f"{prefix}_add_{input_value}{i}") for i in range(7, 10)],
        [
            make_btn("0", f"{prefix}_add_{input_value}0"),
            make_btn("❌ Clear", f"{prefix}_clear"),
            make_btn("✅ Submit", f"{prefix}_enter")
        ]
    ]


def processing_markup():
    return InlineKeyboardMarkup([[InlineKeyboardButton("⏳ Processing...", callback_data="ignore")]])


def parse_callback_data(data: str):
    try:
        parts = data.split("_", 2)
        prefix = parts[0] if len(parts) > 0 else None
        action = parts[1] if len(parts) > 1 else None
        value = parts[2] if len(parts) > 2 else None
        # logger.debug(f"Parsed callback data -> prefix={prefix}, action={action}, value={value}")
        return prefix, action, value
    except Exception:
        logger.exception(f"Error parsing callback data: {e}")
        return None, None, None

async def engage_user_lock(update: Update, context: ContextTypes.DEFAULT_TYPE): 
    """Lock UI and globally prevent concurrent transactions (timestamp-based)."""
    user_id = get_user_id(update, context)
    if is_user_locked(user_id):
        logger.warning(f"User {user_id} attempted new transaction while locked.")
        await safe_reply(update, "⏳ You already have a transaction in progress. Please wait...")
        return False

    # Engage local + global locks
    context.user_data["is_processing"] = True
    set_user_lock(user_id)

    # UI update: show processing spinner
    if update.callback_query:
        try:
            await update.callback_query.edit_message_reply_markup(processing_markup())
        except BadRequest:
            try:
                await update.callback_query.answer()
            except Exception:
                pass
    else:
        try:
            sent = await update.message.reply_text("⏳ Processing...", reply_markup=processing_markup())
            context.user_data["processing_message_id"] = sent.message_id
        except Exception:
            pass
    return True


async def release_user_lock(context: ContextTypes.DEFAULT_TYPE, user_id: int = None, update: Update = None):
    """Manually release both local and global locks and remove processing message."""
    try:
        context.user_data["is_processing"] = False
    except Exception:
        pass

    # Try to get user_id from context if not provided
    if user_id is None:
        user_id = get_user_id(update, context)

    if user_id is not None:
        pop_user_lock(user_id)

    # ✅ Remove "Processing..." message from chat if exists
    try:
        msg_id = context.user_data.pop("processing_message_id", None)
        if msg_id and update and update.effective_chat:
            await context.bot.delete_message(chat_id=update.effective_chat.id, message_id=msg_id)
    except Exception as e:
        logger.warning(f"Failed to delete processing message: {e}")



async def generic_input_handler(update: Update, context: ContextTypes.DEFAULT_TYPE, prefix: str, max_digits: int, prompt_text: str, on_submit_callback):
    query = update.callback_query
    if not query:
        return
    data = query.data
    if data == "ignore":
        await query.answer()
        return
    if context.user_data.get("is_processing"):
        await query.answer("⏳ A transaction is already in progress. Please wait...", show_alert=True)
        logger.warning("User attempted input while processing another transaction.")
        return
    current_value = context.user_data.get(prefix, "")
    prefix_val, action, value = parse_callback_data(data)
    if prefix_val != prefix:
        await query.answer("⚠️ Invalid action detected!", show_alert=True)
        logger.error(f"Mismatched prefix in callback: expected={prefix}, got={prefix_val}")
        return
    if action == "add":
        new_digit = value[-1] if value else ""
        if new_digit and (max_digits == 0 or len(current_value) < max_digits):
            current_value += new_digit
    elif action == "clear":
        current_value = current_value[:-1]
    elif action == "enter":
        logger.debug(f"User submitted input: {current_value}")
        if max_digits == 0 or len(current_value) == max_digits:
            # Engage lock here once, then call the submit callback
            locked = await engage_user_lock(update, context)
            if not locked:
                return
            # Wrap callback in try-finally to ensure lock is always released
            try:
                await on_submit_callback(update, context, current_value)
            except Exception as e:
                logger.error(f"Error in submit callback: {e}")
                user_id = get_user_id(update, context)
                release_user_lock(context, user_id)
                await safe_reply(update, "❌ An error occurred. Please try again. Tap /code to restart")
            return
        else:
            await query.answer(f"❌ Input must be exactly {max_digits} digits!", show_alert=True)
            return
    context.user_data[prefix] = current_value
    # logger.debug(f"Updated input for {prefix}: {current_value}")

    keypad = build_keypad(current_value, prefix, max_digits)
    reply_markup = InlineKeyboardMarkup(keypad)
    if prefix == "pin":
        amount = context.user_data.get("amount", "0")
        display_text = (
            f"🔐 Confirm your <b>₦{amount}</b> transaction\n\n"
            f"PIN entered: <code>{'*' * len(current_value) if current_value else '(empty)'}</code>"
        )
    else:
        display_text = f"{prompt_text}\n\nCurrent input: <code>{current_value or '(empty)'}</code>"
    try:
        await query.edit_message_text(text=display_text, reply_markup=reply_markup, parse_mode="HTML")
    except BadRequest:
        try:
            await query.answer()
        except Exception:
            pass


async def pin_submit(update: Update, context: ContextTypes.DEFAULT_TYPE, pin: str):
    query = update.callback_query
    if query:
        await query.answer()
    logger.info(f"PIN submission triggered for user {get_user_id(update)}")
    await submit_pin_to_api(update, context, pin)


async def pin_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await generic_input_handler(update, context, prefix="pin", max_digits=4, prompt_text="🔐 Enter your 4-digit PIN to confirm and secure this transaction:", on_submit_callback=pin_submit)


async def amount_submit(update: Update, context: ContextTypes.DEFAULT_TYPE, amount: str):
    query = update.callback_query
    user_id = get_user_id(update, context)
    logger.info(f"User {user_id} entered amount: {amount}")

    
    try:
        if query:
            await query.answer()
        context.user_data["amount"] = amount
        try:
            await query.edit_message_text(
                text=f" Enter pin to complete <b>₦{amount}</b> transaction ",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔐 Enter Pin", callback_data="start_pin")]])
            )
        except BadRequest:
            try:
                await query.answer()
            except Exception:
                pass
    finally:
        # Always release the lock since user navigated back to amount confirmation UI
        await release_user_lock(context, user_id, update)



async def amount_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await generic_input_handler(update, context, prefix="amount", max_digits=0, prompt_text="Please enter the amount for this transaction:", on_submit_callback=amount_submit)


async def code_entry_point(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Clear any stuck locks when user restarts
    user_id = get_user_id(update, context)
    release_user_lock(context, user_id)
    
    text = (
        "<b>👋 Welcome to CuPay!</b>\n\n"
        "⚡ <i>Fast, secure, and easy</i> payments for your school deliveries.\n\n"
        "Pay anywhere, anytime — all with just <b>one unique code</b>.\n\n"
        "What would you like to do today? 👇"
    )
    buttons = [
        [InlineKeyboardButton("💰 Login to Wallet", callback_data="user_id")],
        [InlineKeyboardButton("👝 Create New Wallet-1", web_app=WebAppInfo(url="https://covenantpay.breezepay.io/"))]
    ]
    if update.callback_query:
        try:
            await update.callback_query.edit_message_text(text=text, reply_markup=InlineKeyboardMarkup(buttons), parse_mode="HTML")
        except BadRequest:
            try:
                await update.callback_query.answer()
            except Exception:
                pass
    else:
        await update.message.reply_text(text=text, reply_markup=InlineKeyboardMarkup(buttons), parse_mode="HTML")


async def start_pin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query:
        await query.answer()
    context.user_data["pin"] = ""
    context.user_data["is_processing"] = False  # Clear processing flag when entering PIN screen
    text = "🔐 Enter your 4-digit PIN to confirm and secure this transaction.\n\n<i>(Your PIN is encrypted and safe.)</i>"
    keypad = build_keypad("", prefix="pin", max_digits=4)
    try:
        await query.edit_message_text(text=text, reply_markup=InlineKeyboardMarkup(keypad), parse_mode="HTML")
    except BadRequest:
        try:
            await query.answer()
        except Exception:
            pass


async def start_amount(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query:
        await query.answer()
    context.user_data["amount"] = ""
    context.user_data["is_processing"] = False  # Clear processing flag when entering amount screen
    text = "💰 Please enter the amount for this transaction:\n\n<b>Only numbers, no symbols</b>"
    keypad = build_keypad("", prefix="amount", max_digits=0)
    try:
        await query.edit_message_text(text=text, reply_markup=InlineKeyboardMarkup(keypad), parse_mode="HTML")
    except BadRequest:
        try:
            await query.answer()
        except Exception:
            pass


async def cancel_wallet_login(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user_id = get_user_id(update, context)
    
    if query:
        await query.answer()
    try:
        await update.callback_query.edit_message_text(text="❌ Wallet login process has been cancelled.", parse_mode="HTML")
    except BadRequest:
        try:
            await update.callback_query.answer()
        except Exception:
            pass
    finally:
        await release_user_lock(context, user_id, update)



def generate_transaction_ref():
    return uuid.uuid4().hex[:12]


async def submit_pin_to_api(update: Update, context: ContextTypes.DEFAULT_TYPE, pin: str):
    """
    Submit PIN and process transaction.
    Lock is already engaged by generic_input_handler before this is called.
    """
    user_id = get_user_id(update, context)
    logger.info(f"Submitting encrypted PIN for user {user_id}")
    
    try:
        key = KEY
        iv = IV
        query = update.callback_query
        if query:
            try:
                await query.answer()
            except Exception:
                pass

        encrypted_pin = EncryptionHelper.encrypt(key, iv, pin)
        if not encrypted_pin:
            logger.error("PIN encryption failed")
            await safe_reply(update, "❌ Failed to encrypt PIN. Please try again. Tap /code to restart")
            return

        payload = {"merchant_code": "COVENANT", "user_id": context.user_data.get("user_id"), "pin": encrypted_pin}
        # logger.debug(f"PIN payload: {payload}")
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(USER_PIN, json=payload, headers=headers)
                response.raise_for_status()
                data = response.json()
            logger.debug(f"PIN verification response: {data}")
        except Exception as e:
            logger.error(f"PIN verification network error: {e}")
            await safe_reply(update, "❌ Network or server error while verifying PIN. Tap /code to restart")
            return

        if data.get("response_code") != "00":
            logger.warning(f"Invalid PIN for user {user_id}")
            await safe_reply(update, "❌ Invalid PIN!\nClick on Proceed to continue.", InlineKeyboardMarkup([[InlineKeyboardButton("⏭ Proceed", callback_data="code_entry_point")]]))
            return

        TRANSACTION_REF = generate_transaction_ref()
        transaction_payload = {
            "account_number": context.user_data.get("wallet_id"),
            "amount": context.user_data.get("amount"),
            "channel_code": CHANNEL_CODE,
            "phone_no": "",
            "transaction_ref": TRANSACTION_REF,
            "transaction_type": "WEB"
        }
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(GENERATE_CODE, json=transaction_payload, headers=headers)
                response.raise_for_status()
                transaction_data = response.json()
            logger.debug(f"Transaction response: {transaction_data}")
        except Exception as e:
            logger.error(f"Transaction generation network error: {e}")
            await safe_reply(update, "❌ Transaction failed. Please try again later. Tap /code to restart")
            return

        if transaction_data.get("response_code") == "00" and transaction_data.get("response_data", {}).get("payment_code"):
            code = transaction_data["response_data"]["payment_code"]
            logger.info(f"Transaction success | ref={TRANSACTION_REF} | code={code}")
            await safe_reply(update, f"🎉 Success! \n\nDear <b>{context.user_data.get('wallet_name')}</b>\n\n"
                                    f"Your secure CuPay Code is: <code>{code}</code>\n\nUse this code to complete your school delivery payment. 🛒")
        else:
            logger.error(f"Transaction failed | message={transaction_data.get('response_message')}")
            await safe_reply(update, f"❌ Transaction failed!\n\nReason: <b>{transaction_data.get('response_message')}</b>\nTap /code to start over.")

    except Exception as e:
        logger.error(f"Unexpected error in submit_pin_to_api: {e}")
        await safe_reply(update, "❌ An unexpected error occurred. Please try again. Tap /code to restart")
    finally:
        # Always release the lock, no matter what happens
        await release_user_lock(context, user_id, update)



async def User_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query:
        await query.answer()
    await safe_reply(update, "<b>👋 Welcome back!</b>\n\nPlease enter your <b>registered email address</b> to log in securely. ✉️")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = get_user_id(update, context)
    
    if context.user_data.get("is_processing"):
        await safe_reply(update, "⏳ A transaction is already in progress. Please wait.")
        return
    if not update.message or not update.message.text:
        await safe_reply(update, "⚠️ Please send a valid email address as plain text.")
        return
    text = update.message.text.strip()
    if not EMAIL_REGEX.match(text):
        await safe_reply(update, f"❌ Invalid email format: <code>{text}</code>\n\nPlease enter a valid registered email address.")
        return
    
    locked = await engage_user_lock(update, context)
    if not locked:
        return
    
    try:
        response = await handle_response(update, context, text)
        if response:
            await safe_reply(update, response)
    except Exception as e:
        logger.error(f"Error in handle_message: {e}")
        await safe_reply(update, "❌ An error occurred. Please try again. Tap /code to restart")
    finally:
        await release_user_lock(context, user_id, update)



async def handle_response(update: Update, context: ContextTypes.DEFAULT_TYPE, user_email):
    if update.callback_query:
        await update.callback_query.answer()
        target = update.callback_query.message
    else:
        target = update.message
    payload = {"user_id": user_email, "merchant_code": "COVENANT"}
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(USER, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()
            accounts = data.get('response_data', {}).get('accounts', [])
            if not accounts:
                await safe_reply(update, "❌ No account linked to this email.\n\nTap /code try again.")
                return
            first_account = accounts[0]
            context.user_data["wallet_name"] = first_account.get("wallet_name", "Unknown Wallet")
            context.user_data["wallet_id"] = first_account.get("wallet_id")
            context.user_data["user_id"] = user_email
    except Exception as e:
        logger.error(f"User lookup network error: {e}")
        await safe_reply(update, "❌ Network or server error. Tap /code to retry.")
        return
    if data.get("response_code") == "00":
        await safe_reply(update, f"✅ Login successful!\n\nWallet found: <b>{context.user_data.get('wallet_name')}</b> 👝\nNext, enter the <b>amount</b> to pay. 💵",
                         InlineKeyboardMarkup([[InlineKeyboardButton("💵 Enter amount", callback_data="start_amount")]]))
    else:
        await safe_reply(update, f"❌ Invalid email <code>{user_email}</code> submitted!\nClick on Proceed to continue 😎.",
                         InlineKeyboardMarkup([[InlineKeyboardButton("⏭ Proceed", callback_data="code_entry_point")]]))


async def safe_reply(update, text, reply_markup=None, parse_mode="HTML"):
    try:
        # ✅ Prevent unnecessary re-edits (avoids Telegram "Message is not modified" errors)
        if update.callback_query:
            msg = update.callback_query.message
            if msg and msg.text == text:
                return  # Message already shows same text, skip edit

        # ✅ Handle both normal and callback replies safely
        if update.message:
            await update.message.reply_text(
                text=text, reply_markup=reply_markup, parse_mode=parse_mode
            )
        elif update.callback_query:
            await update.callback_query.edit_message_text(
                text=text, reply_markup=reply_markup, parse_mode=parse_mode
            )

    except BadRequest as e:
        # ✅ Silently ignore harmless Telegram message edit conflicts
        err = str(e).lower()
        if "message is not modified" in err or "message to edit not found" in err:
            return
        # Any unexpected BadRequest should still raise for debugging
        raise