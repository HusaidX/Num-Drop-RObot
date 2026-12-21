from bson import ObjectId
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from bot.config import ADMIN_IDS
from bot.database.mongodb import deposits_col, orders_col, credit_balance, get_stats_summary

router = Router()


@router.message(Command("stats"))
@router.message(F.text == "📊 Stats")
async def stats_cmd(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    s = await get_stats_summary()
    await message.answer(
        f"<b>Stats</b>\nUsers: {s['users']}\nDone: {s['completed']} | Pending: {s['pending']}\n"
        f"Refunded: {s['refunded']} | Ban Review: {s['ban_review']}\n"
        f"Revenue: <b>₹{s['revenue']:.2f}</b>\nApproved Deposits: <b>₹{s['dep_approved']:.2f}</b> ({s['dep_pending']} pending)"
    )


@router.callback_query(F.data.startswith("dep_ok:"))
async def dep_ok(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        return
    dep_id = callback.data.split(":")[1]
    dep = await deposits_col.find_one_and_update({"_id": ObjectId(dep_id), "status": "pending"}, {"$set": {"status": "approved"}})
    if not dep:
        await callback.answer("Done.", show_alert=True)
        return
    await credit_balance(int(dep["user_id"]), float(dep["amount"]))
    await callback.message.edit_caption(callback.message.caption + "\n✅ ACCEPTED")
    await callback.bot.send_message(int(dep["user_id"]), f"Deposit ₹{float(dep['amount']):.2f} approved!")
    await callback.answer()


@router.callback_query(F.data.startswith("dep_no:"))
async def dep_no(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        return
    dep_id = callback.data.split(":")[1]
    dep = await deposits_col.find_one_and_update({"_id": ObjectId(dep_id), "status": "pending"}, {"$set": {"status": "declined"}})
    if not dep:
        await callback.answer("Done.", show_alert=True)
        return
    await callback.message.edit_caption(callback.message.caption + "\n❌ DECLINED")
    await callback.bot.send_message(int(dep["user_id"]), "Deposit declined.")
    await callback.answer()


@router.callback_query(F.data.startswith("ban_ref:"))
async def ban_ref(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        return
    _, order_id, uid_s, price_s = callback.data.split(":")
    res = await orders_col.update_one({"provider_order_id": order_id, "status": "ban_review"}, {"$set": {"status": "refunded"}})
    if res.modified_count:
        await credit_balance(int(uid_s), float(price_s))
        await callback.bot.send_message(int(uid_s), f"Ban verified! Refund ₹{float(price_s):.2f}.")
    await callback.message.edit_text(callback.message.text + "\n💸 REFUNDED")
    await callback.answer()


@router.callback_query(F.data.startswith("ban_rej:"))
async def ban_rej(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        return
    _, order_id, uid_s = callback.data.split(":")
    await orders_col.update_one({"provider_order_id": order_id, "status": "ban_review"}, {"$set": {"status": "completed"}})
    await callback.bot.send_message(int(uid_s), "Ban report rejected.")
    await callback.message.edit_text(callback.message.text + "\n🛑 REJECTED")
    await callback.answer()
