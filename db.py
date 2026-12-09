from datetime import datetime, timezone
from pymongo import MongoClient
from config import MONGO_URI, DB_NAME, REFERRAL_REWARD_RS

client = MongoClient(MONGO_URI)
db = client[DB_NAME]

users_col = db["users"]
categories_col = db["categories"]
products_col = db["products"]
deposits_col = db["deposits"]
orders_col = db["orders"]
transactions_col = db["transactions"]

deposits_col.create_index("utr", unique=True)
categories_col.create_index("name", unique=True)
products_col.create_index("product_id", unique=True)

DEFAULT_CATEGORIES = ["Telegram", "Instagram", "Whatsapp"]


def init_defaults():
    # Remove legacy "Other" category if present
    categories_col.delete_one({"name": "Other"})
    for cat in DEFAULT_CATEGORIES:
        categories_col.update_one(
            {"name": cat},
            {"$setOnInsert": {"name": cat, "created_at": datetime.now(timezone.utc)}},
            upsert=True,
        )


def ensure_user(
    uid: int,
    username: str | None = None,
    full_name: str | None = None,
    ref_by: int | None = None,
):
    now = datetime.now(timezone.utc)
    existing = users_col.find_one({"_id": uid})

    if not existing:
        valid_ref = (
            ref_by
            if (ref_by and ref_by != uid and users_col.find_one({"_id": ref_by}))
            else None
        )
        users_col.insert_one({
            "_id": uid,
            "username": username,
            "full_name": full_name or "User",
            "upi_balance": 0.0,
            "ref_balance": 0.0,
            "deposited_total": 0.0,
            "spent_total": 0.0,
            "ref_earned_total": 0.0,
            "referrals_count": 0,
            "referred_by": valid_ref,
            "created_at": now,
            "last_seen": now,
        })
        if valid_ref:
            users_col.update_one(
                {"_id": valid_ref},
                {
                    "$inc": {
                        "ref_balance": REFERRAL_REWARD_RS,
                        "ref_earned_total": REFERRAL_REWARD_RS,
                        "referrals_count": 1,
                    }
                },
            )
            log_transaction(
                user_id=valid_ref,
                tx_type="referral_bonus",
                amount=REFERRAL_REWARD_RS,
                details=f"Valid referral from user {uid} (50 paise)",
                actor_id=uid,
            )
    else:
        upd = {"last_seen": now}
        if username:
            upd["username"] = username
        if full_name:
            upd["full_name"] = full_name
        users_col.update_one({"_id": uid}, {"$set": upd})


def total_balance(user_doc: dict) -> float:
    upi = float(user_doc.get("upi_balance", 0.0))
    ref = float(user_doc.get("ref_balance", 0.0))
    return round(upi + ref, 2)


def log_transaction(
    user_id: int,
    tx_type: str,
    amount: float,
    details: str,
    actor_id: int | None = None,
):
    transactions_col.insert_one({
        "user_id": user_id,
        "actor_id": actor_id or user_id,
        "type": tx_type,
        "amount": round(float(amount), 2),
        "details": details,
        "created_at": datetime.now(timezone.utc),
    })


def next_product_id() -> str:
    count = products_col.count_documents({}) + 1
    while True:
        pid = f"PR{count:03d}"
        if not products_col.find_one({"product_id": pid}):
            return pid
        count += 1
