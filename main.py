import uvicorn
from fastapi import FastAPI
from contextlib import asynccontextmanager
from config import WEBHOOK_URL
from bot import tg_app   # <-- this is your telegram.ext.Application
from webhook import webhook_router
import asyncio

polling_task = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    global polling_task

    if WEBHOOK_URL:
        # --- Webhook mode ---
        await tg_app.initialize()
        await tg_app.bot.set_webhook(WEBHOOK_URL)
        await tg_app.start()
    else:
        # --- Polling mode ---
        await tg_app.initialize()
        await tg_app.start()
        polling_task = asyncio.create_task(tg_app.updater.start_polling())

    yield

    # --- Shutdown ---
    if WEBHOOK_URL:
        await tg_app.bot.delete_webhook(drop_pending_updates=True)

    if polling_task:
        polling_task.cancel()
        try:
            await polling_task
        except asyncio.CancelledError:
            pass
    await tg_app.updater.stop()
    await tg_app.stop()
    await tg_app.shutdown()
    print("Bot shut down!")


api_app = FastAPI(lifespan=lifespan)

# Mount webhook routes
api_app.include_router(webhook_router)
if __name__ == "__main__":
    uvicorn.run(api_app, host="127.0.0.1", port=8000)
