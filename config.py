import os

BOT_TOKEN = os.getenv("BOT_TOKEN", "AAPKA_TELEGRAM_BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "123456789"))
LOG_GROUP_ID = int(os.getenv("LOG_GROUP_ID", "-1001234567890"))

# Updates channel ka numeric chat ID (-100...) taaki bot wahan auto-post kar sake
UPDATES_CHANNEL_ID = int(os.getenv("UPDATES_CHANNEL_ID", "-1001234567890"))
UPDATES_URL = os.getenv("UPDATES_URL", "https://t.me/Tgtempaccount")

MONGO_URI = os.getenv(
    "MONGO_URI",
    "mongodb+srv://user:pass@cluster.mongodb.net/?retryWrites=true&w=majority",
)
DB_NAME = os.getenv("DB_NAME", "tg_store_bot")

SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "OnlyEthanParker")
UPI_ID = os.getenv("UPI_ID", "aapkaupi@okaxis")
# QR image ka Telegram file_id (ya local file path jaise "qr.jpg")
UPI_QR_SOURCE = os.getenv("UPI_QR_SOURCE", "")

MIN_DEPOSIT = float(os.getenv("MIN_DEPOSIT", "25"))
REFERRAL_REWARD_RS = 0.50  # 50 paise = ₹0.50 per valid referral
USD_RATE = float(os.getenv("USD_RATE", "84.0"))
