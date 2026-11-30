import os

BOT_TOKEN = os.getenv("BOT_TOKEN", "AAPKA_TELEGRAM_BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "123456789"))
LOG_GROUP_ID = int(os.getenv("LOG_GROUP_ID", "-1001234567890"))
MONGO_URI = os.getenv(
    "MONGO_URI",
    "mongodb+srv://user:pass@cluster.mongodb.net/?retryWrites=true&w=majority",
)
DB_NAME = os.getenv("DB_NAME", "tg_store_bot")

SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "OnlyEthanParker")
UPDATES_URL = os.getenv("UPDATES_URL", "https://t.me/Tgtempaccount")
UPI_ID = os.getenv("UPI_ID", "aapkaupi@okaxis")
MIN_DEPOSIT = int(os.getenv("MIN_DEPOSIT", "25"))
