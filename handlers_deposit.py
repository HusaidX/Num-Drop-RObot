import os
import random
import re
from datetime import datetime, timezone
from pymongo.errors import DuplicateKeyError
from telebot import types
from config import LOG_GROUP_ID, UPI_ID, UPI_QR_SOURCE, MIN_DEPOSIT
from db import deposits_col, ensure_user

user_deposit_states: dict[int, dict] = {}


def _generate_ref_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    rand_digits = random.randint(100000, 999999)
    return f"DEP-{stamp}-{rand_digits}"


def _send_deposit_intro(bot, chat_id: int):
    caption = (
        "💳 𝗡𝘂𝗺𝗗𝗿𝗼𝗽𝗥𝗼𝗯𝗼𝘁\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "✨ 𝗖𝗵𝗼𝗼𝘀𝗲 𝗬𝗼𝘂𝗿 𝗣𝗮𝘆𝗺𝗲𝗻𝘁 𝗠𝗲𝘁𝗵𝗼𝗱:\n\n"
        "📲 𝗨𝗣𝗜 𝗗𝗘𝗣𝗢𝗦𝗜𝗧\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        f"✅ Minimum Amount: ₹{MIN_DEPOSIT:g}\n"
        "📸 Screenshot Required for Verification\n"
        "⏳ Balance Added After Manual Approval (Within 12 Hours)\n\n"
        "🚨 PAYMENT RULES\n"
        "• Use your personal bank/UPI account only.\n"
        "• Third-party payments are not accepted.\n"
        "• Every transaction is subject to verification.\n\n"
        f"💵 Enter Your Amount (Min. ₹{MIN_DEPOSIT:g}):"
    )
    if UPI_QR_SOURCE:
        src = UPI_QR_SOURCE.strip()
        if src.startswith(("http://", "https://")):
            try:
                bot.send_photo(chat_id, src, caption=caption)
                return
            except Exception:
                bot.send_message(chat_id, f"{caption}\n\n🔗 QR Link: {src}")
                return
        if os.path.exists(src):
            with open(src, "rb") as f:
                bot.send_photo(chat_id, f, caption=caption)
            return
        try:
            bot.send_photo(chat_id, src, caption=caption)
            return
        except Exception:
            pass

    bot.send_message(chat_id, caption)


def _send_payment_card(bot, chat_id: int, amount: float, ref_id: str):
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("✅ I Have Paid", callback_data="dep_paid_btn"))

    text = (
        "💳 𝗡𝘂𝗺𝗗𝗿𝗼𝗽𝗥𝗼𝗯𝗼𝘁 – 𝗨𝗣𝗜 𝗣𝗮𝘆𝗺𝗲𝗻𝘁\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        f"💰 Amount: ₹{amount:.2f}\n\n"
        f"🔖 Unique Ref ID:\n\n{ref_id}\n\n"
        "🔄 A new unique Ref ID will be generated for every payment.\n\n"
        f"💳 UPI ID:\n\n{UPI_ID}\n\n"
        f"⚠️ Pay EXACTLY ₹{amount:.2f}.\n\n"
        "📸 After payment, tap ✅ I Have Paid and upload your payment screenshot.\n\n"
        "🔴 Pay only from your own UPI account. Third-party payments will NOT be credited.\n\n"
        "⏱️ QR Validity: 15 Minutes\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "🙏 Thank you for using NumDropRObot!"
    )
    bot.send_message(chat_id, text, reply_markup=kb)


def register_deposit_handlers(bot):
    @bot.message_handler(func=lambda m: m.text == "💰 Deposit")
    def start_deposit(message):
        uid = message.from_user.id
        ensure_user(uid, username=message.from_user.username, full_name=message.from_user.full_name)
        user_deposit_states[uid] = {"step": "awaiting_amount"}

        kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
        kb.add(types.KeyboardButton("⬅️ Back"))
        bot.send_message(message.chat.id, "Opening deposit menu...", reply_markup=kb)
        _send_deposit_intro(bot, message.chat.id)

    @bot.message_handler(
        content_types=["text"],
        func=lambda m: m.from_user.id in user_deposit_states,
    )
    def handle_deposit_steps(message):
        from handlers_user import main_menu_keyboard

        uid = message.from_user.id
        state = user_deposit_states[uid]

        if message.text == "⬅️ Back":
            user_deposit_states.pop(uid, None)
            bot.send_message(message.chat.id, "Main Menu:", reply_markup=main_menu_keyboard(uid))
            return

        if state["step"] == "awaiting_amount":
            try:
                amount = float(message.text.strip())
            except ValueError:
                bot.send_message(message.chat.id, f"⚠️ Valid amount enter karein (Min. ₹{MIN_DEPOSIT:g}):")
                return

            if amount < MIN_DEPOSIT:
                bot.send_message(message.chat.id, f"⚠️ Minimum amount ₹{MIN_DEPOSIT:g} hai. Dobara enter karein:")
                return

            ref_id = _generate_ref_id()
            state["amount"] = round(amount, 2)
            state["ref_id"] = ref_id
            state["step"] = "awaiting_paid"
            _send_payment_card(bot, message.chat.id, state["amount"], ref_id)

        elif state["step"] == "awaiting_utr":
            utr = message.text.strip()
            if not re.fullmatch(r"[A-Za-z0-9]{8,25}", utr):
                bot.send_message(message.chat.id, "⚠️ Kripya sahi UTR / TRF ID bhejein:")
                return

            try:
                res = deposits_col.insert_one({
                    "user_id": uid,
                    "username": message.from_user.username,
                    "amount": state["amount"],
                    "ref_id": state["ref_id"],
                    "utr": utr,
                    "photo_file_id": state["photo_id"],
                    "status": "pending",
                })
            except DuplicateKeyError:
                bot.send_message(message.chat.id, "⚠️ Yeh UTR / TRF ID pehle hi submit ho chuki hai.")
                return

            dep_id = str(res.inserted_id)
            amount = state["amount"]
            ref_id = state["ref_id"]
            photo_id = state["photo_id"]
            user_deposit_states.pop(uid, None)

            bot.send_message(
                message.chat.id,
                (
                    "✅ *Deposit Request Submitted!*\n\n"
                    f"💰 Amount: *₹{amount:.2f}*\n"
                    f"🔖 Ref ID: `{ref_id}`\n"
                    f"🧾 TRF / UTR: `{utr}`\n\n"
                    "⏳ *12 ghante* mein aapka payment verify karke aapke account (UPI balance) mein add ho jayega."
                ),
                parse_mode="Markdown",
                reply_markup=main_menu_keyboard(uid),
            )

            if LOG_GROUP_ID:
                log_kb = types.InlineKeyboardMarkup(row_width=2)
                log_kb.add(
                    types.InlineKeyboardButton("✅ Approve", callback_data=f"log_app_{dep_id}"),
                    types.InlineKeyboardButton("❌ Reject", callback_data=f"log_rej_{dep_id}"),
                )
                uname = f"@{message.from_user.username}" if message.from_user.username else "No Username"
                bot.send_photo(
                    LOG_GROUP_ID,
                    photo_id,
                    caption=(
                        "🚨 *Deposit Alert*\n\n"
                        f"👤 User: `{uid}` ({uname})\n"
                        f"🔖 Ref ID: `{ref_id}`\n"
                        f"💵 Amount: *₹{amount:.2f}*\n"
                        f"🧾 TRF / UTR: `{utr}`"
                    ),
                    parse_mode="Markdown",
                    reply_markup=log_kb,
                )

    @bot.message_handler(
        content_types=["photo"],
        func=lambda m: m.from_user.id in user_deposit_states
        and user_deposit_states[m.from_user.id].get("step") == "awaiting_photo",
    )
    def handle_deposit_photo(message):
        uid = message.from_user.id
        user_deposit_states[uid]["photo_id"] = message.photo[-1].file_id
        user_deposit_states[uid]["step"] = "awaiting_utr"
        bot.send_message(message.chat.id, "📸 Screenshot mil gaya! Ab UTR / TRF ID bhejein:")

    @bot.callback_query_handler(func=lambda call: call.data == "dep_paid_btn")
    def handle_paid_button(call):
        uid = call.from_user.id
        ensure_user(uid, username=call.from_user.username, full_name=call.from_user.full_name)
        if uid in user_deposit_states and user_deposit_states[uid].get("step") == "awaiting_paid":
            user_deposit_states[uid]["step"] = "awaiting_photo"
            bot.answer_callback_query(call.id)
            bot.send_message(call.message.chat.id, "📸 Payment ka screenshot bhejein:")
        else:
            bot.answer_callback_query(call.id, "Pehle Deposit amount enter karein.")
