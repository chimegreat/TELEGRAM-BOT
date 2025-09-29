from telegram.ext import CommandHandler, ContextTypes, CallbackQueryHandler
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from services.encrpytionservice import EncryptionHelper
from config import USER, KEY, IV, Auth_key, api_key, USER_PIN, GENERATE_CODE,CHANNEL_CODE
import uuid
import  requests
import httpx

WALLET_ID = None
AMOUNT = None
USER_ID = None
WALLET_NAME = None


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





async def generic_input_handler(update: Update, context: ContextTypes.DEFAULT_TYPE, prefix: str, max_digits: int, prompt_text: str, on_submit_callback):
    query = update.callback_query
    data = query.data

    # Get current input value from user_data
    current_value = context.user_data.get(prefix, "")

    # Split callback data
    parts = data.split("_")

    action = parts[1] if len(parts) > 1 else ""

    # Actions
    if action == "add":
        # Append digit if under max length
        new_digit = parts[2][-1]  # Last digit of the new input
        if max_digits == 0 or len(current_value) < max_digits:
            current_value += new_digit

    elif action == "clear":
        current_value = current_value[:-1]  # ✅ Properly removes the last digit

    elif action == "enter":
        # Validate before submitting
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
    global AMOUNT
    AMOUNT = amount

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


# async def start_wallet_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
#     query = update.callback_query
#     context.user_data["walletId"] = ""  # Reset previous input
#     text = "Enter your Wallet ID:"
#     keypad = build_keypad("", prefix="walletId", max_digits=10)
#     await query.edit_message_text(text=text, reply_markup=InlineKeyboardMarkup(keypad))

async def start_pin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    context.user_data["pin"] = "" 
    text = f"🔐 Enter your 4-digit PIN to confirm and secure this transaction. \n\n <i>(Your PIN is encrypted and safe.)</i>"
    keypad = build_keypad("", prefix="pin", max_digits=4)
    await query.edit_message_text(text=text, reply_markup=InlineKeyboardMarkup(keypad), parse_mode="HTML")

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

print(generate_transaction_ref())

# async def submit_pin_to_api(update: Update, context: ContextTypes.DEFAULT_TYPE, pin: str):
#     key = KEY   
#     iv = IV  

#     # Check if the update came from a button press
#     query = update.callback_query

#     if query:
#         await query.answer()  # Valid only if this is from a button
#     else:
#         query = None  # Safe fallback if it's from a text message

#     # Encrypt the PIN
#     encrypted_pin = EncryptionHelper.encrypt(key, iv, pin)

#     if not encrypted_pin:
#         print("❌ Failed to encrypt PIN")
#         return

#     print("🔐 Encrypted PIN to send:", encrypted_pin)

#     #  Send PIN to API
#     payload = {
#         "merchant_code": "COVENANT",
#         "user_id": USER_ID,
#         "pin": encrypted_pin
#     }

#     response = requests.post(USER_PIN, json=payload, headers=headers)
#     data = response.json()
#     print(data)

#     #  If PIN is correct, continue with transaction
#     if data.get("response_code") == "00":
#         TRANSACTION_REF =generate_transaction_ref() 
#         transaction_payload = {
#             "account_number": WALLET_ID,
#             "amount": AMOUNT,
#             "channel_code": CHANNEL_CODE,
#             "phone_no": "",
#             "transaction_ref": TRANSACTION_REF,
#             "transaction_type": "WEB"
#         }

#         response = requests.post(GENERATE_CODE, json=transaction_payload, headers=headers)
#         transaction_data = response.json()
#         print(payload)
#         print(transaction_data)

#         code = transaction_data.get('response_data', {}).get('payment_code')

#         if transaction_data.get("response_code") == "00":
#             await update.message.reply_text(
#                 f"Dear {WALLET_NAME}, your CuPay Code for this transaction is {code}"
#             )
#         else:
#             await safe_reply(update, "❌ Sorry, an error occurred. Please try again later.")

#     else:
#         # If PIN is invalid, show an inline button to retry
#         if query:
#             await query.edit_message_text(
#                 text="❌ Invalid PIN!\nClick on Proceed to continue.",
#                 parse_mode="HTML",
#                 reply_markup=InlineKeyboardMarkup([
#                     [InlineKeyboardButton("⏭ Proceed", callback_data="code_entry_point")]
#                 ])
#             )
            

#         else:
#             await update.message.reply_text(
#                 "❌ Invalid PIN!\nClick on Proceed to continue.",
#                 parse_mode="HTML",
#                 reply_markup=InlineKeyboardMarkup([
#                     [InlineKeyboardButton("⏭ Proceed", callback_data="code_entry_point")]
#                 ])
#             )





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

    print("🔐 Encrypted PIN to send:", encrypted_pin)

    # Prepare payload for PIN verification
    payload = {
        "merchant_code": "COVENANT",
        "user_id": USER_ID,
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

    print("PIN verification response:", data)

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
    transaction_payload = {
        "account_number": "1484224616", #WALLET ID
        "amount": AMOUNT,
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
            print(f"Transaction network error: {e}")
            return
        except httpx.HTTPStatusError as e:
            await safe_reply(update, "❌ Server error during transaction. Please try again later. \n Tap /code to restart")
            print(f"Transaction server error: {e}")
            return
        except ValueError as e:
            await safe_reply(update, "❌ Invalid response from transaction server. \n Tap /code to restart")
            print(f"Invalid JSON in transaction response: {e}")
            return

    print("Transaction response:", transaction_data)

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
        await safe_reply(update, f"🎉 Success! \n\n Dear <b>{WALLET_NAME}</b>\n\n  Your secure CuPay Code is:<code>{code}</code>\n\n Use this code to complete your school delivery payment. 🛒")
    else:
        await safe_reply(update, f"❌ Transaction failed! \n\n Reason: <b>{error}.</b> \n  Tap /code to start over.")






async def User_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await safe_reply(update, f"<b>👋 Welcome back!</b> \n Please enter your <b>registered email address</b> to log in securely. ✉️")
   
async def handle_message(update:Update, context: ContextTypes.DEFAULT_TYPE):
    message_type:str = update.message.chat.type
    text :str = update.message.text
    response:str  =  await handle_response( update, context, text)

# async def handle_response(update: Update, context: ContextTypes.DEFAULT_TYPE, user_email):
#     # If this came from a button click
#     if update.callback_query:
#         query = update.callback_query
#         await query.answer()
#         target = query.message
#     else:
#         # If it came from a normal message
#         target = update.message
#     payload = {
#         "user_id": user_email,
#         "merchant_code":"COVENANT"
#     }
#     response = requests.post(f"{USER}", json= payload, headers=headers)
#     data = response.json()
#     global WALLET_NAME
#     WALLET_NAME= data.get('response_data', {}).get('accounts', [])[0].get('wallet_name')
#     global WALLET_ID
#     WALLET_ID = data.get('response_data', {}).get('accounts', [])[0].get('wallet_id')
#     global USER_ID
#     USER_ID = user_email


#         # Check the response code in the JSON
#     if data.get("response_code") == "00":
#         await target.reply_text(
            
#             text=f"✅ Hello! This is your Wallet ID <code>{WALLET_NAME}</code> \nProceed to enter amount.",
            
#             parse_mode="HTML",
#             reply_markup=InlineKeyboardMarkup([
#                 [InlineKeyboardButton("💵 Enter amount", callback_data="start_amount")]
#             ]  )
#         )
#     else:
#         await target.reply_text(
#             text=f"❌ Invalid email <code>{user_email}</code> submitted!\nClick on Proceed to continue.",
#             parse_mode="HTML",
#             reply_markup=InlineKeyboardMarkup([
#                 [InlineKeyboardButton("⏭ Proceed", callback_data="code_entry_point")]
#             ])
#         )
  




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
            global WALLET_NAME
            global WALLET_ID
            first_account = accounts[0]
            WALLET_NAME = first_account.get("wallet_name", "Unknown Wallet")
            WALLET_ID = first_account.get("wallet_id")
            # user_id = first_account.get("user_id")

           
            # if accounts and len(accounts) > 0:
            #    WALLET_NAME = accounts[0].get('wallet_name', 'Unknown Wallet')
            # else:
            #      WALLET_NAME = None
            #      print("⚠️ No accounts found in response:", data)


            
            # WALLET_NAME= data.get('response_data', {}).get('accounts', [])[0].get('wallet_name')
            # print(WALLET_NAME)
            
            # WALLET_ID = data.get('response_data', {}).get('accounts', [])[0].get('wallet_id')
            global USER_ID
            USER_ID = user_email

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
        text=f"✅ Login successful! \n\n Wallet found: <b>{WALLET_NAME}</b> 👝\n Next, enter the <b>amount you’d like to pay</b>. 💵",
        
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("💵 Enter amount", callback_data="start_amount")]
        ]  )          
            )
        return
    else:
        await target.safe_reply(
            text=f"❌ Invalid email <code>{user_email}</code> submitted!\nClick on Proceed to continue 😎.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("⏭ Proceed", callback_data="code_entry_point")]
            ])
        )




async def safe_reply(update, text, reply_markup=None, parse_mode="HTML"):
    """
    A safe wrapper to reply to either a message or a callback query.
    """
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
