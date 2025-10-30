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


# 🔐 Global user locks (tracks active transactions)
# Each user_id holds a dict with {"locked": bool, "task": asyncio.Task}
user_locks = {}

# 🕒 Async function to set lock with automatic timeout and message
async def set_user_lock(user_id, context: ContextTypes.DEFAULT_TYPE, update: Update, timeout=60):
    """
    Prevents concurrent transactions per user.
    Automatically clears after timeout and notifies the user.
    """
    # Cancel any existing timeout task first
    existing = user_locks.get(user_id)
    if existing and existing.get("task"):
        existing["task"].cancel()

    # Register new lock
    user_locks[user_id] = {"locked": True, "task": asyncio.current_task()}

    try:
        await asyncio.sleep(timeout)
        entry = user_locks.get(user_id)
        if entry and entry.get("locked"):
            user_locks.pop(user_id, None)
            try:
                if update.callback_query:
                    await update.callback_query.message.reply_text(
                        "❌ Transaction timed out after 60 seconds.\nPlease start again using /code."
                    )
                elif update.message:
                    await update.message.reply_text(
                        "❌ Transaction timed out after 60 seconds.\nPlease start again using /code."
                    )
            except Exception:
                pass
    except asyncio.CancelledError:
        # If task was cancelled manually, exit silently
        pass


logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

EMAIL_REGEX = re.compile(r"[^@]+@[^@]+\.[^@]+")

headers = {
    "Ocp-Apim-Subscription-Key": api_key,
    "Authorization": Auth_key
}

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
        return prefix, action, value
    except Exception:
        return None, None, None

async def engage_user_lock(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Lock UI and globally prevent concurrent transactions."""
    user_id = update.effective_user.id
    if user_locks.get(user_id, {}).get("locked"):
        await safe_reply(update, "⏳ You already have a transaction in progress. Please wait...")
        return False

    # Engage local + global locks
    context.user_data["is_processing"] = True
    asyncio.create_task(set_user_lock(user_id, context, update))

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


def release_user_lock(context: ContextTypes.DEFAULT_TYPE):
    """Manually release both local and global locks."""
    context.user_data["is_processing"] = False
    user_id = getattr(context, "_user_id_and_data", [None])[0]
    if not user_id:
        return

    entry = user_locks.pop(user_id, None)
    if entry and entry.get("task"):
        entry["task"].cancel()

    if "processing_message_id" in context.user_data:
        context.user_data.pop("processing_message_id", None)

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
        return
    current_value = context.user_data.get(prefix, "")
    prefix_val, action, value = parse_callback_data(data)
    if prefix_val != prefix:
        await query.answer("⚠️ Invalid action detected!", show_alert=True)
        return
    if action == "add":
        new_digit = value[-1] if value else ""
        if new_digit and (max_digits == 0 or len(current_value) < max_digits):
            current_value += new_digit
    elif action == "clear":
        current_value = current_value[:-1]
    elif action == "enter":
        if max_digits == 0 or len(current_value) == max_digits:
            await engage_user_lock(update, context)
            await on_submit_callback(update, context, current_value)
            return
        else:
            await query.answer(f"❌ Input must be exactly {max_digits} digits!", show_alert=True)
            return
    context.user_data[prefix] = current_value
    keypad = build_keypad(current_value, prefix, max_digits)
    reply_markup = InlineKeyboardMarkup(keypad)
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
    await submit_pin_to_api(update, context, pin)

async def pin_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await generic_input_handler(update, context, prefix="pin", max_digits=4, prompt_text="🔐 Enter your 4-digit PIN to confirm and secure this transaction:", on_submit_callback=pin_submit)

async def amount_submit(update: Update, context: ContextTypes.DEFAULT_TYPE, amount: str):
    query = update.callback_query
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
        release_user_lock(context)

async def amount_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await generic_input_handler(update, context, prefix="amount", max_digits=0, prompt_text="Please enter the amount for this transaction:", on_submit_callback=amount_submit)

async def code_entry_point(update: Update, context: ContextTypes.DEFAULT_TYPE):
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
    context.user_data["is_processing"] = False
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
    if query:
        await query.answer()
    try:
        await query.edit_message_text(text="❌ Wallet login process has been cancelled.", parse_mode="HTML")
    except BadRequest:
        try:
            await query.answer()
        except Exception:
            pass
    finally:
        release_user_lock(context)

def generate_transaction_ref():
    return uuid.uuid4().hex[:12]

async def submit_pin_to_api(update: Update, context: ContextTypes.DEFAULT_TYPE, pin: str):
    if context.user_data.get("is_processing"):
        try:
            if update.callback_query:
                await update.callback_query.answer("⏳ Transaction already being processed. Please wait.", show_alert=True)
        except Exception:
            pass
        return
    await engage_user_lock(update, context)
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
            await safe_reply(update, "❌ Failed to encrypt PIN. Please try again. Tap /code to restart")
            return

        payload = {"merchant_code": "COVENANT", "user_id": context.user_data.get("user_id"), "pin": encrypted_pin}
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(USER_PIN, json=payload, headers=headers)
                response.raise_for_status()
                data = response.json()
        except Exception:
            await safe_reply(update, "❌ Network or server error while verifying PIN. Tap /code to restart")
            return

        if data.get("response_code") != "00":
            await safe_reply(update, "❌ Invalid PIN!\nClick on Proceed to continue.",
                            InlineKeyboardMarkup([[InlineKeyboardButton("⏭ Proceed", callback_data="code_entry_point")]]))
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
        except Exception:
            await safe_reply(update, "❌ Transaction failed. Please try again later. Tap /code to restart")
            return

        if transaction_data.get("response_code") == "00" and transaction_data.get("response_data", {}).get("payment_code"):
            code = transaction_data["response_data"]["payment_code"]
            await safe_reply(update, f"🎉 Success! \n\nDear <b>{context.user_data.get('wallet_name')}</b>\n\n"
                                    f"Your secure CuPay Code is: <code>{code}</code>\n\nUse this code to complete your school delivery payment. 🛒")
        else:
            await safe_reply(update, f"❌ Transaction failed!\n\nReason: <b>{transaction_data.get('response_message')}</b>\nTap /code to start over.")

    finally:
        release_user_lock(context)


async def User_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query:
        await query.answer()
    await safe_reply(update, "<b>👋 Welcome back!</b>\n\nPlease enter your <b>registered email address</b> to log in securely. ✉️")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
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
    await engage_user_lock(update, context)
    try:
        response = await handle_response(update, context, text)
        if response:
            await safe_reply(update, response)
    finally:
        release_user_lock(context)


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
    except Exception:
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