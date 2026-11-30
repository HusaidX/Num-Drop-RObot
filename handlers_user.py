import math
from bson import ObjectId
from telebot import types
from config import ADMIN_ID, SUPPORT_USERNAME, UPDATES_URL
from db import users_col, categories_col, products_col, orders_col, ensure_user, log_transaction
from handlers_deposit import user_deposit_states
from handlers_admin import admin_order_replies
from mask import format_display_number

PAGE_SIZE = 16  # 2 columns x 8 rows like reference grid

START_WELCOME_TEXT = (
    "🛒 Choose the items you need:\n\n"
    "❗️ If you have not used our products before, please make a small test purchase "
    "first to avoid unnecessary disputes! Thank you for your cooperation"
)


def main_menu_keyboard(uid: int):
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    cats = [c["name"] for c in categories_col.find({}).sort("name", 1)]
    if not cats:
        cats = ["Telegram", "WhatsApp", "Instagram", "Other"]

    cat_buttons = [types.KeyboardButton(c) for c in cats]
    for i in range(0, len(cat_buttons), 2):
        kb.row(*cat_buttons[i : i + 2])

    kb.row(
        types.KeyboardButton("My Balance"),
        types.KeyboardButton("My Orders"),
    )
    kb.row(
        types.KeyboardButton("Support"),
        types.KeyboardButton("📢 Updates"),
    )
    if uid == ADMIN_ID:
        kb.row(types.KeyboardButton("🛠 Admin Panel"))
    return kb


def _available_types_for_service(service: str) -> list[str]:
    found = []
    for ptype in ["VIP", "Normal"]:
        cnt = products_col.count_documents({
            "service": service,
            "product_type": ptype,
            "active": True,
            "quantity": {"$gt": 0},
        })
        if cnt > 0:
            found.append(ptype)
    return found


def _send_country_grid(bot, chat_id, message_id, service: str, ptype: str, page: int):
    items = list(
        products_col.find({
            "service": service,
            "product_type": ptype,
            "active": True,
            "quantity": {"$gt": 0},
        }).sort("country_label", 1)
    )
    if not items:
        bot.edit_message_text(
            chat_id=chat_id,
            message_id=message_id,
            text="Currently No Numbers Available. Please Check Again Later.",
        )
        return

    total_pages = max(1, math.ceil(len(items) / PAGE_SIZE))
    page = max(1, min(page, total_pages))
    start = (page - 1) * PAGE_SIZE
    page_items = items[start : start + PAGE_SIZE]

    kb = types.InlineKeyboardMarkup(row_width=2)
    row_btns = []
    for it in page_items:
        label = f"{it['country_label']} · ₹{it['price']}"
        row_btns.append(types.InlineKeyboardButton(label, callback_data=f"prod_{it['product_id']}"))
        if len(row_btns) == 2:
            kb.row(*row_btns)
            row_btns = []
    if row_btns:
        kb.row(*row_btns)

    nav_btns = []
    if page > 1:
        nav_btns.append(
            types.InlineKeyboardButton("⬅️ Prev", callback_data=f"grid_{service}_{ptype}_{page - 1}")
        )
    if page < total_pages:
        nav_btns.append(
            types.InlineKeyboardButton("Next ➡️", callback_data=f"grid_{service}_{ptype}_{page + 1}")
        )
    if nav_btns:
        kb.row(*nav_btns)

    kb.row(types.InlineKeyboardButton("« Back", callback_data=f"srvmenu_{service}"))

    text = (
        f"🌐 *{service} — {ptype}*\n\n"
        f"Choose a country. Price shown is per unit:\n"
        f"📄 Page {page} of {total_pages}"
    )
    bot.edit_message_text(
        chat_id=chat_id,
        message_id=message_id,
        text=text,
        parse_mode="Markdown",
        reply_markup=kb,
    )


def register_user_handlers(bot):
    @bot.message_handler(commands=["start"])
    def start_cmd(message):
        uid = message.from_user.id
        parts = message.text.split()
        ref_by = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
        ensure_user(uid, username=message.from_user.username, ref_by=ref_by)
        user_deposit_states.pop(uid, None)
        bot.send_message(
            message.chat.id,
            START_WELCOME_TEXT,
            reply_markup=main_menu_keyboard(uid),
        )

    @bot.message_handler(commands=["products"])
    def products_cmd(message):
        uid = message.from_user.id
        ensure_user(uid, username=message.from_user.username)
        cats = [c["name"] for c in categories_col.find({}).sort("name", 1)]
        kb = types.InlineKeyboardMarkup(row_width=2)
        for c in cats:
            kb.add(types.InlineKeyboardButton(c, callback_data=f"srvmenu_{c}"))
        bot.send_message(message.chat.id, "🛒 Select a service:", reply_markup=kb)

    @bot.message_handler(commands=["balance"])
    @bot.message_handler(func=lambda m: m.text == "My Balance")
    def balance_cmd(message):
        uid = message.from_user.id
        ensure_user(uid, username=message.from_user.username)
        doc = users_col.find_one({"_id": uid}) or {"balance": 0}
        bot_user = bot.get_me().username
        ref_link = f"https://t.me/{bot_user}?start={uid}"
        bot.send_message(
            message.chat.id,
            (
                f"💰 *My Balance*\n\n"
                f"🆔 User ID: `{uid}`\n"
                f"💵 Balance: *₹{doc.get('balance', 0)}*\n"
                f"🔗 Referral Link:\n`{ref_link}`"
            ),
            parse_mode="Markdown",
        )

    @bot.message_handler(commands=["myorders"])
    @bot.message_handler(func=lambda m: m.text == "My Orders")
    def my_orders_cmd(message):
        uid = message.from_user.id
        ensure_user(uid, username=message.from_user.username)
        orders = list(orders_col.find({"user_id": uid}).sort("_id", -1).limit(10))
        if not orders:
            bot.send_message(message.chat.id, "📦 Aapke abhi tak koi orders nahi hain.")
            return
        lines = []
        for o in orders:
            num_txt = "Number Hidden" if o.get("is_hidden") else f"`{o.get('number_display', '')}`"
            lines.append(
                f"• `{o['product_id']}` | *{o['service']} {o['product_type']}* | "
                f"{o['country_label']} | {num_txt} | *₹{o['price']}*"
            )
        bot.send_message(
            message.chat.id,
            "📦 *My Orders (Last 10)*\n\n" + "\n".join(lines),
            parse_mode="Markdown",
        )

    @bot.message_handler(commands=["support"])
    @bot.message_handler(func=lambda m: m.text == "Support")
    def support_cmd(message):
        kb = types.InlineKeyboardMarkup()
        kb.add(
            types.InlineKeyboardButton(
                f"Contact @{SUPPORT_USERNAME}", url=f"https://t.me/{SUPPORT_USERNAME}"
            )
        )
        bot.send_message(
            message.chat.id,
            f"📞 *Support*\n\nTelegram: @{SUPPORT_USERNAME}",
            parse_mode="Markdown",
            reply_markup=kb,
        )

    @bot.message_handler(func=lambda m: m.text == "📢 Updates")
    def updates_cmd(message):
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton("📢 Join Updates Channel", url=UPDATES_URL))
        bot.send_message(
            message.chat.id,
            f"📢 *Updates Channel*\n\n{UPDATES_URL}",
            parse_mode="Markdown",
            reply_markup=kb,
        )

    @bot.message_handler(
        func=lambda m: categories_col.find_one({"name": m.text}) is not None
    )
    def service_button_handler(message):
        service = message.text
        uid = message.from_user.id
        ensure_user(uid, username=message.from_user.username)
        avail_types = _available_types_for_service(service)
        if not avail_types:
            bot.send_message(
                message.chat.id,
                "Currently No Numbers Available. Please Check Again Later.",
            )
            return

        kb = types.InlineKeyboardMarkup(row_width=1)
        for ptype in avail_types:
            kb.add(
                types.InlineKeyboardButton(
                    f"{service} {ptype}", callback_data=f"grid_{service}_{ptype}_1"
                )
            )
        bot.send_message(
            message.chat.id,
            f"🛒 *{service}* — Select Type:",
            parse_mode="Markdown",
            reply_markup=kb,
        )

    @bot.callback_query_handler(
        func=lambda call: call.data.startswith(("srvmenu_", "grid_", "prod_", "buy_", "cancel_buy"))
    )
    def product_flow_callbacks(call):
        data = call.data
        uid = call.from_user.id
        ensure_user(uid, username=call.from_user.username)

        if data.startswith("srvmenu_"):
            service = data.split("_", 1)[1]
            avail_types = _available_types_for_service(service)
            if not avail_types:
                bot.edit_message_text(
                    chat_id=call.message.chat.id,
                    message_id=call.message.message_id,
                    text="Currently No Numbers Available. Please Check Again Later.",
                )
                return
            kb = types.InlineKeyboardMarkup(row_width=1)
            for ptype in avail_types:
                kb.add(
                    types.InlineKeyboardButton(
                        f"{service} {ptype}", callback_data=f"grid_{service}_{ptype}_1"
                    )
                )
            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text=f"🛒 *{service}* — Select Type:",
                parse_mode="Markdown",
                reply_markup=kb,
            )

        elif data.startswith("grid_"):
            _, service, ptype, page_s = data.split("_", 3)
            _send_country_grid(
                bot, call.message.chat.id, call.message.message_id, service, ptype, int(page_s)
            )

        elif data.startswith("prod_"):
            pid = data.split("_", 1)[1]
            p = products_col.find_one({"product_id": pid, "active": True, "quantity": {"$gt": 0}})
            if not p:
                bot.answer_callback_query(call.id, "Currently No Numbers Available.", show_alert=True)
                return

            is_hidden = bool(p.get("is_hidden", False))
            disp_num = format_display_number(p.get("number_raw"), is_hidden=is_hidden)
            stock_status = "Stock Available" if p["quantity"] > 0 else "Out of Stock"

            kb = types.InlineKeyboardMarkup(row_width=1)
            kb.add(types.InlineKeyboardButton("✅ Confirm Buy", callback_data=f"buy_{pid}"))
            if is_hidden:
                kb.add(
                    types.InlineKeyboardButton(
                        "💬 Contact Admin", url=f"https://t.me/{SUPPORT_USERNAME}"
                    )
                )
            kb.add(types.InlineKeyboardButton("Cancel", callback_data="cancel_buy"))

            text = (
                f"📱 *Product Details*\n\n"
                f"🆔 ID: `{p['product_id']}`\n"
                f"📦 Service: *{p['service']} ({p['product_type']})*\n"
                f"🌍 Country: *{p['country_label']}*\n"
                f"📞 Number: `{disp_num}`\n"
                f"📊 Status: *{stock_status}*\n"
                f"💰 Price: *₹{p['price']}*"
            )
            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text=text,
                parse_mode="Markdown",
                reply_markup=kb,
            )

        elif data == "cancel_buy":
            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text="❌ Purchase cancelled.",
            )

        elif data.startswith("buy_"):
            pid = data.split("_", 1)[1]
            p = products_col.find_one({"product_id": pid, "active": True, "quantity": {"$gt": 0}})
            if not p:
                bot.answer_callback_query(call.id, "Product unavailable.", show_alert=True)
                return

            price = int(p["price"])
            user_doc = users_col.find_one({"_id": uid}) or {"balance": 0}
            bal = int(user_doc.get("balance", 0))
            if bal < price:
                bot.answer_callback_query(
                    call.id,
                    f"Insufficient balance! Needed: ₹{price}, Available: ₹{bal}",
                    show_alert=True,
                )
                return

            # Atomic balance deduction first
            deducted_user = users_col.find_one_and_update(
                {"_id": uid, "balance": {"$gte": price}},
                {"$inc": {"balance": -price}},
                return_document=True,
            )
            if not deducted_user:
                bot.answer_callback_query(call.id, "Insufficient balance.", show_alert=True)
                return

            # Atomic stock decrement; refund balance if stock ran out concurrently
            updated_prod = products_col.find_one_and_update(
                {"product_id": pid, "active": True, "quantity": {"$gt": 0}},
                {"$inc": {"quantity": -1}},
                return_document=True,
            )
            if not updated_prod:
                users_col.update_one({"_id": uid}, {"$inc": {"balance": price}})
                bot.answer_callback_query(call.id, "Out of stock. Balance refunded.", show_alert=True)
                return

            if updated_prod["quantity"] <= 0:
                products_col.update_one({"product_id": pid}, {"$set": {"active": False}})

            is_hidden = bool(p.get("is_hidden", False))
            actual_num = p.get("number_raw") or "N/A"
            buyer_num_text = "Number Hidden" if is_hidden else f"`{actual_num}`"

            order_ins = orders_col.insert_one({
                "user_id": uid,
                "username": call.from_user.username,
                "product_id": pid,
                "service": p["service"],
                "product_type": p["product_type"],
                "country_label": p["country_label"],
                "is_hidden": is_hidden,
                "number_display": "Number Hidden" if is_hidden else actual_num,
                "price": price,
            })

            log_transaction(
                user_id=uid,
                tx_type="purchase",
                amount=-price,
                details=f"Order {order_ins.inserted_id} | {pid} | {p['country_label']}",
                actor_id=uid,
            )

            bot.answer_callback_query(call.id, "Order confirmed!")
            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text=(
                    f"✅ *Order Confirmed*\n\n"
                    f"🆔 Product: `{pid}`\n"
                    f"📦 Type: *{p['service']} {p['product_type']}*\n"
                    f"🌍 Country: *{p['country_label']}*\n"
                    f"📞 Number: {buyer_num_text}\n"
                    f"💰 Paid: *₹{price}*\n"
                    f"💵 Remaining Balance: *₹{deducted_user['balance']}*"
                ),
                parse_mode="Markdown",
            )

            uname = f"@{call.from_user.username}" if call.from_user.username else "No Username"
            admin_alert = bot.send_message(
                ADMIN_ID,
                (
                    f"📩 *New Purchase Alert*\n\n"
                    f"👤 Buyer ID: `{uid}` ({uname})\n"
                    f"🆔 Product ID: `{pid}`\n"
                    f"📦 Service/Type: *{p['service']} — {p['product_type']}*\n"
                    f"🌍 Country: *{p['country_label']}*\n"
                    f"📞 Actual Number: `{actual_num}` (Hidden: `{is_hidden}`)\n"
                    f"💰 Paid Amount: *₹{price}*\n\n"
                    f"💡 Is message ko **Reply** karke buyer ko update bhejein."
                ),
                parse_mode="Markdown",
            )
            admin_order_replies[admin_alert.message_id] = uid
