import azure.functions as func
from telegram import Update
from bot import tg_app
import logging, json, os, httpx, asyncio

# --- Configuration ---
BOT_TOKEN = os.getenv("BOT_TOKEN")
WEBHOOK_URL = os.getenv("WEBHOOK_URL")
WEBHOOK_REGISTERED_FLAG = "/tmp/webhook_registered.flag"


async def register_webhook():
    """Register the Telegram webhook if not already done."""
    try:
        # Ensure /tmp exists (Azure Functions writable temp dir)
        if not os.path.exists("/tmp"):
            os.makedirs("/tmp", exist_ok=True)

        if not BOT_TOKEN or not WEBHOOK_URL:
            logging.error("🚨 Missing BOT_TOKEN or WEBHOOK_URL in environment variables.")
            return

        if os.path.exists(WEBHOOK_REGISTERED_FLAG):
            logging.info("✅ Webhook already registered (flag found). Skipping.")
            return

        full_url = f"{WEBHOOK_URL}/api/webhook"

        async with httpx.AsyncClient() as client:
            for attempt in range(3):  # Retry up to 3 times
                response = await client.post(
                    f"https://api.telegram.org/bot{BOT_TOKEN}/setWebhook",
                    data={"url": full_url},
                    timeout=10.0
                )

                if response.status_code == 200:
                    result = response.json()
                    if result.get("ok"):
                        # Safe write of the flag file
                        try:
                            with open(WEBHOOK_REGISTERED_FLAG, "w") as f:
                                f.write("registered")
                        except Exception as e:
                            logging.warning(f"⚠️ Could not write flag file: {e}")

                        logging.info(f"✅ Telegram webhook successfully set to {full_url}")
                        return

                logging.warning(f"⚠️ Attempt {attempt + 1} failed: {response.text}")
                await asyncio.sleep(3)

        logging.error("❌ Failed to register Telegram webhook after retries.")

    except Exception as e:
        logging.exception(f"🚨 Webhook registration failed: {e}")


async def main(req: func.HttpRequest) -> func.HttpResponse:
    """Main Azure Function webhook handler."""
    logging.info("⚡ Azure Function triggered by Telegram Webhook")

    try:
        # --- Step 0: Ensure webhook is registered ---
        await register_webhook()

        # --- Step 1: Get raw request body ---
        body_bytes = req.get_body()
        if not body_bytes:
            logging.warning("⚠️ Empty POST body received (possible Telegram ping)")
            return func.HttpResponse("empty", status_code=200)

        # --- Step 2: Decode body safely ---
        try:
            body_str = body_bytes.decode("utf-8")
        except Exception:
            logging.error("❌ Failed to decode request body as UTF-8")
            return func.HttpResponse("decode_error", status_code=400)

        # --- Step 3: Parse JSON ---
        try:
            data = json.loads(body_str)
        except json.JSONDecodeError as e:
            logging.error(f"❌ JSON decode error: {e} | Raw body: {body_str}")
            return func.HttpResponse("invalid_json", status_code=400)

        # --- Step 4: Convert into Telegram Update object ---
        update = Update.de_json(data, tg_app.bot)

        # --- Step 5: Initialize bot if needed ---
        if not tg_app._initialized:
            logging.info("🔧 Initializing Telegram Application...")
            await tg_app.initialize()
            await tg_app.start()

        # --- Step 6: Process Telegram update ---
        await tg_app.process_update(update)

        return func.HttpResponse("ok", status_code=200)

    except Exception as e:
        logging.exception(f"🔥 Unexpected error processing Telegram update: {e}")
        return func.HttpResponse(f"Error: {str(e)}", status_code=500)
