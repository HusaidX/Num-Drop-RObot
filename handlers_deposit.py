import os
import re
from pymongo.errors import DuplicateKeyError
from telebot import types
from config import LOG_GROUP_ID, UPI_ID, UPI_QR_SOURCE, MIN_DEPOSIT
from db import deposits_col, ensure_user

user_deposit_states: dict[int, dict] = {}


def _send_payment_instructions(bot, chat_id: int, amount: float):
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("✅ I Have Paid", callback_data="dep_paid_btn"))

    caption = (
        f"💳 *UPI Deposit Details*\n\n"
        f"💰 Amount to Pay: *₹{amount:g}*\n"
        f"🏦 UPI ID: `{UPI_ID}`\n\n"
        f"UPI ID ya QR scan karke payment karein, phir *✅ I Have Paid* dabayein."
    )

    if UPI_QR_SOURCE:
        src = UPI_QR_SOURCE.strip()
        if src.startswith(("http://", "https://")):
            try:
                bot.send_photo(chat_id, src, caption=caption, parse_mode="Markdown", reply_markup=kb)
                return
            except Exception:
                bot.send_message(
                    chat_id,
                    f"{caption}\n\n🔗 *QR Code Link:* {src}",
                    parse_mode="Markdown",
                    reply_markup=kb,
                )
                return

        if os.path.exists(src):
            with open(src, "rb") as photo_file:
                bot.send_photo(chat_id, photo_file, caption=caption, parse_mode="Markdown", reply_markup=kb)
            return

        try:
            bot.send_photo(chat_id, src, caption=caption, parse_mode="Markdown", reply_markup=kb)
            return
        except Exception:
            pass

    bot.send_message(chat_id, caption, parse_mode="Markdown", reply_markup=kb)


def register_deposit_handlers(bot):
    @bot.message_handler(func=lambda m: m.text == "💰 Deposit")
    def start_deposit(message):
        uid = message.from_user.id
        ensure_user(uid, username=message.from_user.username, full_name=message.from_user.full_name)
        user_deposit_states[uid] = {"step": "awaiting_amount"}

        kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
        kb.add(types.KeyboardButton("⬅️ Back"))
        bot.send_message(
            message.chat.id,
            f"💰 *Deposit*\n\nMinimum deposit: *₹{MIN_DEPOSIT:g}*\nAmount enter karein:",
            parse_mode="Markdown",
            reply_markup=kb,
        )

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
                bot.send_message(message.chat.id, "⚠️ Valid amount number mein likhein.")
                return

            if amount < MIN_DEPOSIT:
                bot.send_message(
                    message.chat.id,
                    f"⚠️ Minimum deposit *₹{MIN_DEPOSIT:g}* hai:",
                    parse_mode="Markdown",
                )
                return

            state["amount"] = round(amount, 2)
            state["step"] = "awaiting_paid"
            _send_payment_instructions(bot, message.chat.id, state["amount"])

        elif state["step"] == "awaiting_utr":
            utr = message.text.strip()
            if not re.fullmatch(r"[A-Za-z0-9]{8,22}", utr):
                bot.send_message(
                    message.chat.id,
                    "⚠️ Kripya sahi **UTR / TRF ID** bhejein:",
                    parse_mode="Markdown",
                )
                return

            try:
                res = deposits_col.insert_one({
                    "user_id": uid,
                    "username": message.from_user.username,
                    "amount": state["amount"],
                    "utr": utr,
                    "photo_file_id": state["photo_id"],
                    "status": "pending",
                })
            except DuplicateKeyError:
                bot.send_message(message.chat.id, "⚠️ Yeh UTR / TRF ID pehle hi use ho chuki hai.")
                return

            dep_id = str(res.inserted_id)
            amount = state["amount"]
            photo_id = state["photo_id"]
            user_deposit_states.pop(uid, None)

            bot.send_message(
                message.chat.id,
                "✅ Deposit request submit ho gayi hai. Verification ke baad UPI balance update hoga.",
                reply_markup=main_menu_keyboard(uid),
            )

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
                    f"🚨 *Deposit Alert*\n\n"
                    f"👤 User: `{uid}` ({uname})\n"
                    f"💵 Amount: *₹{amount:g}*\n"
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
        bot.send_message(
            message.chat.id,
            "📸 Screenshot mil gaya! Ab **TRF / UTR ID** bhejein:",
            parse_mode="Markdown",
        )

    @bot.callback_query_handler(func=lambda call: call.data == "dep_paid_btn")
    def handle_paid_button(call):
        uid = call.from_user.id
        ensure_user(uid, username=call.from_user.username, full_name=call.from_user.full_name)
        if uid in user_deposit_states and user_deposit_states[uid].get("step") == "awaiting_paid":
            user_deposit_states[uid]["step"] = "awaiting_photo"
            bot.answer_callback_query(call.id)
            bot.send_message(
                call.message.chat.id,
                "📸 Payment ka **screenshot** bhejein:",
                parse_mode="Markdown",
            )
        else:
            bot.answer_callback_query(call.id, "Pehle Deposit amount enter karein.")
