import asyncio
from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from bot.config import BOT_TOKEN, PORT
from bot.database.mongodb import ensure_indexes
from bot.handlers import user_handlers, admin_handlers


async def health(request: web.Request) -> web.Response:
    return web.Response(text="OK")


async def on_startup(bot: Bot):
    await ensure_indexes()
    await user_handlers.recover_pending_orders(bot)


async def main():
    app = web.Application()
    app.router.add_get("/health", health)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()

    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.startup.register(on_startup)
    dp.include_router(user_handlers.router)
    dp.include_router(admin_handlers.router)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
