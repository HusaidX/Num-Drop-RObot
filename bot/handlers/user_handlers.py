import asyncio
from datetime import datetime, timezone, timedelta
from aiogram import Router, F
from aiogram.filters import Command, CommandStart
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State

from bot.config import (
    BOT_USERNAME,
    ADMIN_IDS,
    LOG_GROUP_ID,
    MIN_DEPOSIT,
    UPI_ID,
    UPI_QR_SOURCE,
    MERCHANT_NAME,
    SUPPORT_USERNAME,
    UPDATES_CHANNEL_ID,
    UPDATES_URL,
    PRICE_TIERS,
    SERVERS,
    OTP_TIMEOUT_SEC,
)
from bot.database.mongodb import (
    ensure_user,
    get_balance,
    deduct_balance_atomic,
    credit_balance,
    create_deposit,
    orders_col,
    get_pending_orders,
    mark_order_completed_once,
    mark_order_refunded_once,
    mark_order_ban_reported,
)
from bot.keyboards.inline import (
    main_menu_reply,
    start_inline_kb,
    services_kb,
    servers_kb,
    countries_kb,
    tiers_kb,
    order_actions_kb,
    admin_deposit_kb,
    admin_ban_kb,
)
from bot.services.fivesim import FiveSimClient, build_upi_qr_url, to_inr

router = Router()
fivesim = FiveSimClient()
_active_pollers: set[str] = set()

_JOINED_STATUSES = {"creator", "administrator", "member"}


class DepositState(StatesGroup):
    waiting_amount = State()
    waiting_screenshot = State()


def _log_targets() -> list[int]:
    targets = set(ADMIN_IDS)
    if LOG_GROUP_ID:
        targets.add(LOG_GROUP_ID)
    return list(targets)


def _force_join_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📢 Join Updates Channel", url=UPDATES_URL)],
            [InlineKeyboardButton(text="✅ I Joined / Check", callback_data="check_join")],
        ]
    )


async def _is_user_joined(bot, user_id: int) -> bool:
    if not UPDATES_CHANNEL_ID or user_id in ADMIN_IDS:
        return True
    try:
        member = await bot.get_chat_member(UPDATES_CHANNEL_ID, user_id)
        status = getattr(member, "status", "")
        if status in _JOINED_STATUSES:
            return True
        if status == "restricted" and getattr(member, "is_member", False):
            return True
        return False
    except Exception:
        # Bot channel mein admin na ho ya API error aaye to users lock na hon
        return True


async def _require_join(event: Message | CallbackQuery) -> bool:
    uid = event.from_user.id
    if await _is_user_joined(event.bot, uid):
        return True

    text = (
        "<b>⚠️ Pehle Updates Channel Join Karein</b>\n\n"
        "Deposit ya Number buy karne se pehle hamara official channel join karna zaroori hai."
    )
    if isinstance(event, CallbackQuery):
        await event.message.answer(text, reply_markup=_force_join_kb())
        await event.answer("Pehle channel join karein.", show_alert=True)
    else:
        await event.answer(text, reply_markup=_force_join_kb())
    return False


def _parse_options(raw: dict, server_key: str) -> list[dict]:
    srv_mult = SERVERS[server_key]["mult"]
    out = []
    for country, ops in (raw or {}).items():
        if not isinstance(ops, dict):
            continue
        best = None
        for op, info in ops.items():
            cnt = int(info.get("count", 0) or 0)
            cost = float(info.get("cost", 0.0) or 0.0)
            if cnt <= 0 or cost <= 0:
                continue
            base_inr = round(to_inr(cost, apply_base_mult=True) * srv_mult, 2)
            cand = {"country": country, "operator": op, "base_inr": base_inr, "count": cnt}
            if best is None or cand["base_inr"] < best["base_inr"]:
                best = cand
        if best:
            out.append(best)
    out.sort(key=lambda x: x["base_inr"])
    return out


@router.callback_query(F.data == "check_join")
async def check_join_cb(callback: CallbackQuery):
    if await _is_user_joined(callback.bot, callback.from_user.id):
        await callback.answer("✅ Verified! Ab aap bot use kar sakte hain.", show_alert=True)
        await callback.message.answer("Welcome! Ab neeche se continue karein:", reply_markup=start_inline_kb())
    else:
        await callback.answer("❌ Aapne abhi channel join nahi kiya.", show_alert=True)


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    current_state = await state.get_state()
    if current_state is None:
        await message.answer("Koi active process nahi hai.", reply_markup=main_menu_reply)
        return
    await state.clear()
    await message.answer("Deposit cancel kar diya gaya hai.", reply_markup=main_menu_reply)


@router.message(CommandStart())
async def cmd_start(message: Message):
    await ensure_user(message.from_user.id, message.from_user.username)
    bal = await get_balance(message.from_user.id)
    await message.answer(
        f"Ahlan! <b>{BOT_USERNAME}</b>\n"
        f"Balance: <b>₹{bal:.2f}</b>\n"
        f"Updates: {UPDATES_URL} | Support: @{SUPPORT_USERNAME}",
        reply_markup=main_menu_reply,
    )
    await message.answer("Menu:", reply_markup=start_inline_kb())


@router.message(F.text == "🆘 Help")
async def cmd_help(message: Message):
    await message.answer(
        f"1) Updates channel join karein\n"
        f"2) Deposit QR (Min ₹{MIN_DEPOSIT:.0f}) -> Screenshot\n"
        "3) Service -> Server -> Country -> Tier\n"
        "4) OTP aate hi 2FA on karein.\n"
        f"Support: @{SUPPORT_USERNAME}"
    )


@router.message(F.text == "💰 Wallet")
@router.callback_query(F.data == "wallet")
async def show_wallet(event: Message | CallbackQuery):
    uid = event.from_user.id
    msg = event.message if isinstance(event, CallbackQuery) else event
    bal = await get_balance(uid)
    await msg.answer(f"Wallet: <b>₹{bal:.2f}</b>")
    if isinstance(event, CallbackQuery):
        await event.answer()


@router.message(F.text == "📱 Number")
@router.callback_query(F.data == "buy_svc")
async def buy_svc(event: Message | CallbackQuery):
    if not await _require_join(event):
        return
    msg = event.message if isinstance(event, CallbackQuery) else event
    await msg.answer("Service chunein:", reply_markup=services_kb())
    if isinstance(event, CallbackQuery):
        await event.answer()


@router.callback_query(F.data.startswith("svc:"))
async def pick_server(callback: CallbackQuery):
    if not await _require_join(callback):
        return
    svc = callback.data.split(":")[1]
    await callback.message.edit_text(f"<b>{svc.upper()}</b> — Server chunein:", reply_markup=servers_kb(svc))
    await callback.answer()


@router.callback_query(F.data.startswith("srv:"))
async def pick_country(callback: CallbackQuery):
    _, svc, srv_key = callback.data.split(":")
    await callback.answer("Live stock...")
    try:
        raw = await fivesim.get_prices(svc)
        opts = _parse_options(raw, srv_key)
    except Exception as e:
        await callback.message.answer(f"Error: {e}")
        return
    if not opts:
        await callback.message.answer("Stock khali hai.")
        return
    await callback.message.edit_text(
        f"<b>{svc.upper()}</b> • {SERVERS[srv_key]['name']}",
        reply_markup=countries_kb(svc, srv_key, opts),
    )


@router.callback_query(F.data.startswith("cnt:"))
async def pick_tier(callback: CallbackQuery):
    _, svc, srv_key, country, op, base_str = callback.data.split(":")
    base_inr = float(base_str)
    await callback.message.edit_text(
        f"{country.title()} ({op}) — Price Tier chunein:",
        reply_markup=tiers_kb(svc, srv_key, country, op, base_inr, PRICE_TIERS),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("buy:"))
async def buy_final(callback: CallbackQuery):
    if not await _require_join(callback):
        return
    _, svc, srv_key, country, op, tier_key, price_str = callback.data.split(":")
    price = float(price_str)
    uid = callback.from_user.id

    try:
        order = await fivesim.buy_number(country, op, svc)
    except Exception as e:
        await callback.message.answer(f"Buy failed: {e}")
        await callback.answer()
        return

    if not await deduct_balance_atomic(uid, price):
        try:
            await fivesim.cancel_order(order["id"])
        except Exception:
            pass
        await callback.message.answer(f"Balance kam hai (₹{price:.2f}).")
        await callback.answer()
        return

    exp = datetime.now(timezone.utc) + timedelta(seconds=OTP_TIMEOUT_SEC)
    await orders_col.insert_one({
        "user_id": uid,
        "provider_order_id": order["id"],
        "phone": order.get("phone"),
        "service": svc,
        "server": srv_key,
        "tier": tier_key,
        "price": price,
        "status": "pending",
        "expires_at": exp,
        "created_at": datetime.now(timezone.utc),
    })

    await callback.message.answer(
        f"Number: <code>{order.get('phone')}</code>\nPaid: <b>₹{price:.2f}</b> • {SERVERS[srv_key]['name']}",
        reply_markup=order_actions_kb(order["id"]),
    )
    start_poller(callback.bot, uid, order["id"], price, exp)
    await callback.answer()


@router.callback_query(F.data.startswith("cncl:"))
async def cancel_order_btn(callback: CallbackQuery):
    order_id = callback.data.split(":")[1]
    try:
        await fivesim.cancel_order(order_id)
    except Exception:
        pass
    doc = await mark_order_refunded_once(order_id)
    if doc:
        await credit_balance(int(doc["user_id"]), float(doc["price"]))
        await callback.message.answer(f"Cancelled & Refunded ₹{float(doc['price']):.2f}.")
    await callback.answer()


@router.callback_query(F.data.startswith("ban:"))
async def report_ban_btn(callback: CallbackQuery):
    order_id = callback.data.split(":")[1]
    doc = await mark_order_ban_reported(order_id, callback.from_user.id)
    if not doc:
        await callback.answer("Report nahi ho saka.", show_alert=True)
        return
    price = float(doc.get("price", 0.0))
    log_text = (
        f"🚫 <b>Ban Report</b>\n"
        f"User: <code>{callback.from_user.id}</code>\n"
        f"Order: <code>{order_id}</code>\n"
        f"Price: ₹{price:.2f}"
    )
    for target_id in _log_targets():
        try:
            kb = admin_ban_kb(order_id, callback.from_user.id, price) if target_id in ADMIN_IDS else None
            await callback.bot.send_message(target_id, log_text, reply_markup=kb)
        except Exception:
            pass
    await callback.message.answer("Ban report admin ko bhej di gayi hai.")
    await callback.answer()


@router.callback_query(F.data == "dep_start")
async def dep_start(callback: CallbackQuery, state: FSMContext):
    if not await _require_join(callback):
        return
    await state.set_state(DepositState.waiting_amount)
    await callback.message.answer(
        f"Amount (INR) likhein (Min ₹{MIN_DEPOSIT:.0f}):\nCancel karne ke liye /cancel bhejein."
    )
    await callback.answer()


@router.message(DepositState.waiting_amount)
async def dep_amt(message: Message, state: FSMContext):
    if not await _require_join(message):
        await state.clear()
        return
    try:
        amt = float(message.text.strip())
        if amt < MIN_DEPOSIT:
            await message.answer(f"Minimum deposit ₹{MIN_DEPOSIT:.0f} hai.")
            return
    except Exception:
        await message.answer(f"Valid amount likhein (Min ₹{MIN_DEPOSIT:.0f}).")
        return

    await state.update_data(amount=amt)
    await state.set_state(DepositState.waiting_screenshot)
    qr = UPI_QR_SOURCE.strip() or build_upi_qr_url(UPI_ID, MERCHANT_NAME, amt, f"ND-{message.from_user.id}")
    await message.answer_photo(
        qr,
        caption=(
            f"UPI: <code>{UPI_ID}</code>\n"
            f"Amount: <b>₹{amt:.2f}</b>\n"
            "Payment ke baad screenshot bhejein (ya /cancel karein)."
        ),
    )


@router.message(DepositState.waiting_screenshot, F.photo)
async def dep_proof(message: Message, state: FSMContext):
    amt = float((await state.get_data())["amount"])
    fid = message.photo[-1].file_id
    dep_id = await create_deposit(message.from_user.id, amt, fid)
    await state.clear()
    await message.answer("Sent for approval.")

    caption = (
        f"Deposit ₹{amt:.2f}\n"
        f"User: <code>{message.from_user.id}</code>\n"
        f"ID: <code>{dep_id}</code>"
    )
    for target_id in _log_targets():
        try:
            kb = admin_deposit_kb(dep_id) if target_id in ADMIN_IDS else None
            await message.bot.send_photo(target_id, fid, caption=caption, reply_markup=kb)
        except Exception:
            pass


@router.message(DepositState.waiting_screenshot)
async def dep_proof_invalid(message: Message):
    await message.answer(
        "Sirf <b>screenshot photo</b> bhejein — text ya file accept nahi hogi. "
        "Cancel karne ke liye /cancel dabayein."
    )


def start_poller(bot, uid: int, order_id, price: float, exp: datetime):
    k = str(order_id)
    if k in _active_pollers:
        return
    _active_pollers.add(k)
    asyncio.create_task(_poll(bot, uid, order_id, price, exp))


async def _poll(bot, uid: int, order_id, price: float, exp: datetime):
    k = str(order_id)
    try:
        while datetime.now(timezone.utc) < exp:
            await asyncio.sleep(8)
            try:
                data = await fivesim.check_order(order_id)
                sms = data.get("sms") or []
                if sms and await mark_order_completed_once(order_id):
                    code = sms[-1].get("code") or sms[-1].get("text")
                    await bot.send_message(uid, f"OTP: <code>{code}</code>")
                    return
            except Exception:
                pass
        try:
            await fivesim.cancel_order(order_id)
        except Exception:
            pass
        doc = await mark_order_refunded_once(order_id)
        if doc:
            await credit_balance(uid, float(doc.get("price", price)))
            await bot.send_message(uid, f"Timeout! Refund ₹{price:.2f}.")
    finally:
        _active_pollers.discard(k)


async def recover_pending_orders(bot):
    now = datetime.now(timezone.utc)
    for doc in await get_pending_orders():
        exp = doc.get("expires_at") or now
        if isinstance(exp, datetime) and exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        start_poller(bot, int(doc["user_id"]), doc["provider_order_id"], float(doc.get("price", 0.0)), exp)
