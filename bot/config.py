import os
from dotenv import load_dotenv

load_dotenv()

BOT_USERNAME = "@NumDropRObot"
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
MONGO_URI = os.getenv("MONGO_URI", "")
DB_NAME = os.getenv("DB_NAME", "NumDropRObot")

FIVESIM_API_KEY = os.getenv("FIVESIM_API_KEY", "")
FIVESIM_BASE_URL = "https://5sim.net/v1"

# Supports both ADMIN_ID (single) and ADMIN_IDS (comma-separated)
_raw_admins = os.getenv("ADMIN_IDS") or os.getenv("ADMIN_ID", "")
ADMIN_IDS = {
    int(x.strip())
    for x in _raw_admins.split(",")
    if x.strip().lstrip("-").isdigit()
}

LOG_GROUP_ID = int(os.getenv("LOG_GROUP_ID", "0") or "0")
MIN_DEPOSIT = float(os.getenv("MIN_DEPOSIT", "30"))

SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "OnlyEthanParker").lstrip("@")
UPDATES_CHANNEL_ID = int(os.getenv("UPDATES_CHANNEL_ID", "0") or "0")
UPDATES_URL = os.getenv("UPDATES_URL", "https://t.me/Tgtempaccount")

UPI_ID = os.getenv("UPI_ID", "usmanx3s@fam")
UPI_QR_SOURCE = os.getenv("UPI_QR_SOURCE", "https://files.catbox.moe/b35f7r.png")
MERCHANT_NAME = os.getenv("MERCHANT_NAME", "NumDropRObot")

PROVIDER_CURRENCY = os.getenv("PROVIDER_CURRENCY", "RUB").upper()
RUB_TO_INR = float(os.getenv("RUB_TO_INR", "0.92"))
USD_TO_INR = float(os.getenv("USD_TO_INR", "85.0"))

BASE_MULTIPLIER = float(os.getenv("BASE_MULTIPLIER", "3.0"))

PRICE_TIERS = {
    "t1": {"label": "Lite", "mult": 2.2},
    "t2": {"label": "Standard", "mult": 3.0},
    "t3": {"label": "Priority", "mult": 3.8},
    "t4": {"label": "VIP", "mult": 4.5},
}

SERVERS = {
    "s1": {"name": "Server 1 (Trusted)", "trust": "HIGH", "mult": 1.00},
    "s2": {"name": "Server 2 (Normal)", "trust": "MED", "mult": 0.90},
    "s3": {"name": "Server 3 (Risky)", "trust": "LOW", "mult": 0.80},
}

PORT = int(os.getenv("PORT", "8080"))
OTP_TIMEOUT_SEC = int(os.getenv("OTP_TIMEOUT_SEC", "900"))
