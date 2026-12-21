import os
from dotenv import load_dotenv

load_dotenv()

BOT_USERNAME = "@NumDropRObot"
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
MONGO_URI = os.getenv("MONGO_URI", "")
DB_NAME = os.getenv("DB_NAME", "numdrop_db")

FIVESIM_API_KEY = os.getenv("FIVESIM_API_KEY", "")
FIVESIM_BASE_URL = "https://5sim.net/v1"

ADMIN_IDS = {
    int(x.strip())
    for x in os.getenv("ADMIN_IDS", "").split(",")
    if x.strip().isdigit()
}

UPI_ID = os.getenv("UPI_ID", "numdrop@upi")
MERCHANT_NAME = os.getenv("MERCHANT_NAME", "NumDropRObot")

PROVIDER_CURRENCY = os.getenv("PROVIDER_CURRENCY", "RUB").upper()
RUB_TO_INR = float(os.getenv("RUB_TO_INR", "0.92"))
USD_TO_INR = float(os.getenv("USD_TO_INR", "85.0"))

# Auto rule: agar base INR ~5 ho to multiplier se ~15 ban jaye
BASE_MULTIPLIER = float(os.getenv("BASE_MULTIPLIER", "3.0"))

# 4 Price Tiers (multiplier on base INR)
PRICE_TIERS = {
    "t1": {"label": "Lite", "mult": 2.2},
    "t2": {"label": "Standard", "mult": 3.0},
    "t3": {"label": "Priority", "mult": 3.8},
    "t4": {"label": "VIP", "mult": 4.5},
}

# Server reliability tiers (Server 1 trusted, Server 2/3 fallback)
SERVERS = {
    "s1": {"name": "Server 1 (Trusted)", "trust": "HIGH", "mult": 1.00},
    "s2": {"name": "Server 2 (Normal)", "trust": "MED", "mult": 0.90},
    "s3": {"name": "Server 3 (Risky)", "trust": "LOW", "mult": 0.80},
}

PORT = int(os.getenv("PORT", "8080"))
OTP_TIMEOUT_SEC = int(os.getenv("OTP_TIMEOUT_SEC", "900"))
