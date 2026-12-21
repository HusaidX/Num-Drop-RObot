from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton

main_menu_reply = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="📱 Number"), KeyboardButton(text="💰 Wallet")],
        [KeyboardButton(text="🆘 Help"), KeyboardButton(text="📊 Stats")],
    ],
    resize_keyboard=True,
)


def start_inline_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📱 Buy Number", callback_data="buy_svc")],
        [
            InlineKeyboardButton(text="➕ Deposit QR", callback_data="dep_start"),
            InlineKeyboardButton(text="💼 Balance", callback_data="wallet"),
        ],
    ])


def services_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="Telegram", callback_data="svc:telegram"),
            InlineKeyboardButton(text="WhatsApp", callback_data="svc:whatsapp"),
        ],
        [
            InlineKeyboardButton(text="Instagram", callback_data="svc:instagram"),
            InlineKeyboardButton(text="Facebook", callback_data="svc:facebook"),
        ],
    ])


def servers_kb(service: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⭐ Server 1 (Trusted)", callback_data=f"srv:{service}:s1")],
        [InlineKeyboardButton(text="⚡ Server 2 (Normal)", callback_data=f"srv:{service}:s2")],
        [InlineKeyboardButton(text="⚠️ Server 3 (Risky)", callback_data=f"srv:{service}:s3")],
    ])


def countries_kb(service: str, server_key: str, options: list[dict]) -> InlineKeyboardMarkup:
    rows = []
    for o in options[:10]:
        txt = f"{o['country'].title()} • ₹{o['base_inr']:.2f} [{o['count']}]"
        rows.append([InlineKeyboardButton(
            text=txt,
            callback_data=f"cnt:{service}:{server_key}:{o['country']}:{o['operator']}:{o['base_inr']}",
        )])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def tiers_kb(service: str, server_key: str, country: str, operator: str, base_inr: float, tiers: dict) -> InlineKeyboardMarkup:
    rows = []
    for k, t in tiers.items():
        price = round(base_inr * t["mult"], 2)
        rows.append([InlineKeyboardButton(
            text=f"{t['label']} — ₹{price:.2f}",
            callback_data=f"buy:{service}:{server_key}:{country}:{operator}:{k}:{price}",
        )])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def order_actions_kb(order_id) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🚫 Report Ban", callback_data=f"ban:{order_id}"),
        InlineKeyboardButton(text="❌ Cancel", callback_data=f"cncl:{order_id}"),
    ]])


def admin_deposit_kb(dep_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Accept", callback_data=f"dep_ok:{dep_id}"),
        InlineKeyboardButton(text="❌ Decline", callback_data=f"dep_no:{dep_id}"),
    ]])


def admin_ban_kb(order_id, user_id: int, price: float) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="💸 Refund", callback_data=f"ban_ref:{order_id}:{user_id}:{price}"),
        InlineKeyboardButton(text="🛑 Reject", callback_data=f"ban_rej:{order_id}:{user_id}"),
    ]])
