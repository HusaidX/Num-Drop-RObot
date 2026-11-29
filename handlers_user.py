from bson import ObjectId
from telebot import types
from config import ADMIN_ID, SUPPORT_USERNAME
from db import users_col, stock_col, orders_col, ensure_user
from handlers_deposit import main_menu_keyboard, user_deposit_states
from handlers_admin import admin_order_replies


def register_user_handlers(bot):
    @bot.message_handler(commands=["start"])
    def start_cmd(message):
        uid = message.from_user.id
        parts = message.text.split()
        ref_by = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
        ensure_user(uid, ref_by=ref_by)
        user_deposit_states.pop(uid, None)
        bot.send_message(
            message.chat.id,
            "Welcome! Menu se apna option chunein:",
            reply_markup=main_menu_keyboard(),
        )

    @bot.message_handler(func=lambda m: m.text == "Profile")
    def profile_cmd(message):
        uid = message.from_user.id
        ensure_user(uid)
        user_doc = users_col.find_one({"_id": uid}) or {"balance": 0}
        bot_user = bot.get_me().username
        ref_link = f"https://t.me/{bot_user}?start={uid}"
        bot.send_message(
            message.chat.id,
            (
                f"👤 *Profile*\n\n"
                f"🆔 User ID: `{uid}`\n"
                f"💰 Balance: *₹{user_doc.get('balance', 0)}*\n"
                f"🔗 Referral Link:\n`{ref_link}`"
            ),
            parse_mode="Markdown",
        )

    @bot.message_handler(func=lambda m: m.text == "Sale Account")
    def sale_account_cmd(message):
        sale_text = (
            "Send the account's phone number\n"
            "Enter the login code Telegram sends\n"
            "Enter the 2FA password (if any)\n"
            "Withdraw anytime —  UPI\n\n"
            "Ya ham DM sa sab karanga \n"
            "━━━━━━━━━━━━━━━━━━\n"
            "⚠️ Only sell accounts you own."
        )
        kb = types.InlineKeyboardMarkup()
        kb.add(
            types.InlineKeyboardButton(
                f"💬 DM @{SUPPORT_USERNAME}", url=f"https://t.me/{SUPPORT_USERNAME}"
            )
        )
        bot.send_message(message.chat.id, sale_text, reply_markup=kb)

    @bot.message_handler(func=lambda m: m.text == "Support")
    def support_cmd(message):
        kb = types.InlineKeyboardMarkup()
        kb.add(
            types.InlineKeyboardButton(
                f"@{SUPPORT_USERNAME}", url=f"https://t.me/{SUPPORT_USERNAME}"
            )
        )
        bot.send_message(
            message.chat.id,
            f"📞 *Support*\n\nTelegram: @{SUPPORT_USERNAME}",
            parse_mode="Markdown",
            reply_markup=kb,
        )

    @bot.message_handler(func=lambda m: m.text == "Product")
    def product_cmd(message):
        kb = types.InlineKeyboardMarkup(row_width=1)
        kb.add(
            types.InlineKeyboardButton("vip number", callback_data="cat_vip"),
            types.InlineKeyboardButton("Random numbers", callback_data="cat_random"),
        )
        bot.send_message(
            message.chat.id,
            "🛒 *Products*\n\nCategory chunein:",
            parse_mode="Markdown",
            reply_markup=kb,
        )

    @bot.callback_query_handler(func=lambda call: call.data.startswith(("cat_", "cntry_", "pick_", "cbuy_", "cancel_cbuy")))
    def user_product_callbacks(call):
        data = call.data
        uid = call.from_user.id
        ensure_user(uid)

        if data in ["cat_vip", "cat_random"]:
            cat = "vip" if data == "cat_vip" else "random"
            pipeline = [
                {"$match": {"category": cat, "status": "available"}},
                {"$group": {"_id": "$country", "min_price": {"$min": "$price"}, "count": {"$sum": 1}}},
                {"$sort": {"_id": 1}},
            ]
            countries = list(stock_col.aggregate(pipeline))
            if not countries:
                bot.answer_callback_query(call.id, "Stock empty hai.", show_alert=True)
                return

            kb = types.InlineKeyboardMarkup(row_width=1)
            for c in countries:
                kb.add(
                    types.InlineKeyboardButton(
                        f"{c['_id']} : [ ₹{c['min_price']} | {c['count']} ]",
                        callback_data=f"cntry_{cat}_{c['_id']}",
                    )
                )
            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text=f"🌍 *{cat.upper()}* — Country chunein:",
                parse_mode="Markdown",
                reply_markup=kb,
            )

        elif data.startswith("cntry_"):
            _, cat, country = data.split("_", 2)
            items = list(
                stock_col.find(
                    {"category": cat, "country": country, "status": "available"}
                ).limit(20)
            )
            if not items:
                bot.answer_callback_query(call.id, "Is country mein stock nahi hai.", show_alert=True)
                return

            lines = "\n".join(f"• `{it['masked_number']}` — ₹{it['price']}" for it in items)
            kb = types.InlineKeyboardMarkup(row_width=1)
            for it in items:
                kb.add(
                    types.InlineKeyboardButton(
                        f"{it['masked_number']} — ₹{it['price']}",
                        callback_data=f"pick_{str(it['_id'])}",
                    )
                )
            kb.add(types.InlineKeyboardButton("« Back", callback_data=f"cat_{cat}"))

            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text=f"📱 *{country}* ({cat.upper()}) — Stock:\n\n{lines}",
                parse_mode="Markdown",
                reply_markup=kb,
            )

        elif data.startswith("pick_"):
            oid = ObjectId(data.split("_", 1)[1])
            it = stock_col.find_one({"_id": oid, "status": "available"})
            if not it:
                bot.answer_callback_query(call.id, "Number available nahi hai.", show_alert=True)
                return

            kb = types.InlineKeyboardMarkup(row_width=2)
            kb.add(
                types.InlineKeyboardButton("Confirm Buy", callback_data=f"cbuy_{str(oid)}"),
                types.InlineKeyboardButton("Cancel", callback_data="cancel_cbuy"),
            )
            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text=(
                    f"🛒 *Confirm Buy*\n\n"
                    f"Country: *{it['country']}*\n"
                    f"Number: `{it['masked_number']}`\n"
                    f"Price: *₹{it['price']}*"
                ),
                parse_mode="Markdown",
                reply_markup=kb,
            )

        elif data == "cancel_cbuy":
            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text="❌ Cancelled.",
            )

        elif data.startswith("cbuy_"):
            oid = ObjectId(data.split("_", 1)[1])
            it = stock_col.find_one({"_id": oid, "status": "available"})
            if not it:
                bot.answer_callback_query(call.id, "Yeh number abhi bik gaya hai.", show_alert=True)
                return

            price = it["price"]
            user_doc = users_col.find_one({"_id": uid}) or {"balance": 0}
            bal = user_doc.get("balance", 0)

            if bal < price:
                bot.answer_callback_query(
                    call.id,
                    f"Balance kam hai! Price: ₹{price}, Balance: ₹{bal}",
                    show_alert=True,
                )
                return

            # Atomically mark number as sold first
            sold_doc = stock_col.find_one_and_update(
                {"_id": oid, "status": "available"},
                {"$set": {"status": "sold", "buyer_id": uid}},
            )
            if not sold_doc:
                bot.answer_callback_query(call.id, "Dobara try karein.", show_alert=True)
                return

            # Deduct balance
            users_col.update_one({"_id": uid}, {"$inc": {"balance": -price}})

            order_res = orders_col.insert_one({
                "user_id": uid,
                "stock_id": oid,
                "country": it["country"],
                "full_number": it["full_number"],
                "price": price,
                "status": "paid_waiting_otp",
            })

            new_bal = bal - price
            bot.answer_callback_query(call.id, "Balance cut ho gaya!")
            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text=(
                    f"✅ *Order Confirmed*\n"
                    f"Order ID: `{order_res.inserted_id}`\n"
                    f"Country: *{it['country']}*\n"
                    f"Deducted: *₹{price}*\n"
                    f"Remaining Balance: *₹{new_bal}*"
                ),
                parse_mode="Markdown",
            )

            uname = f"@{call.from_user.username}" if call.from_user.username else "No Username"
            admin_msg = bot.send_message(
                ADMIN_ID,
                (
                    f"📩 *New Order*\n\n"
                    f"👤 Buyer: `{uid}` ({uname})\n"
                    f"🌍 Country: *{it['country']}*\n"
                    f"📞 Number: `{it['full_number']}`\n"
                    f"💰 Deducted: *₹{price}*\n\n"
                    f"💡 Is message ko **Reply** karke time ya OTP bhejein."
                ),
                parse_mode="Markdown",
            )
            admin_order_replies[admin_msg.message_id] = uid
