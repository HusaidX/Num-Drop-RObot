import re
from pymongo.errors import DuplicateKeyError
from telebot import types
from config import LOG_GROUP_ID, UPI_ID, MIN_DEPOSIT
from db import deposits_col, ensure_user

user_deposit_states: dict[int, dict] = {}


def main_menu_keyboard():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    kb.add(
        types.KeyboardButton("Product"),
        types.KeyboardButton("Sale Account"),
        types.KeyboardButton("Profile"),
        types.KeyboardButton("Deposit"),
        types.KeyboardButton("Support"),
    )
    return kb


def register_deposit_handlers(bot):
    @bot.message_handler(func=lambda m: m.text == "Deposit")
    def start_deposit(message):
        uid = message.from_user.id
        ensure_user(uid)
        user_deposit_states[uid] = {"step": "awaiting_amount"}

        kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
        kb.add(types.KeyboardButton("⬅️ Back"))
        bot.send_message(
            message.chat.id,
            f"💳 *Deposit*\n\nMinimum deposit: *₹{MIN_DEPOSIT}*\nAmount enter karein:",
            parse_mode="Markdown",
            reply_markup=kb,
        )

    @bot.message_handler(
        content_types=["text"],
        func=lambda m: m.from_user.id in user_deposit_states,
    )
    def handle_deposit_steps(message):
        uid = message.from_user.id
        state = user_deposit_states[uid]

        if message.text == "⬅️ Back":
            user_deposit_states.pop(uid, None)
            bot.send_message(message.chat.id, "Main Menu:", reply_markup=main_menu_keyboard())
            return

        if state["step"] == "awaiting_amount":
            if not message.text.isdigit() or int(message.text) < MIN_DEPOSIT:
                bot.send_message(
                    message.chat.id,
                    f"⚠️ Kam se kam *₹{MIN_DEPOSIT}* amount daalein:",
                    parse_mode="Markdown",
                )
                return

            amount = int(message.text)
            state["amount"] = amount
            state["step"] = "awaiting_paid"

            kb = types.InlineKeyboardMarkup()
            kb.add(types.InlineKeyboardButton("✅ I Have Paid", callback_data="dep_paid_btn"))
            bot.send_message(
                message.chat.id,
                (
                    f"💰 Amount: *₹{amount}*\n"
                    f"🏦 UPI ID: `{UPI_ID}`\n\n"
                    "Payment karne ke baad *✅ I Have Paid* dabayein:"
                ),
                parse_mode="Markdown",
                reply_markup=kb,
            )

        elif state["step"] == "awaiting_utr":
            utr = message.text.strip()
            if not re.fullmatch(r"\d{12}", utr):
                bot.send_message(
                    message.chat.id,
                    "⚠️ Kripya sahi **12-digit UTR** bhejein:",
                    parse_mode="Markdown",
                )
                return

            try:
                res = deposits_col.insert_one({
                    "user_id": uid,
                    "amount": state["amount"],
                    "utr": utr,
                    "photo_file_id": state["photo_id"],
                    "status": "pending",
                })
            except DuplicateKeyError:
                bot.send_message(message.chat.id, "⚠️ Yeh UTR pehle hi submit ho chuka hai.")
                return

            dep_id = str(res.inserted_id)
            amount = state["amount"]
            photo_id = state["photo_id"]
            user_deposit_states.pop(uid, None)

            bot.send_message(
                message.chat.id,
                "✅ Deposit request bhej di gayi hai. Verification ke baad balance add hoga.",
                reply_markup=main_menu_keyboard(),
            )

            log_kb = types.InlineKeyboardMarkup(row_width=2)
            log_kb.add(
                types.InlineKeyboardButton("✅ Approve", callback_data=f"log_app_{dep_id}"),
                types.InlineKeyboardButton("❌ Reject", callback_data=f"log_rej_{dep_id}"),
            )
            bot.send_photo(
                LOG_GROUP_ID,
                photo_id,
                caption=(
                    f"🚨 *Deposit Alert*\n\n"
                    f"👤 User ID: `{uid}`\n"
                    f"💵 Amount: *₹{amount}*\n"
                    f"🧾 UTR: `{utr}`"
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
            "📸 Screenshot mil gaya! Ab **12-digit UTR** bhejein:",
            parse_mode="Markdown",
        )

    @bot.callback_query_handler(func=lambda call: call.data == "dep_paid_btn")
    def handle_paid_button(call):
        uid = call.from_user.id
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
