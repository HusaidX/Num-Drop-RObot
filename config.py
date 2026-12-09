import os


def _env_int(name: str, default: int) -> int:
    val = os.getenv(name, "").strip()
    if not val:
        return default
    try:
        return int(val)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    val = os.getenv(name, "").strip()
    if not val:
        return default
    try:
        return float(val)
    except ValueError:
        return default


BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = _env_int("ADMIN_ID", 0)
LOG_GROUP_ID = _env_int("LOG_GROUP_ID", 0)
UPDATES_CHANNEL_ID = _env_int("UPDATES_CHANNEL_ID", 0)
UPDATES_URL = os.getenv("UPDATES_URL", "https://t.me/Tgtempaccount").strip()

MONGO_URI = os.getenv("MONGO_URI", "").strip()
DB_NAME = os.getenv("DB_NAME", "NumDropRObot").strip()

SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "OnlyEthanParker").strip().lstrip("@")
UPI_ID = os.getenv("UPI_ID", "usmanx3s@fam").strip()
UPI_QR_SOURCE = os.getenv("UPI_QR_SOURCE", "").strip()

MIN_DEPOSIT = _env_float("MIN_DEPOSIT", 20.0)
REFERRAL_REWARD_RS = 0.50
USD_RATE = _env_float("USD_RATE", 84.0)
