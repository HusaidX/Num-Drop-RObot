import time
from bson import ObjectId
from pymongo.errors import DuplicateKeyError
from telebot import types
from config import ADMIN_ID, SUPPORT_USERNAME, UPDATES_CHANNEL_ID, UPDATES_URL
from db import (
    users_col,
    categories_col,
    products_col,
    deposits_col,
    transactions_col,
    ensure_user,
    log_transaction,
)
from mask import format_display_number

admin_order_replies: dict[int, int] = {}
admin_wizard_states: dict[int, dict] = {}
pending_cat_delete: dict[int, str] = {}


def _generate_unique_pid() -> str:
    base = int(time.time()) % 10000
    pid = f"PR{base:04d}"
    while products_col.find_one({"product_id": pid}):
        base = (base + 1) % 10000
        pid = f"PR{base:04d}"
    return pid


def _post_new_stock_to_updates(bot, doc: dict):
    disp_num = format_display_number(doc.get("number_raw"), is_hidden=bool(doc.get("is_hidden")))
    msg = (
        "🆕 *New Stock Added!*\n\n"
        f"📦 Service & Type: *{doc['service']} — {doc['product_type']}*\n"
        f"🌍 Country: *{doc['country_label']}*\n"
        f"📞 Number: `{disp_num}`\n"
        f"💰 Price: *₹{float(doc['price']):g}*\n"
        f"📊 Available Qty: *{doc['quantity']}*\n\n"
        "🛒 Buy now via @NumDropRObot\n"
        f"📢 Updates: {UPDATES_URL}"
    )
    try:
        bot.send_message(UPDATES_CHANNEL_ID, msg, parse_mode="Markdown")
    except Exception:
        pass


def admin_panel_keyboard():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    buttons = [
        "Create Product",
        "Remove Product",
        "Category Add",
        "Category Remove",
        "Category List",
        "Add Number",
        "Hidden Number Add",
        "Add Stock",
        "Remove Stock",
        "Stock Details",
        "Product List",
        "Add Balance",
        "Remove Balance",
        "Users List",
        "User Info",
        "Transaction History",
        "⬅️ Back to Menu",
    ]
    for i in range(0, len(buttons), 2):
        kb.row(*[types.KeyboardButton(x) for x in buttons[i : i + 2]])
    return kb


def _save_product(
    bot,
    service: str,
    product_type: str,
    country_label: str,
    price: float,
    quantity: int,
    number_raw: str | None,
    is_hidden: bool,
) -> tuple[bool, str]:
    if not is_hidden and number_raw:
        dup = products_col.find_one({"number_raw": number_raw.strip(), "active": True})
        if dup:
            return False, f"Duplicate active number `{number_raw}` already exists under `{dup['product_id']}`."

    pid = _generate_unique_pid()
    doc = {
        "product_id": pid,
        "service": service,
        "product_type": product_type,
        "country_label": country_label,
        "price": round(float(price), 2),
        "quantity": int(quantity),
        "number_raw": number_raw.strip() if number_raw else None,
        "is_hidden": bool(is_hidden),
        "active": int(quantity) > 0,
    }
    products_col.insert_one(doc)
    _post_new_stock_to_updates(bot, doc)
    return True, pid


def register_admin_handlers(bot):
    def is_admin(uid: int) -> bool:
        return uid == ADMIN_ID

    @bot.message_handler(func=lambda m: is_admin(m.from_user.id) and m.text == "🛠 Admin Panel")
    def admin_panel_btn(message):
        admin_wizard_states.pop(message.from_user.id, None)
        bot.send_message(
            message.chat.id,
            "🛠 *Admin Control Panel*",
            parse_mode="Markdown",
            reply_markup=admin_panel_keyboard(),
        )

    @bot.message_handler(func=lambda m: is_admin(m.from_user.id) and m.text == "⬅️ Back to Menu")
    def back_from_admin(message):
        from handlers_user import main_menu_keyboard
        admin_wizard_states.pop(message.from_user.id, None)
        bot.send_message(
            message.chat.id,
            "Main Menu:",
            reply_markup=main_menu_keyboard(message.from_user.id),
        )

    @bot.message_handler(
        func=lambda m: is_admin(m.from_user.id)
        and m.text
        in [
            "Create Product",
            "Remove Product",
            "Category Add",
            "Category Remove",
            "Category List",
            "Add Number",
            "Hidden Number Add",
            "Add Stock",
            "Remove Stock",
            "Stock Details",
            "Product List",
            "Add Balance",
            "Remove Balance",
            "Users List",
            "User Info",
            "Transaction History",
        ]
    )
    def admin_panel_buttons(message):
        t = message.text
        if t == "Create Product":
            create_product_cmd(message)
        elif t == "Category List":
            category_list_cmd(message)
        elif t in ["Product List", "Stock Details"]:
            products_admin_cmd(message)
        elif t == "Users List":
            users_admin_cmd(message)
        elif t == "Transaction History":
            transactions_admin_cmd(message)
        elif t == "Remove Product":
            bot.reply_to(message, "Use: `/Removenum | PRODUCT_ID`", parse_mode="Markdown")
        elif t == "Category Add":
            bot.reply_to(message, "Use: `/CategoryAdd | Telegram`", parse_mode="Markdown")
        elif t == "Category Remove":
            bot.reply_to(message, "Use: `/CategoryRemove | Telegram`", parse_mode="Markdown")
        elif t == "Add Number":
            bot.reply_to(message, "Use:\n`/Addnum | Telegram VIP | 🇮🇳 India +91 | 98765***** | 100`", parse_mode="Markdown")
        elif t == "Hidden Number Add":
            bot.reply_to(message, "Use:\n`/HideAdd | VIP | 🇮🇳 India +91***** ***** | 100 | 10`", parse_mode="Markdown")
        elif t == "Add Stock":
            bot.reply_to(message, "Use:\n`/Addstock | Telegram VIP | 🇮🇳 India +91 | 100 | 10`", parse_mode="Markdown")
        elif t == "Remove Stock":
            bot.reply_to(message, "Use:\n`/Removestock | PR001 | 5`", parse_mode="Markdown")
        elif t == "Add Balance":
            bot.reply_to(message, "Use:\n`/Addbalance | USER_CHAT_ID | 500`", parse_mode="Markdown")
        elif t == "Remove Balance":
            bot.reply_to(message, "Use:\n`/Removebalance | USER_CHAT_ID | 200`", parse_mode="Markdown")
        elif t == "User Info":
            bot.reply_to(message, "Use:\n`/Userinfo | USER_CHAT_ID`", parse_mode="Markdown")

    @bot.message_handler(commands=["CreateProduct"])
    def create_product_cmd(message):
        if not is_admin(message.from_user.id):
            return
        cats = [c["name"] for c in categories_col.find({}).sort("name", 1)] or ["Telegram", "Instagram", "Whatsapp"]
        admin_wizard_states[message.from_user.id] = {"step": "service", "data": {}}
        kb = types.InlineKeyboardMarkup(row_width=2)
        for c in cats:
            kb.add(types.InlineKeyboardButton(c, callback_data=f"wiz_srv_{c}"))
        bot.send_message(message.chat.id, "1️⃣ *Select Service:*", parse_mode="Markdown", reply_markup=kb)

    @bot.callback_query_handler(func=lambda call: call.data.startswith("wiz_"))
    def wizard_callbacks(call):
        if not is_admin(call.from_user.id):
            return
        uid = call.from_user.id
        st = admin_wizard_states.get(uid)
        if not st:
            bot.answer_callback_query(call.id, "Session expired.")
            return

        data = call.data
        bot.answer_callback_query(call.id)

        if data.startswith("wiz_srv_"):
            st["data"]["service"] = data.split("_", 2)[2]
            st["step"] = "ptype"
            kb = types.InlineKeyboardMarkup(row_width=2)
            kb.add(
                types.InlineKeyboardButton("VIP", callback_data="wiz_type_VIP"),
                types.InlineKeyboardButton("Normal", callback_data="wiz_type_Normal"),
            )
            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text="2️⃣ *Select Product Type:*",
                parse_mode="Markdown",
                reply_markup=kb,
            )

        elif data.startswith("wiz_type_"):
            st["data"]["product_type"] = data.split("_", 2)[2]
            st["step"] = "country"
            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text="3️⃣ *Enter Country* (e.g., `🇮🇳 India`):",
                parse_mode="Markdown",
            )

        elif data.startswith("wiz_numtype_"):
            ntype = data.split("_", 2)[2]
            st["data"]["is_hidden"] = (ntype == "hidden")
            if ntype == "hidden":
                st["step"] = "price"
                bot.edit_message_text(
                    chat_id=call.message.chat.id,
                    message_id=call.message.message_id,
                    text="6️⃣ Hidden number selected. *Enter Price* (₹):",
                    parse_mode="Markdown",
                )
            else:
                st["step"] = "number"
                bot.edit_message_text(
                    chat_id=call.message.chat.id,
                    message_id=call.message.message_id,
                    text="6️⃣ *Enter Number* (e.g., `98765*****` or `+919876543210`):",
                    parse_mode="Markdown",
                )

        elif data == "wiz_skip_qty":
            st["data"]["quantity"] = 1
            st["step"] = "confirm"
            d = st["data"]
            kb = types.InlineKeyboardMarkup(row_width=2)
            kb.add(
                types.InlineKeyboardButton("✅ Confirm Product", callback_data="wiz_confirm_yes"),
                types.InlineKeyboardButton("❌ Cancel", callback_data="wiz_confirm_no"),
            )
            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text=(
                    f"9️⃣ *Confirm Product*\n\n"
                    f"Service: *{d['service']}*\n"
                    f"Type: *{d['product_type']}*\n"
                    f"Country: *{d['country_label']}*\n"
                    f"Hidden: *{d['is_hidden']}*\n"
                    f"Number: `{d.get('number_raw') or 'Number Hidden'}`\n"
                    f"Price: *₹{d['price']:g}*\n"
                    f"Quantity: *1*"
                ),
                parse_mode="Markdown",
                reply_markup=kb,
            )

        elif data == "wiz_confirm_yes":
            d = st["data"]
            ok, res = _save_product(
                bot=bot,
                service=d["service"],
                product_type=d["product_type"],
                country_label=d["country_label"],
                price=d["price"],
                quantity=d["quantity"],
                number_raw=d.get("number_raw"),
                is_hidden=d["is_hidden"],
            )
            admin_wizard_states.pop(uid, None)
            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text=f"✅ Product created with ID: `{res}`" if ok else f"⚠️ {res}",
                parse_mode="Markdown",
            )

        elif data == "wiz_confirm_no":
            admin_wizard_states.pop(uid, None)
            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text="❌ Product creation cancelled.",
            )

    @bot.message_handler(
        content_types=["text"],
        func=lambda m: is_admin(m.from_user.id) and m.from_user.id in admin_wizard_states,
    )
    def wizard_text_steps(message):
        uid = message.from_user.id
        st = admin_wizard_states[uid]
        step = st["step"]
        txt = message.text.strip()

        if step == "country":
            st["data"]["country_name"] = txt
            st["step"] = "ccode"
            bot.reply_to(message, "4️⃣ *Enter Country Code* (e.g., `+91`):", parse_mode="Markdown")
        elif step == "ccode":
            cc = txt if txt.startswith("+") else f"+{txt}"
            st["data"]["country_label"] = f"{st['data']['country_name']} {cc}"
            st["step"] = "numtype"
            kb = types.InlineKeyboardMarkup(row_width=2)
            kb.add(
                types.InlineKeyboardButton("Actual Number", callback_data="wiz_numtype_actual"),
                types.InlineKeyboardButton("Hidden Number", callback_data="wiz_numtype_hidden"),
            )
            bot.reply_to(message, "5️⃣ *Select Number Type:*", parse_mode="Markdown", reply_markup=kb)
        elif step == "number":
            st["data"]["number_raw"] = txt
            st["step"] = "price"
            bot.reply_to(message, "7️⃣ *Enter Price* (₹):", parse_mode="Markdown")
        elif step == "price":
            try:
                st["data"]["price"] = float(txt)
            except ValueError:
                bot.reply_to(message, "⚠️ Price number mein likhein.")
                return
            st["step"] = "quantity"
            kb = types.InlineKeyboardMarkup()
            kb.add(types.InlineKeyboardButton("⏭ Skip (Default 1)", callback_data="wiz_skip_qty"))
            bot.reply_to(message, "8️⃣ *Enter Quantity* (or Skip for 1):", parse_mode="Markdown", reply_markup=kb)
        elif step == "quantity":
            if not txt.isdigit() or int(txt) < 1:
                bot.reply_to(message, "⚠️ Quantity 1 ya usse zyada likhein.")
                return
            st["data"]["quantity"] = int(txt)
            st["step"] = "confirm"
            d = st["data"]
            kb = types.InlineKeyboardMarkup(row_width=2)
            kb.add(
                types.InlineKeyboardButton("✅ Confirm Product", callback_data="wiz_confirm_yes"),
                types.InlineKeyboardButton("❌ Cancel", callback_data="wiz_confirm_no"),
            )
            bot.reply_to(
                message,
                (
                    f"9️⃣ *Confirm Product*\n\n"
                    f"Service: *{d['service']}*\n"
                    f"Type: *{d['product_type']}*\n"
                    f"Country: *{d['country_label']}*\n"
                    f"Hidden: *{d['is_hidden']}*\n"
                    f"Number: `{d.get('number_raw') or 'Number Hidden'}`\n"
                    f"Price: *₹{d['price']:g}*\n"
                    f"Quantity: *{d['quantity']}*"
                ),
                parse_mode="Markdown",
                reply_markup=kb,
            )

    @bot.message_handler(commands=["Addnum"])
    def add_num_cmd(message):
        if not is_admin(message.from_user.id):
            return
        try:
            parts = [x.strip() for x in message.text.split("|")]
            if len(parts) < 4:
                raise ValueError("Missing fields")
            svc_tokens = parts[0].split()
            service = svc_tokens[1] if len(svc_tokens) > 1 else "Telegram"
            ptype = svc_tokens[2].upper() if len(svc_tokens) > 2 and svc_tokens[2].upper() == "VIP" else "Normal"
            country_label = parts[1]
            num_str = parts[2]
            price = float(parts[3])
            qty = int(parts[4]) if len(parts) > 4 and parts[4] else 1

            if not country_label or not num_str or price < 0 or qty < 1:
                raise ValueError("Invalid values")

            ok, res = _save_product(
                bot=bot,
                service=service,
                product_type=ptype,
                country_label=country_label,
                price=price,
                quantity=qty,
                number_raw=num_str,
                is_hidden=False,
            )
            bot.reply_to(
                message,
                f"✅ Added `{res}` ({format_display_number(num_str, False)})" if ok else f"⚠️ {res}",
                parse_mode="Markdown",
            )
        except Exception as e:
            bot.reply_to(
                message,
                f"⚠️ Error: `{e}`\nFormat:\n`/Addnum | Telegram VIP | 🇮🇳 India +91 | 98765***** | 100 | 10`",
                parse_mode="Markdown",
            )

    @bot.message_handler(commands=["HideAdd"])
    def hide_add_cmd(message):
        if not is_admin(message.from_user.id):
            return
        try:
            parts = [x.strip() for x in message.text.split("|")]
            if len(parts) < 4:
                raise ValueError("Missing fields")
            first_tokens = parts[0].split(None, 1)
            ptype_raw = first_tokens[1].strip().upper() if len(first_tokens) > 1 else "VIP"
            ptype = "VIP" if ptype_raw == "VIP" else "Normal"
            country_label = parts[1]
            price = float(parts[2])
            qty = int(parts[3]) if len(parts) > 3 and parts[3] else 1

            ok, res = _save_product(
                bot=bot,
                service="Telegram",
                product_type=ptype,
                country_label=country_label,
                price=price,
                quantity=max(1, qty),
                number_raw=None,
                is_hidden=True,
            )
            bot.reply_to(
                message,
                f"✅ Hidden stock added with ID `{res}` (Qty: {max(1, qty)})" if ok else f"⚠️ {res}",
                parse_mode="Markdown",
            )
        except Exception as e:
            bot.reply_to(
                message,
                f"⚠️ Error: `{e}`\nFormat:\n`/HideAdd | VIP | 🇮🇳 India +91***** ***** | 100 | 10`",
                parse_mode="Markdown",
            )

    @bot.message_handler(commands=["Addstock"])
    def add_stock_cmd(message):
        if not is_admin(message.from_user.id):
            return
        try:
            parts = [x.strip() for x in message.text.split("|")]
            if len(parts) < 4:
                raise ValueError("Missing fields")
            first_tokens = parts[0].split()
            service = first_tokens[1] if len(first_tokens) > 1 else "Telegram"
            ptype = first_tokens[2].upper() if len(first_tokens) > 2 and first_tokens[2].upper() == "VIP" else "Normal"
            country_label = parts[1]
            price = float(parts[2])
            qty = int(parts[3]) if len(parts) > 3 and parts[3] else 1

            upd = products_col.find_one_and_update(
                {"service": service, "product_type": ptype, "country_label": country_label},
                {"$inc": {"quantity": max(1, qty)}, "$set": {"price": price, "active": True}},
                return_document=True,
            )
            if upd:
                _post_new_stock_to_updates(bot, upd)
                bot.reply_to(
                    message,
                    f"✅ Stock updated for `{upd['product_id']}`: New Qty = *{upd['quantity']}*",
                    parse_mode="Markdown",
                )
            else:
                ok, res = _save_product(
                    bot=bot,
                    service=service,
                    product_type=ptype,
                    country_label=country_label,
                    price=price,
                    quantity=max(1, qty),
                    number_raw=None,
                    is_hidden=True,
                )
                bot.reply_to(message, f"✅ Created `{res}` with Qty *{max(1, qty)}*", parse_mode="Markdown")
        except Exception as e:
            bot.reply_to(
                message,
                f"⚠️ Error: `{e}`\nFormat:\n`/Addstock | Telegram VIP | 🇮🇳 India +91 | 100 | 10`",
                parse_mode="Markdown",
            )

    @bot.message_handler(commands=["Removestock"])
    def remove_stock_cmd(message):
        if not is_admin(message.from_user.id):
            return
        try:
            pid, qty_s = [x.strip() for x in message.text.replace("/Removestock", "", 1).split("|", 1)]
            qty = int(qty_s)
            p = products_col.find_one({"product_id": pid})
            if not p:
                bot.reply_to(message, "⚠️ Product not found.")
                return
            new_qty = max(0, int(p["quantity"]) - qty)
            products_col.update_one({"product_id": pid}, {"$set": {"quantity": new_qty, "active": new_qty > 0}})
            bot.reply_to(message, f"✅ `{pid}` remaining quantity: *{new_qty}*", parse_mode="Markdown")
        except Exception:
            bot.reply_to(message, "⚠️ Format:\n`/Removestock | PR001 | 5`", parse_mode="Markdown")

    @bot.message_handler(commands=["Removenum"])
    def remove_num_cmd(message):
        if not is_admin(message.from_user.id):
            return
        try:
            pid = message.text.replace("/Removenum", "", 1).replace("|", "").strip()
            res = products_col.delete_one({"product_id": pid})
            bot.reply_to(message, f"🗑️ `{pid}` deleted." if res.deleted_count else "⚠️ Product not found.", parse_mode="Markdown")
        except Exception:
            bot.reply_to(message, "⚠️ Format:\n`/Removenum | PR001`", parse_mode="Markdown")

    @bot.message_handler(commands=["CategoryAdd"])
    def category_add_cmd(message):
        if not is_admin(message.from_user.id):
            return
        cname = message.text.replace("/CategoryAdd", "", 1).replace("|", "").strip()
        if not cname:
            bot.reply_to(message, "⚠️ Format:\n`/CategoryAdd | Telegram`", parse_mode="Markdown")
            return
        try:
            categories_col.insert_one({"name": cname})
            bot.reply_to(message, f"✅ Category *{cname}* added.", parse_mode="Markdown")
        except DuplicateKeyError:
            bot.reply_to(message, "⚠️ Category already exists.")

    @bot.message_handler(commands=["CategoryRemove"])
    def category_remove_cmd(message):
        if not is_admin(message.from_user.id):
            return
        cname = message.text.replace("/CategoryRemove", "", 1).replace("|", "").strip()
        if not categories_col.find_one({"name": cname}):
            bot.reply_to(message, "⚠️ Category not found.")
            return
        prod_cnt = products_col.count_documents({"service": cname})
        pending_cat_delete[message.from_user.id] = cname
        kb = types.InlineKeyboardMarkup(row_width=2)
        kb.add(
            types.InlineKeyboardButton("✅ Yes, Delete", callback_data="catdel_yes"),
            types.InlineKeyboardButton("❌ Cancel", callback_data="catdel_no"),
        )
        bot.reply_to(
            message,
            f"⚠️ Category *{cname}* has *{prod_cnt}* products. Confirm deletion?",
            parse_mode="Markdown",
            reply_markup=kb,
        )

    @bot.callback_query_handler(func=lambda call: call.data in ["catdel_yes", "catdel_no"])
    def category_remove_confirm(call):
        if not is_admin(call.from_user.id):
            return
        cname = pending_cat_delete.pop(call.from_user.id, None)
        bot.answer_callback_query(call.id)
        if call.data == "catdel_yes" and cname:
            categories_col.delete_one({"name": cname})
            products_col.delete_many({"service": cname})
            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text=f"🗑️ Category *{cname}* and its products removed.",
                parse_mode="Markdown",
            )
        else:
            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text="❌ Category removal cancelled.",
            )

    @bot.message_handler(commands=["CategoryList"])
    def category_list_cmd(message):
        if not is_admin(message.from_user.id):
            return
        cats = [c["name"] for c in categories_col.find({}).sort("name", 1)]
        bot.reply_to(message, "📂 *Categories:*\n" + "\n".join(f"• {c}" for c in cats), parse_mode="Markdown")

    @bot.message_handler(commands=["Addbalance"])
    def add_balance_cmd(message):
        if not is_admin(message.from_user.id):
            return
        try:
            uid_s, amt_s = [x.strip() for x in message.text.replace("/Addbalance", "", 1).split("|", 1)]
            uid = int(uid_s)
            amt = round(float(amt_s), 2)
            ensure_user(uid)
            doc = users_col.find_one_and_update(
                {"_id": uid},
                {"$inc": {"upi_balance": amt, "deposited_total": amt}},
                return_document=True,
            )
            log_transaction(uid, "admin_add", amt, f"UPI balance added by admin {message.from_user.id}", message.from_user.id)
            bot.reply_to(message, f"✅ User `{uid}` UPI balance: *₹{float(doc['upi_balance']):g}*", parse_mode="Markdown")
            bot.send_message(uid, f"💰 Admin ne aapke UPI balance mein *₹{amt:g}* add kiya hai.", parse_mode="Markdown")
        except Exception:
            bot.reply_to(message, "⚠️ Format:\n`/Addbalance | USER_CHAT_ID | 500`", parse_mode="Markdown")

    @bot.message_handler(commands=["Removebalance"])
    def remove_balance_cmd(message):
        if not is_admin(message.from_user.id):
            return
        try:
            uid_s, amt_s = [x.strip() for x in message.text.replace("/Removebalance", "", 1).split("|", 1)]
            uid = int(uid_s)
            amt = round(float(amt_s), 2)
            ensure_user(uid)
            doc = users_col.find_one({"_id": uid}) or {}
            upi_b = float(doc.get("upi_balance", 0.0))
            ref_b = float(doc.get("ref_balance", 0.0))
            rem_to_cut = amt
            cut_ref = min(ref_b, rem_to_cut)
            rem_to_cut -= cut_ref
            cut_upi = min(upi_b, rem_to_cut)

            users_col.update_one(
                {"_id": uid},
                {"$inc": {"ref_balance": -cut_ref, "upi_balance": -cut_upi}},
            )
            log_transaction(uid, "admin_remove", -amt, f"Removed by admin {message.from_user.id}", message.from_user.id)
            bot.reply_to(message, f"✅ User `{uid}` se *₹{amt:g}* balance remove kiya gaya.", parse_mode="Markdown")
        except Exception:
            bot.reply_to(message, "⚠️ Format:\n`/Removebalance | USER_CHAT_ID | 200`", parse_mode="Markdown")

    @bot.message_handler(commands=["Balance"])
    def admin_balance_check_cmd(message):
        if not is_admin(message.from_user.id):
            return
        raw = message.text.replace("/Balance", "", 1).replace("|", "").strip()
        target_id = int(raw) if raw.isdigit() else message.from_user.id
        doc = users_col.find_one({"_id": target_id}) or {}
        bot.reply_to(
            message,
            f"💰 User `{target_id}` — UPI: *₹{float(doc.get('upi_balance', 0)):g}* | Ref: *₹{float(doc.get('ref_balance', 0)):g}*",
            parse_mode="Markdown",
        )

    @bot.message_handler(commands=["Userinfo"])
    def user_info_cmd(message):
        if not is_admin(message.from_user.id):
            return
        try:
            uid = int(message.text.replace("/Userinfo", "", 1).replace("|", "").strip())
            doc = users_col.find_one({"_id": uid})
            if not doc:
                bot.reply_to(message, "⚠️ User not found.")
                return
            bot.reply_to(
                message,
                (
                    f"👤 *User Info*\n\n"
                    f"ID: `{uid}`\n"
                    f"Username: @{doc.get('username') or 'N/A'}\n"
                    f"UPI Balance: *₹{float(doc.get('upi_balance', 0)):g}*\n"
                    f"Referral Balance: *₹{float(doc.get('ref_balance', 0)):g}*\n"
                    f"Referrals: *{int(doc.get('referrals_count', 0))}*"
                ),
                parse_mode="Markdown",
            )
        except Exception:
            bot.reply_to(message, "⚠️ Format:\n`/Userinfo | USER_CHAT_ID`", parse_mode="Markdown")

    @bot.message_handler(commands=["Users"])
    def users_admin_cmd(message):
        if not is_admin(message.from_user.id):
            return
        users = list(users_col.find({}).limit(25))
        lines = [
            f"• `{u['_id']}` — UPI: ₹{float(u.get('upi_balance', 0)):g} | Ref: ₹{float(u.get('ref_balance', 0)):g}"
            for u in users
        ]
        bot.reply_to(message, "👥 *Users*\n\n" + ("\n".join(lines) or "No users"), parse_mode="Markdown")

    @bot.message_handler(commands=["Products", "Stock"])
    def products_admin_cmd(message):
        if not is_admin(message.from_user.id):
            return
        prods = list(products_col.find({}).limit(25))
        lines = [
            f"• `{p['product_id']}` | {p['service']} {p['product_type']} | {p['country_label']} | "
            f"Qty: *{p['quantity']}* | ₹{float(p['price']):g} | Active: `{p['active']}`"
            for p in prods
        ]
        bot.reply_to(message, "📦 *Products / Stock*\n\n" + ("\n".join(lines) or "Empty"), parse_mode="Markdown")

    @bot.message_handler(commands=["History", "Transactions"])
    def transactions_admin_cmd(message):
        if not is_admin(message.from_user.id):
            return
        txs = list(transactions_col.find({}).sort("_id", -1).limit(20))
        lines = [
            f"• `{t['user_id']}` | *{t['type']}* | ₹{float(t['amount']):g} | {t.get('details', '')}"
            for t in txs
        ]
        bot.reply_to(message, "🧾 *Transactions*\n\n" + ("\n".join(lines) or "No transactions"), parse_mode="Markdown")

    @bot.message_handler(commands=["Help"])
    def admin_help_cmd(message):
        if not is_admin(message.from_user.id):
            return
        bot.reply_to(
            message,
            (
                "🛠 *Admin Commands*\n"
                "`/CreateProduct`, `/Addnum`, `/HideAdd`, `/Addstock`, `/Removestock`, `/Removenum`,\n"
                "`/CategoryAdd`, `/CategoryRemove`, `/CategoryList`,\n"
                "`/Addbalance`, `/Removebalance`, `/Balance`, `/Userinfo`, `/Users`,\n"
                "`/Products`, `/Stock`, `/History`, `/Transactions`"
            ),
            parse_mode="Markdown",
        )

    @bot.message_handler(
        func=lambda m: is_admin(m.from_user.id)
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
        bot.reply_to(message, f"✅ Reply sent to `{buyer_id}`.", parse_mode="Markdown")

    @bot.callback_query_handler(func=lambda call: call.data.startswith(("log_app_", "log_rej_")))
    def handle_deposit_review(call):
        if not is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Admin only.", show_alert=True)
            return

        _, action, dep_id_str = call.data.split("_", 2)
        dep = deposits_col.find_one({"_id": ObjectId(dep_id_str)})
        if not dep or dep.get("status") != "pending":
            bot.answer_callback_query(call.id, "Already processed.")
            return

        target_uid = dep["user_id"]
        amount = round(float(dep["amount"]), 2)
        ensure_user(target_uid)

        if action == "app":
            users_col.update_one(
                {"_id": target_uid},
                {"$inc": {"upi_balance": amount, "deposited_total": amount}},
            )
            deposits_col.update_one({"_id": dep["_id"]}, {"$set": {"status": "approved"}})
            log_transaction(target_uid, "deposit_approve", amount, f"UTR {dep.get('utr')}", call.from_user.id)
            bot.send_message(
                target_uid,
                f"✅ Aapka *₹{amount:g}* UPI deposit approve ho gaya aur balance add ho gaya hai!",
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
                f"❌ Aapki *₹{amount:g}* deposit request reject kar di gayi hai.",
                parse_mode="Markdown",
            )
            bot.edit_message_caption(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                caption=call.message.caption + "\n\n❌ *REJECTED*",
                parse_mode="Markdown",
            )
