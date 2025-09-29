from dotenv import load_dotenv
from telegram.ext import Application, CommandHandler
from fastapi import FastAPI
import os

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
WEBHOOK_URL = os.getenv("WEBHOOK_URL")
USER_PIN = os.getenv("USER_PIN")
USER = os.getenv("USER")
GENERATE_CODE = os.getenv("GENERATE_CODE")
KEY = os.getenv("ENCRYPT_KEY")
IV = os.getenv("ENCRYPT_IV")
api_key = os.getenv("API_KEY")
Auth_key = os.getenv("AUTH_KEY")
CHANNEL_CODE = os.getenv("CHANNEL_CODE")
