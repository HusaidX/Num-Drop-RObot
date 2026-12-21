import urllib.parse
import aiohttp
from bot.config import (
    FIVESIM_API_KEY,
    FIVESIM_BASE_URL,
    PROVIDER_CURRENCY,
    RUB_TO_INR,
    USD_TO_INR,
    BASE_MULTIPLIER,
)


def to_inr(amount: float, apply_base_mult: bool = True) -> float:
    rate = USD_TO_INR if PROVIDER_CURRENCY == "USD" else RUB_TO_INR
    val = float(amount) * rate
    if apply_base_mult:
        val *= BASE_MULTIPLIER
    return round(val, 2)


class FiveSimClient:
    def __init__(self):
        self.headers = {"Authorization": f"Bearer {FIVESIM_API_KEY}", "Accept": "application/json"}

    async def get_profile(self) -> dict:
        async with aiohttp.ClientSession() as s:
            async with s.get(f"{FIVESIM_BASE_URL}/user/profile", headers=self.headers, timeout=15) as r:
                r.raise_for_status()
                return await r.json()

    async def get_prices(self, product: str) -> dict:
        async with aiohttp.ClientSession() as s:
            async with s.get(f"{FIVESIM_BASE_URL}/guest/prices", params={"product": product}, timeout=20) as r:
                r.raise_for_status()
                return await r.json()

    async def buy_number(self, country: str, operator: str, product: str) -> dict:
        url = f"{FIVESIM_BASE_URL}/user/buy/activation/{country}/{operator}/{product}"
        async with aiohttp.ClientSession() as s:
            async with s.get(url, headers=self.headers, timeout=20) as r:
                r.raise_for_status()
                return await r.json()

    async def check_order(self, order_id) -> dict:
        async with aiohttp.ClientSession() as s:
            async with s.get(f"{FIVESIM_BASE_URL}/user/check/{order_id}", headers=self.headers, timeout=20) as r:
                r.raise_for_status()
                return await r.json()

    async def cancel_order(self, order_id) -> dict:
        async with aiohttp.ClientSession() as s:
            async with s.get(f"{FIVESIM_BASE_URL}/user/cancel/{order_id}", headers=self.headers, timeout=20) as r:
                r.raise_for_status()
                return await r.json()


def build_upi_qr_url(upi_id: str, name: str, amount: float, note: str) -> str:
    upi_uri = (
        f"upi://pay?pa={urllib.parse.quote(upi_id)}"
        f"&pn={urllib.parse.quote(name)}&am={amount:.2f}&cu=INR&tn={urllib.parse.quote(note)}"
    )
    return f"https://api.qrserver.com/v1/create-qr-code/?size=300x300&data={urllib.parse.quote(upi_uri)}"
