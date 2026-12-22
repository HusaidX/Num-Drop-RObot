from datetime import datetime, timezone
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ASCENDING, DESCENDING
from bot.config import MONGO_URI, DB_NAME
from bot.locales import DEFAULT_LANG

client = AsyncIOMotorClient(MONGO_URI)
db = client[DB_NAME]

users_col = db["users"]
orders_col = db["orders"]
deposits_col = db["deposits"]


async def get_duplicate_provider_order_ids(limit: int = 20) -> list[dict]:
    safe_limit = max(1, int(limit))
    pipeline = [
        {"$match": {"provider_order_id": {"$ne": None}}},
        {
            "$group": {
                "_id": "$provider_order_id",
                "count": {"$sum": 1},
                "statuses": {"$addToSet": "$status"},
                "doc_ids": {"$push": "$_id"},
            }
        },
        {"$match": {"count": {"$gt": 1}}},
        {"$sort": {"count": -1, "_id": 1}},
        {"$limit": safe_limit},
        {
            "$project": {
                "_id": 0,
                "provider_order_id": "$_id",
                "count": 1,
                "statuses": 1,
                "sample_doc_ids": {"$slice": ["$doc_ids", 5]},
            }
        },
    ]
    return [doc async for doc in orders_col.aggregate(pipeline)]


async def _has_duplicate_provider_order_ids() -> bool:
    dups = await get_duplicate_provider_order_ids(limit=1)
    return len(dups) > 0


async def ensure_indexes():
    if await _has_duplicate_provider_order_ids():
        print(
            "[WARN] Duplicate provider_order_id found in orders collection; "
            "skipping unique index creation until duplicates are cleaned."
        )
    else:
        await orders_col.create_index(
            [("provider_order_id", ASCENDING)],
            unique=True,
            sparse=True,
            name="idx_orders_provider_id_unique",
        )

    await orders_col.create_index(
        [("status", ASCENDING), ("expires_at", ASCENDING)],
        name="idx_orders_status_expires",
    )
    await orders_col.create_index(
        [("user_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_orders_user_created",
    )
    await deposits_col.create_index(
        [("status", ASCENDING), ("created_at", DESCENDING)],
        name="idx_deposits_status_created",
    )
    await deposits_col.create_index(
        [("user_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_deposits_user_created",
    )


async def ensure_user(user_id: int, username: str | None = None):
    now = datetime.now(timezone.utc)
    await users_col.update_one(
        {"_id": user_id},
        {
            "$setOnInsert": {"balance": 0.0, "lang": DEFAULT_LANG, "created_at": now},
            "$set": {"username": username or "", "updated_at": now},
        },
        upsert=True,
    )


async def get_user_lang(user_id: int) -> str:
    doc = await users_col.find_one({"_id": user_id}, {"lang": 1})
    lang = (doc or {}).get("lang")
    return str(lang) if lang else DEFAULT_LANG


async def set_user_lang(user_id: int, lang: str):
    await users_col.update_one(
        {"_id": user_id},
        {"$set": {"lang": lang, "updated_at": datetime.now(timezone.utc)}},
        upsert=True,
    )


async def get_user_summary(user_id: int) -> dict | None:
    doc = await users_col.find_one(
        {"_id": user_id},
        {"username": 1, "balance": 1, "lang": 1, "created_at": 1, "updated_at": 1},
    )
    if not doc:
        return None
    orders_count = await orders_col.count_documents({"user_id": user_id})
    deposits_count = await deposits_col.count_documents({"user_id": user_id})
    return {
        "user_id": int(doc["_id"]),
        "username": doc.get("username") or "",
        "balance": round(float(doc.get("balance", 0.0)), 2),
        "lang": doc.get("lang") or DEFAULT_LANG,
        "orders": orders_count,
        "deposits": deposits_count,
        "created_at": doc.get("created_at"),
    }


async def adjust_user_balance(user_id: int, delta: float) -> float:
    now = datetime.now(timezone.utc)
    doc = await users_col.find_one_and_update(
        {"_id": user_id},
        {
            "$setOnInsert": {"username": "", "lang": DEFAULT_LANG, "created_at": now},
            "$inc": {"balance": float(delta)},
            "$set": {"updated_at": now},
        },
        upsert=True,
        return_document=True,
    )
    return round(float((doc or {}).get("balance", 0.0)), 2)


async def get_balance(user_id: int) -> float:
    doc = await users_col.find_one({"_id": user_id}, {"balance": 1})
    return float(doc.get("balance", 0.0)) if doc else 0.0


async def deduct_balance_atomic(user_id: int, amount: float) -> bool:
    res = await users_col.update_one(
        {"_id": user_id, "balance": {"$gte": amount}},
        {"$inc": {"balance": -amount}},
    )
    return res.modified_count == 1


async def credit_balance(user_id: int, amount: float):
    await users_col.update_one({"_id": user_id}, {"$inc": {"balance": amount}}, upsert=True)


async def create_deposit(user_id: int, amount: float, proof_file_id: str) -> str:
    res = await deposits_col.insert_one({
        "user_id": user_id,
        "amount": amount,
        "proof_file_id": proof_file_id,
        "status": "pending",
        "created_at": datetime.now(timezone.utc),
    })
    return str(res.inserted_id)


async def get_pending_orders() -> list[dict]:
    return [doc async for doc in orders_col.find({"status": "pending"})]


async def mark_order_completed_once(order_id) -> bool:
    res = await orders_col.update_one(
        {"provider_order_id": order_id, "status": "pending"},
        {"$set": {"status": "completed", "completed_at": datetime.now(timezone.utc)}},
    )
    return res.modified_count == 1


async def mark_order_refunded_once(order_id) -> dict | None:
    return await orders_col.find_one_and_update(
        {"provider_order_id": order_id, "status": "pending"},
        {"$set": {"status": "refunded", "refunded_at": datetime.now(timezone.utc)}},
    )


async def mark_order_ban_reported(order_id, user_id: int) -> dict | None:
    return await orders_col.find_one_and_update(
        {"provider_order_id": order_id, "user_id": user_id, "status": {"$in": ["pending", "completed"]}},
        {"$set": {"status": "ban_review", "ban_reported_at": datetime.now(timezone.utc)}},
    )


async def get_stats_summary() -> dict:
    total_users = await users_col.count_documents({})
    order_rows = [
        r async for r in orders_col.aggregate([
            {"$group": {"_id": "$status", "count": {"$sum": 1}, "total": {"$sum": "$price"}}}
        ])
    ]
    by_st = {r["_id"]: r for r in order_rows}

    dep_rows = [
        r async for r in deposits_col.aggregate([
            {"$group": {"_id": "$status", "count": {"$sum": 1}, "total": {"$sum": "$amount"}}}
        ])
    ]
    dep_st = {r["_id"]: r for r in dep_rows}

    return {
        "users": total_users,
        "completed": int(by_st.get("completed", {}).get("count", 0)),
        "pending": int(by_st.get("pending", {}).get("count", 0)),
        "refunded": int(by_st.get("refunded", {}).get("count", 0)),
        "ban_review": int(by_st.get("ban_review", {}).get("count", 0)),
        "revenue": round(float(by_st.get("completed", {}).get("total", 0.0)), 2),
        "dep_approved": round(float(dep_st.get("approved", {}).get("total", 0.0)), 2),
        "dep_pending": int(dep_st.get("pending", {}).get("count", 0)),
    }
