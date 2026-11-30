from datetime import datetime, timezone
from pymongo import MongoClient
from config import MONGO_URI, DB_NAME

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

DEFAULT_CATEGORIES = ["Telegram", "WhatsApp", "Instagram", "Other"]


def init_defaults():
    for cat in DEFAULT_CATEGORIES:
        categories_col.update_one(
            {"name": cat},
            {"$setOnInsert": {"name": cat, "created_at": datetime.now(timezone.utc)}},
            upsert=True,
        )


def ensure_user(uid: int, username: str | None = None, ref_by: int | None = None):
    now = datetime.now(timezone.utc)
    update_doc = {"$set": {"last_seen": now}}
    if username:
        update_doc["$set"]["username"] = username
    update_doc["$setOnInsert"] = {
        "_id": uid,
        "balance": 0,
        "referred_by": ref_by if (ref_by and ref_by != uid) else None,
        "created_at": now,
    }
    users_col.update_one({"_id": uid}, update_doc, upsert=True)


def log_transaction(
    user_id: int,
    tx_type: str,
    amount: int,
    details: str,
    actor_id: int | None = None,
):
    transactions_col.insert_one({
        "user_id": user_id,
        "actor_id": actor_id or user_id,
        "type": tx_type,  # deposit_approve | admin_add | admin_remove | purchase
        "amount": amount,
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
