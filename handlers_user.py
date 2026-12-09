import math
from telebot import types
from config import ADMIN_ID, LOG_GROUP_ID, SUPPORT_USERNAME, UPDATES_URL, USD_RATE
from db import (
    users_col,
    categories_col,
    products_col,
    orders_col,
    ensure_user,
    total_balance,
    log_transaction,
)
from handlers_deposit import user_deposit_states
from handlers_admin import admin_order_replies
from mask import format_display_number

PAGE_SIZE = 16
user_search_states: dict[int, dict] = {}

START_WELCOME_TEXT = (
    "🛒 𝗦𝗲𝗹𝗲𝗰𝘁 𝗬𝗼𝘂𝗿 𝗜𝘁𝗲𝗺𝘀\n"
    "━━━━━━━━━━━━━━━━━━━━\n\n"
    "📦 Choose the items you want to purchase.\n\n"
    "⚠️ New Customer Notice:\n"
    "If you're using our products for the first time, we recommend starting with a small test purchase to ensure everything meets your expectations.\n\n"
    "🤝 Thank you for your cooperation and trust!"
)


def main_menu_keyboard(uid: int):
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    kb.row(
        types.KeyboardButton("🛒 Products"),
        types.KeyboardButton("🏪 Sell Accounts"),
    )
    kb.row(
        types.KeyboardButton("👤 Profile"),
        types.KeyboardButton("💰 Deposit"),
    )
    kb.row(types.KeyboardButton("📞 Support"))
    if uid == ADMIN_ID:
        kb.row(types.KeyboardButton("admin cmd"))
    return kb


def _products_category_inline_kb():
    cats = [c["name"] for c in categories_col.find({"name": {"$ne": "Other"}}).sort("name", 1)]
    kb = types.InlineKeyboardMarkup(row_width=1)
    for c in cats:
        stock_count = products_col.count_documents({
            "service": c,
            "active": True,
            "quantity": {"$gt": 0},
        })
        kb.add(types.InlineKeyboardButton(f"{c} ({stock_count})", callback_data=f"srvmenu_{c}"))
    kb.add(types.InlineKeyboardButton("🔍 Search All Servers", callback_data="search_all_start"))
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


def _send_country_grid(
    bot,
    chat_id,
    message_id,
    service: str,
    ptype: str,
    page: int,
    query: str | None = None,
):
    flt = {
        "product_type": ptype,
        "active": True,
        "quantity": {"$gt": 0},
    }
    if service != "ALL":
        flt["service"] = service
    if query:
        flt["country_label"] = {"$regex": query, "$options": "i"}

    items = list(products_col.find(flt).sort("country_label", 1))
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
        price_val = float(it["price"])
        label = f"{it['country_label']} · ₹{price_val:g}"
        row_btns.append(types.InlineKeyboardButton(label, callback_data=f"prod_{it['product_id']}"))
        if len(row_btns) == 2:
            kb.row(*row_btns)
            row_btns = []
    if row_btns:
        kb.row(*row_btns)

    q_tag = query or "NONE"
    nav_btns = []
    if page > 1:
        nav_btns.append(
            types.InlineKeyboardButton("⬅️ Prev", callback_data=f"grid_{service}_{ptype}_{page - 1}_{q_tag}")
        )
    if page < total_pages:
        nav_btns.append(
            types.InlineKeyboardButton("Next ➡️", callback_data=f"grid_{service}_{ptype}_{page + 1}_{q_tag}")
        )
    if nav_btns:
        kb.row(*nav_btns)

    kb.row(types.InlineKeyboardButton("🔍 Search Country", callback_data=f"srch_{service}_{ptype}"))
    if service != "ALL":
        kb.row(types.InlineKeyboardButton("« Back", callback_data=f"srvmenu_{service}"))
    else:
        kb.row(types.InlineKeyboardButton("« Back to Categories", callback_data="back_to_cats"))

    title_svc = "All Servers" if service == "ALL" else service
    search_line = f"\n🔎 Filter: *{query}*" if query else ""
    text = (
        f"🌐 *{title_svc} — {ptype}*\n\n"
        f"Choose a country. The ₹ on a button is the price:{search_line}\n"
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
        ensure_user(
            uid,
            username=message.from_user.username,
            full_name=message.from_user.full_name,
            ref_by=ref_by,
        )
        user_deposit_states.pop(uid, None)
        user_search_states.pop(uid, None)
        bot.send_message(
            message.chat.id,
            START_WELCOME_TEXT,
            reply_markup=main_menu_keyboard(uid),
        )

    @bot.message_handler(commands=["products"])
    @bot.message_handler(func=lambda m: m.text == "🛒 Products")
    def products_cmd(message):
        uid = message.from_user.id
        ensure_user(uid, username=message.from_user.username, full_name=message.from_user.full_name)
        bot.send_message(
            message.chat.id,
            "🛒 *Products*\n\nChoose what you want to buy:",
            parse_mode="Markdown",
            reply_markup=_products_category_inline_kb(),
        )

    @bot.message_handler(func=lambda m: m.text == "🏪 Sell Accounts")
    def sell_accounts_cmd(message):
        uid = message.from_user.id
        ensure_user(uid, username=message.from_user.username, full_name=message.from_user.full_name)
        text = (
            "🏪 𝗦𝗲𝗹𝗹 𝗬𝗼𝘂𝗿 𝗧𝗲𝗹𝗲𝗴𝗿𝗮𝗺 𝗔𝗰𝗰𝗼𝘂𝗻𝘁𝘀\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "💰 Want to sell your Telegram accounts?\n\n"
            "👇 Tap the button below to open our account-buying  and get started.\n\n"
            f"👤 Contact: @{SUPPORT_USERNAME}\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "🤝 Thank you for choosing our service!"
        )
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton(f"@{SUPPORT_USERNAME}", url=f"https://t.me/{SUPPORT_USERNAME}"))
        bot.send_message(message.chat.id, text, reply_markup=kb)

    @bot.message_handler(commands=["balance"])
    @bot.message_handler(func=lambda m: m.text == "👤 Profile")
    def profile_cmd(message):
        uid = message.from_user.id
        ensure_user(uid, username=message.from_user.username, full_name=message.from_user.full_name)
        doc = users_col.find_one({"_id": uid}) or {}

        upi_bal = round(float(doc.get("upi_balance", 0.0)), 2)
        ref_bal = round(float(doc.get("ref_balance", 0.0)), 2)
        tot_bal = round(upi_bal + ref_bal, 2)
        deposited = round(float(doc.get("deposited_total", 0.0)), 2)
        spent = round(float(doc.get("spent_total", 0.0)), 2)
        purchases_cnt = orders_col.count_documents({"user_id": uid})

        refs_cnt = int(doc.get("referrals_count", 0))
        earned_inr = round(float(doc.get("ref_earned_total", refs_cnt * 0.50)), 2)
        earned_usd = round(earned_inr / USD_RATE, 2) if USD_RATE > 0 else 0.0

        created_at = doc.get("created_at")
        joined_str = created_at.strftime("%Y-%m-%d") if created_at else "N/A"
        uname_display = f"@{doc['username']}" if doc.get("username") else (doc.get("full_name") or "User")

        bot_user = bot.get_me().username
        ref_link = f"https://t.me/{bot_user}?start={uid}"

        text = (
            "━━━━━━━━━━━━━━━━━━━━\n"
            "👤 YOUR PROFILE\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "Account Information\n"
            f"👤 {uname_display}\n"
            f"🆔 {uid}\n"
            f"📅 {joined_str}\n\n"
            "Wallet\n"
            f"💰 Balance: ₹{tot_bal:g} (UPI: ₹{upi_bal:g} | Ref: ₹{ref_bal:g})\n"
            f"📥 Deposited: ₹{deposited:g}\n"
            f"💸 Spent: ₹{spent:g}\n"
            f"🛒 Purchases: {purchases_cnt}\n\n"
            "Referral Program\n"
            f"👥 Referrals: {refs_cnt}\n"
            f"💰 Earned: ${earned_usd:.2f} • ₹{earned_inr:g}\n\n"
            "Your Referral Link:\n"
            f"{ref_link}\n\n"
            "Share your link and earn per valid referral!"
        )
        bot.send_message(message.chat.id, text)

    @bot.message_handler(commands=["myorders"])
    def my_orders_cmd(message):
        uid = message.from_user.id
        ensure_user(uid, username=message.from_user.username, full_name=message.from_user.full_name)
        orders = list(orders_col.find({"user_id": uid}).sort("_id", -1).limit(10))
        if not orders:
            bot.send_message(message.chat.id, "📦 Aapke abhi tak koi orders nahi hain.")
            return
        lines = []
        for o in orders:
            num_txt = "Number Hidden" if o.get("is_hidden") else f"`{o.get('number_display', '')}`"
            lines.append(
                f"• `{o['product_id']}` | *{o['service']} {o['product_type']}* | "
                f"{o['country_label']} | {num_txt} | *₹{float(o['price']):g}*"
            )
        bot.send_message(
            message.chat.id,
            "📦 *My Orders (Last 10)*\n\n" + "\n".join(lines),
            parse_mode="Markdown",
        )

    @bot.message_handler(commands=["support"])
    @bot.message_handler(func=lambda m: m.text == "📞 Support")
    def support_cmd(message):
        uid = message.from_user.id
        ensure_user(uid, username=message.from_user.username, full_name=message.from_user.full_name)
        text = (
            "🏆\n\n"
            "🟢 @NumDropRObot Support & Relevant Information\n\n\n\n"
            "⚠️ All purchases made via @NumDropRObot are final — no refunds or replacements "
            "will be provided under any circumstances, and all products are bought entirely at "
            "the buyer's own risk.\n\n"
            f"Username  @{SUPPORT_USERNAME}\n\n\n"
            f"Update {UPDATES_URL}"
        )
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton(f"@{SUPPORT_USERNAME}", url=f"https://t.me/{SUPPORT_USERNAME}"))
        kb.add(types.InlineKeyboardButton("📢 Updates", url=UPDATES_URL))
        bot.send_message(message.chat.id, text, reply_markup=kb)

    @bot.message_handler(
        content_types=["text"],
        func=lambda m: m.from_user.id in user_search_states,
    )
    def handle_country_search_input(message):
        uid = message.from_user.id
        st = user_search_states.pop(uid, None)
        query = message.text.strip()
        service = st["service"]
        ptype = st["ptype"]
        sent = bot.send_message(message.chat.id, f"🔎 Searching *{query}*...", parse_mode="Markdown")
        _send_country_grid(bot, sent.chat.id, sent.message_id, service, ptype, 1, query=query)

    @bot.callback_query_handler(
        func=lambda call: call.data.startswith(("srvmenu_", "grid_", "prod_", "payopt_", "srch_", "cancel_buy"))
        or call.data in ["back_to_cats", "search_all_start"]
    )
    def product_flow_callbacks(call):
        data = call.data
        uid = call.from_user.id
        ensure_user(uid, username=call.from_user.username, full_name=call.from_user.full_name)

        if data == "back_to_cats":
            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text="🛒 *Products*\n\nChoose what you want to buy:",
                parse_mode="Markdown",
                reply_markup=_products_category_inline_kb(),
            )

        elif data == "search_all_start":
            kb = types.InlineKeyboardMarkup(row_width=2)
            kb.add(
                types.InlineKeyboardButton("VIP", callback_data="grid_ALL_VIP_1_NONE"),
                types.InlineKeyboardButton("Normal", callback_data="grid_ALL_Normal_1_NONE"),
            )
            kb.add(types.InlineKeyboardButton("« Back", callback_data="back_to_cats"))
            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text="🔍 *Search All Servers* — Select Type:",
                parse_mode="Markdown",
                reply_markup=kb,
            )

        elif data.startswith("srvmenu_"):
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
                        f"{service} {ptype}", callback_data=f"grid_{service}_{ptype}_1_NONE"
                    )
                )
            kb.add(types.InlineKeyboardButton("« Back", callback_data="back_to_cats"))
            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text=f"🛒 *{service}* — Select Type:",
                parse_mode="Markdown",
                reply_markup=kb,
            )

        elif data.startswith("grid_"):
            _, service, ptype, page_s, q_tag = data.split("_", 4)
            query = None if q_tag == "NONE" else q_tag
            _send_country_grid(
                bot, call.message.chat.id, call.message.message_id, service, ptype, int(page_s), query=query
            )

        elif data.startswith("srch_"):
            _, service, ptype = data.split("_", 2)
            user_search_states[uid] = {"service": service, "ptype": ptype}
            bot.answer_callback_query(call.id)
            bot.send_message(
                call.message.chat.id,
                "🔍 Country ka naam ya code likhein (e.g., `India` ya `+91`):",
                parse_mode="Markdown",
            )

        elif data.startswith("prod_"):
            pid = data.split("_", 1)[1]
            p = products_col.find_one({"product_id": pid, "active": True, "quantity": {"$gt": 0}})
            if not p:
                bot.answer_callback_query(call.id, "Currently No Numbers Available.", show_alert=True)
                return

            user_doc = users_col.find_one({"_id": uid}) or {}
            upi_bal = round(float(user_doc.get("upi_balance", 0.0)), 2)
            ref_bal = round(float(user_doc.get("ref_balance", 0.0)), 2)
            price = round(float(p["price"]), 2)

            is_hidden = bool(p.get("is_hidden", False))
            disp_num = format_display_number(p.get("number_raw"), is_hidden=is_hidden)

            kb = types.InlineKeyboardMarkup(row_width=1)
            if upi_bal >= price:
                kb.add(types.InlineKeyboardButton(f"💳 Pay via UPI Balance (₹{upi_bal:g})", callback_data=f"payopt_upi_{pid}"))
            if ref_bal >= price:
                kb.add(types.InlineKeyboardButton(f"👥 Pay via Referral Balance (₹{ref_bal:g})", callback_data=f"payopt_ref_{pid}"))
            if (upi_bal + ref_bal) >= price and upi_bal < price and ref_bal < price:
                kb.add(types.InlineKeyboardButton("🔀 Pay Mixed (Referral + UPI)", callback_data=f"payopt_mix_{pid}"))
            if (upi_bal + ref_bal) < price:
                kb.add(types.InlineKeyboardButton(f"⚠️ Insufficient Balance (Need ₹{price:g})", callback_data="payopt_low"))

            if is_hidden:
                kb.add(types.InlineKeyboardButton("💬 Contact Admin", url=f"https://t.me/{SUPPORT_USERNAME}"))
            kb.add(types.InlineKeyboardButton("Cancel", callback_data="cancel_buy"))

            text = (
                "📱 *Product Details*\n\n"
                f"🆔 ID: `{p['product_id']}`\n"
                f"📦 Service: *{p['service']} ({p['product_type']})*\n"
                f"🌍 Country: *{p['country_label']}*\n"
                f"📞 Number: `{disp_num}`\n"
                "📊 Status: *Stock Available*\n"
                f"💰 Price: *₹{price:g}*\n\n"
                f"💳 UPI Balance: *₹{upi_bal:g}*\n"
                f"👥 Referral Balance: *₹{ref_bal:g}*"
            )
            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text=text,
                parse_mode="Markdown",
                reply_markup=kb,
            )

        elif data == "payopt_low":
            bot.answer_callback_query(call.id, "Balance kam hai. Pehle Deposit karein.", show_alert=True)

        elif data == "cancel_buy":
            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text="❌ Purchase cancelled.",
            )

        elif data.startswith("payopt_"):
            _, mode, pid = data.split("_", 2)
            p = products_col.find_one({"product_id": pid, "active": True, "quantity": {"$gt": 0}})
            if not p:
                bot.answer_callback_query(call.id, "Product unavailable.", show_alert=True)
                return

            price = round(float(p["price"]), 2)
            user_doc = users_col.find_one({"_id": uid}) or {}
            upi_bal = round(float(user_doc.get("upi_balance", 0.0)), 2)
            ref_bal = round(float(user_doc.get("ref_balance", 0.0)), 2)

            if mode == "upi":
                if upi_bal < price:
                    bot.answer_callback_query(call.id, "UPI balance kam hai.", show_alert=True)
                    return
                upi_used, ref_used = price, 0.0
            elif mode == "ref":
                if ref_bal < price:
                    bot.answer_callback_query(call.id, "Referral balance kam hai.", show_alert=True)
                    return
                upi_used, ref_used = 0.0, price
            else:
                if (upi_bal + ref_bal) < price:
                    bot.answer_callback_query(call.id, "Combined balance kam hai.", show_alert=True)
                    return
                ref_used = round(min(ref_bal, price), 2)
                upi_used = round(price - ref_used, 2)

            deducted = users_col.find_one_and_update(
                {
                    "_id": uid,
                    "upi_balance": {"$gte": upi_used},
                    "ref_balance": {"$gte": ref_used},
                },
                {
                    "$inc": {
                        "upi_balance": -upi_used,
                        "ref_balance": -ref_used,
                        "spent_total": price,
                    }
                },
                return_document=True,
            )
            if not deducted:
                bot.answer_callback_query(call.id, "Balance check failed. Try again.", show_alert=True)
                return

            updated_prod = products_col.find_one_and_update(
                {"product_id": pid, "active": True, "quantity": {"$gt": 0}},
                {"$inc": {"quantity": -1}},
                return_document=True,
            )
            if not updated_prod:
                users_col.update_one(
                    {"_id": uid},
                    {
                        "$inc": {
                            "upi_balance": upi_used,
                            "ref_balance": ref_used,
                            "spent_total": -price,
                        }
                    },
                )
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
                "upi_used": upi_used,
                "ref_used": ref_used,
            })
            order_id_str = str(order_ins.inserted_id)

            log_transaction(
                user_id=uid,
                tx_type="purchase",
                amount=-price,
                details=f"Order {order_id_str} | {pid} | UPI:{upi_used:g} Ref:{ref_used:g}",
                actor_id=uid,
            )

            rem_total = total_balance(deducted)
            bot.answer_callback_query(call.id, "Order confirmed!")
            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text=(
                    "✅ *Order Confirmed*\n\n"
                    f"🆔 Order ID: `{order_id_str}`\n"
                    f"📦 Product: *{p['service']} {p['product_type']}* (`{pid}`)\n"
                    f"🌍 Country: *{p['country_label']}*\n"
                    f"📞 Number: {buyer_num_text}\n"
                    f"💰 Paid: *₹{price:g}* (UPI: ₹{upi_used:g} | Ref: ₹{ref_used:g})\n"
                    f"💵 Remaining Total Balance: *₹{rem_total:g}*"
                ),
                parse_mode="Markdown",
            )

            uname = f"@{call.from_user.username}" if call.from_user.username else (call.from_user.full_name or "User")
            log_msg = (
                "🛒 *New Order Confirmed*\n\n"
                f"👤 Buyer: {uname} (`{uid}`)\n"
                f"🆔 Order / Product ID: `{order_id_str}` / `{pid}`\n"
                f"📦 Service & Type: *{p['service']} — {p['product_type']}*\n"
                f"🌍 Country: *{p['country_label']}*\n"
                f"📞 Number: `{actual_num if not is_hidden else 'Number Hidden'}`\n"
                f"💰 Paid: *₹{price:g}*\n"
                f"   ├ 💳 UPI Balance Used: *₹{upi_used:g}*\n"
                f"   └ 👥 Referral Balance Used: *₹{ref_used:g}*"
            )
            if LOG_GROUP_ID:
                bot.send_message(LOG_GROUP_ID, log_msg, parse_mode="Markdown")

            if ADMIN_ID:
                admin_alert = bot.send_message(
                    ADMIN_ID,
                    f"{log_msg}\n\n💡 Is message ko **Reply** karke buyer ko update bhejein.",
                    parse_mode="Markdown",
                )
                admin_order_replies[admin_alert.message_id] = uid
