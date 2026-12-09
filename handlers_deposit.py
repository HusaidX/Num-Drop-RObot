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
        "💳 𝗨𝗣𝗜 𝗗𝗲𝗽𝗼𝘀𝗶𝘁 𝗗𝗲𝘁𝗮𝗶𝗹𝘀\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        f"💰 Amount: ₹{amount:.2f}\n\n"
        "🏦 Owner UPI ID:\n\n"
        f"{UPI_ID}\n\n"
        f"🔖 Unique Ref ID: {ref_id}\n\n"
        "📲 Pay using the UPI ID or scan the QR code.\n\n"
        "⚠️ Please pay the exact amount.\n\n"
        "👇 After payment, tap ✅ I Have Paid.\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "🔒 Secure Payment | Thank You!"
    )
    bot.send_message(chat_id, text, reply_markup=kb)


def _finalize_deposit(bot, chat_id: int, uid: int, username: str | None, amount: float, ref_id: str, photo_id: str, utr: str):
    from handlers_user import main_menu_keyboard

    try:
        res = deposits_col.insert_one({
            "user_id": uid,
            "username": username,
            "amount": amount,
            "ref_id": ref_id,
            "utr": utr,
            "photo_file_id": photo_id,
            "status": "pending",
        })
    except DuplicateKeyError:
        bot.send_message(chat_id, "⚠️ Yeh UTR / TRF ID pehle hi submit ho chuki hai.")
        return False

    dep_id = str(res.inserted_id)
    user_deposit_states.pop(uid, None)

    bot.send_message(
        chat_id,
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
        uname = f"@{username}" if username else "No Username"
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
    return True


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

        elif state["step"] == "awaiting_photo_or_utr":
            txt = message.text.strip()
            if txt.lower() in ("skip", "optional", "no", "none", "-"):
                if state.get("photo_id"):
                    _finalize_deposit(
                        bot=bot,
                        chat_id=message.chat.id,
                        uid=uid,
                        username=message.from_user.username,
                        amount=state["amount"],
                        ref_id=state["ref_id"],
                        photo_id=state["photo_id"],
                        utr=f"NOUTR-{state['ref_id']}",
                    )
                else:
                    bot.send_message(message.chat.id, "📸 Pehle payment screenshot bhejein:")
                return

            if re.fullmatch(r"[A-Za-z0-9]{8,25}", txt):
                state["utr"] = txt
                if state.get("photo_id"):
                    _finalize_deposit(
                        bot=bot,
                        chat_id=message.chat.id,
                        uid=uid,
                        username=message.from_user.username,
                        amount=state["amount"],
                        ref_id=state["ref_id"],
                        photo_id=state["photo_id"],
                        utr=txt,
                    )
                else:
                    bot.send_message(message.chat.id, "✅ UTR save ho gaya. Ab payment screenshot bhejein:")
            else:
                bot.send_message(
                    message.chat.id,
                    "📸 Payment screenshot bhejein (UTR optional hai; bhejna ho toh valid UTR likhein ya `skip` likhein):",
                )

    @bot.message_handler(
        content_types=["photo"],
        func=lambda m: m.from_user.id in user_deposit_states
        and user_deposit_states[m.from_user.id].get("step") == "awaiting_photo_or_utr",
    )
    def handle_deposit_photo(message):
        uid = message.from_user.id
        state = user_deposit_states[uid]
        photo_id = message.photo[-1].file_id
        state["photo_id"] = photo_id
        utr = state.get("utr") or f"NOUTR-{state['ref_id']}"
        _finalize_deposit(
            bot=bot,
            chat_id=message.chat.id,
            uid=uid,
            username=message.from_user.username,
            amount=state["amount"],
            ref_id=state["ref_id"],
            photo_id=photo_id,
            utr=utr,
        )

    @bot.callback_query_handler(func=lambda call: call.data == "dep_paid_btn")
    def handle_paid_button(call):
        uid = call.from_user.id
        ensure_user(uid, username=call.from_user.username, full_name=call.from_user.full_name)
        if uid in user_deposit_states and user_deposit_states[uid].get("step") == "awaiting_paid":
            state = user_deposit_states[uid]
            state["step"] = "awaiting_photo_or_utr"
            amount = state["amount"]
            ref_id = state["ref_id"]
            bot.answer_callback_query(call.id)

            msg = (
                "✅ 𝗣𝗮𝘆𝗺𝗲𝗻𝘁 𝗦𝘂𝗯𝗺𝗶𝘁𝘁𝗲𝗱!\n"
                "━━━━━━━━━━━━━━━━━━━━\n\n"
                "📸 Please send your payment screenshot for verification.\n\n"
                f"💰 Paid Amount: ₹{amount:.2f}\n\n"
                "🔖 Transaction Ref ID:\n"
                f"{ref_id}\n\n"
                f"💳 Owner UPI ID: {UPI_ID}\n\n"
                "🧾 UTR / UPI Reference Number: Optional\n"
                "⏳ Your payment will be verified manually.\n"
                "📤 Send your payment screenshot now.\n\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                "🙏 Thank you for your payment!"
            )
            bot.send_message(call.message.chat.id, msg)
        else:
            bot.answer_callback_query(call.id, "Pehle Deposit amount enter karein.")
