from pymongo import MongoClient
from config import MONGO_URI, DB_NAME

client = MongoClient(MONGO_URI)
db = client[DB_NAME]

users_col = db["users"]
stock_col = db["stock_numbers"]
deposits_col = db["deposits"]
orders_col = db["orders"]

# Unique UTR index taaki duplicate UTR save na ho
deposits_col.create_index("utr", unique=True)


def ensure_user(uid: int, ref_by: int | None = None):
    existing = users_col.find_one({"_id": uid})
    if not existing:
        users_col.insert_one({
            "_id": uid,
            "balance": 0,
            "referred_by": ref_by if (ref_by and ref_by != uid) else None,
        })
