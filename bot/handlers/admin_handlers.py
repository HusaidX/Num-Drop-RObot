from bson import ObjectId
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from bot.config import ADMIN_IDS, PROVIDER_CURRENCY
from bot.database.mongodb import (
    deposits_col,
    orders_col,
    credit_balance,
    get_stats_summary,
    get_duplicate_provider_order_ids,
    get_user_summary,
    adjust_user_balance,
)
from bot.services.fivesim import FiveSimClient, to_inr

router = Router()
fivesim = FiveSimClient()


@router.message(Command("stats"))
@router.message(F.text == "📊 Stats")
async def stats_cmd(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    s = await get_stats_summary()

    fivesim_line = "5SIM Balance: <b>N/A</b>"
    try:
        prof = await fivesim.get_profile()
        raw_bal = float(prof.get("balance", 0.0) or 0.0)
        inr_bal = to_inr(raw_bal, apply_base_mult=False)
        fivesim_line = f"5SIM Balance: <b>{raw_bal:.2f} {PROVIDER_CURRENCY}</b> (~₹{inr_bal:.2f})"
    except Exception:
        pass

    await message.answer(
        f"<b>Stats</b>\n{fivesim_line}\n"
        f"Users: {s['users']}\nDone: {s['completed']} | Pending: {s['pending']}\n"
        f"Refunded: {s['refunded']} | Ban Review: {s['ban_review']}\n"
        f"Revenue: <b>₹{s['revenue']:.2f}</b>\nApproved Deposits: <b>₹{s['dep_approved']:.2f}</b> ({s['dep_pending']} pending)"
    )


@router.message(Command("user"))
async def cmd_user(message: Message):
    if not message.from_user or message.from_user.id not in ADMIN_IDS:
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip().isdigit():
        await message.answer("Usage: <code>/user &lt;user_id&gt;</code>")
        return

    target_id = int(parts[1].strip())
    info = await get_user_summary(target_id)
    if not info:
        await message.answer(f"User <code>{target_id}</code> database mein nahi mila.")
        return

    uname = f"@{info['username']}" if info["username"] else "none"
    await message.answer(
        f"<b>User Profile</b>\n"
        f"ID: <code>{info['user_id']}</code>\n"
        f"Username: {uname}\n"
        f"Balance: <b>₹{info['balance']:.2f}</b>\n"
        f"Lang: <code>{info['lang']}</code>\n"
        f"Orders: {info['orders']} | Deposits: {info['deposits']}"
    )


@router.message(Command("addbal"))
async def cmd_addbal(message: Message):
    if not message.from_user or message.from_user.id not in ADMIN_IDS:
        return
    parts = (message.text or "").split()
    if len(parts) < 3 or not parts[1].isdigit():
        await message.answer(
            "Usage: <code>/addbal &lt;user_id&gt; &lt;amount&gt;</code> "
            "(e.g. <code>/addbal 123456 50</code> ya <code>-20</code>)"
        )
        return

    target_id = int(parts[1])
    try:
        delta = float(parts[2])
    except ValueError:
        await message.answer("Valid numeric amount likhein.")
        return

    if delta == 0:
        await message.answer("Amount 0 nahi ho sakta.")
        return

    new_bal = await adjust_user_balance(target_id, delta)
    sign = "+" if delta > 0 else ""
    await message.answer(
        f"✅ Balance updated for <code>{target_id}</code>\n"
        f"Change: <b>{sign}₹{delta:.2f}</b>\n"
        f"New Balance: <b>₹{new_bal:.2f}</b>"
    )
    try:
        await message.bot.send_message(
            target_id,
            f"Admin balance update: <b>{sign}₹{delta:.2f}</b>\nNew Balance: <b>₹{new_bal:.2f}</b>",
        )
    except Exception:
        pass


@router.message(Command("dups"))
async def cmd_dups(message: Message):
    uid = message.from_user.id if message.from_user else 0
    if uid not in ADMIN_IDS:
        return

    dups = await get_duplicate_provider_order_ids(limit=20)
    if not dups:
        await message.answer("✅ Koi duplicate <code>provider_order_id</code> nahi mila.")
        return

    lines = [f"⚠️ <b>Duplicate Orders (Top {len(dups)})</b>\n"]
    for item in dups:
        pid = item.get("provider_order_id")
        cnt = item.get("count", 0)
        statuses = ", ".join(str(s) for s in (item.get("statuses") or []))
        samples = ", ".join(str(d) for d in (item.get("sample_doc_ids") or []))
        lines.append(
            f"• <code>{pid}</code> — <b>{cnt}x</b> [{statuses}]\n"
            f"  docs: <code>{samples}</code>"
        )

    report = "\n".join(lines)
    if len(report) > 3900:
        report = report[:3900] + "\n…truncated"
    await message.answer(report)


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
    await callback.message.edit_caption((callback.message.caption or "") + "\n✅ ACCEPTED")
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
    await callback.message.edit_caption((callback.message.caption or "") + "\n❌ DECLINED")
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
    await callback.message.edit_text((callback.message.text or "") + "\n💸 REFUNDED")
    await callback.answer()


@router.callback_query(F.data.startswith("ban_rej:"))
async def ban_rej(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        return
    _, order_id, uid_s = callback.data.split(":")
    await orders_col.update_one({"provider_order_id": order_id, "status": "ban_review"}, {"$set": {"status": "completed"}})
    await callback.bot.send_message(int(uid_s), "Ban report rejected.")
    await callback.message.edit_text((callback.message.text or "") + "\n🛑 REJECTED")
    await callback.answer()
