from bson import ObjectId
from config import ADMIN_ID, SUPPORT_USERNAME
from db import users_col, stock_col, deposits_col, ensure_user
from mask import mask_with_country_code
import re

# Order alert message_id -> buyer_uid mapping
admin_order_replies: dict[int, int] = {}


def register_admin_handlers(bot):
    # /addstock <vip|random> | <Country> | <Price> | <Quantity> | <Number>
    @bot.message_handler(commands=["addstock"])
    def add_stock_cmd(message):
        if message.from_user.id != ADMIN_ID:
            return
        try:
            raw = message.text.replace("/addstock", "", 1).strip()
            cat, country, price_s, qty_s, base_num = [x.strip() for x in raw.split("|")]
            cat = cat.lower()
            if cat not in ["vip", "random"]:
                bot.reply_to(message, "Category sirf `vip` ya `random` honi chahiye.", parse_mode="Markdown")
                return

            price = int(price_s)
            qty = int(qty_s)
            if qty < 1:
                bot.reply_to(message, "Quantity kam se kam 1 honi chahiye.")
                return

            has_plus = base_num.strip().startswith("+")
            digits = re.sub(r"\D", "", base_num)
            docs = []
            masked_preview = []

            for i in range(qty):
                if qty == 1:
                    full_num = base_num.strip()
                else:
                    prefix_digits = digits[:-2] if len(digits) > 2 else ""
                    last_two = (int(digits[-2:]) + i) if len(digits) >= 2 else (int(digits) + i)
                    new_digits = f"{prefix_digits}{last_two:02d}" if len(digits) >= 2 else str(last_two)
                    full_num = f"+{new_digits}" if has_plus else new_digits

                masked = mask_with_country_code(full_num)
                masked_preview.append(masked)
                docs.append({
                    "category": cat,
                    "country": country,
                    "price": price,
                    "full_number": full_num,
                    "masked_number": masked,
                    "status": "available",
                })

            stock_col.insert_many(docs)
            preview_str = "\n".join(f"• `{m}`" for m in masked_preview[:10])
            bot.reply_to(
                message,
                (
                    f"✅ *{qty}* stock added to MongoDB!\n"
                    f"Category: *{cat}* | Country: *{country}* | Price: *₹{price}*\n\n"
                    f"Masked View:\n{preview_str}"
                ),
                parse_mode="Markdown",
            )
        except Exception:
            bot.reply_to(
                message,
                "⚠️ Format:\n`/addstock vip | India | 150 | 3 | +919876543210`",
                parse_mode="Markdown",
            )

    # Admin DM alert ka direct reply buyer ko bhejne ke liye
    @bot.message_handler(
        func=lambda m: m.from_user.id == ADMIN_ID
        and m.reply_to_message is not None
        and m.reply_to_message.message_id in admin_order_replies
    )
    def admin_reply_to_buyer(message):
        buyer_id = admin_order_replies[message.reply_to_message.message_id]
        bot.send_message(
            buyer_id,
            f"📩 *Update from @{SUPPORT_USERNAME}:*\n\n{message.text}",
            parse_mode="Markdown",
        )
        bot.reply_to(message, f"✅ Buyer `{buyer_id}` ko reply bhej diya gaya hai.", parse_mode="Markdown")

    # Logs group mein Approve / Reject
    @bot.callback_query_handler(func=lambda call: call.data.startswith(("log_app_", "log_rej_")))
    def handle_deposit_review(call):
        if call.from_user.id != ADMIN_ID:
            bot.answer_callback_query(call.id, "Sirf admin approve/reject kar sakta hai.", show_alert=True)
            return

        _, action, dep_id_str = call.data.split("_", 2)
        dep = deposits_col.find_one({"_id": ObjectId(dep_id_str)})
        if not dep or dep.get("status") != "pending":
            bot.answer_callback_query(call.id, "Already processed.")
            return

        target_uid = dep["user_id"]
        amount = dep["amount"]
        ensure_user(target_uid)

        if action == "app":
            users_col.update_one({"_id": target_uid}, {"$inc": {"balance": amount}})
            deposits_col.update_one({"_id": dep["_id"]}, {"$set": {"status": "approved"}})
            bot.send_message(
                target_uid,
                f"✅ Aapka *₹{amount}* deposit approve ho gaya aur balance add ho gaya hai!",
                parse_mode="Markdown",
            )
            bot.edit_message_caption(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                caption=call.message.caption + "\n\n✅ *APPROVED*",
                parse_mode="Markdown",
            )
        else:
            deposits_col.update_one({"_id": dep["_id"]}, {"$set": {"status": "rejected"}})
            bot.send_message(
                target_uid,
                f"❌ Aapki *₹{amount}* deposit request reject kar di gayi hai.",
                parse_mode="Markdown",
            )
            bot.edit_message_caption(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                caption=call.message.caption + "\n\n❌ *REJECTED*",
                parse_mode="Markdown",
            )
