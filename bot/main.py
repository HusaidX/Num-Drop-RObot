import asyncio
from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand, BotCommandScopeChat, BotCommandScopeDefault
from bot.config import ADMIN_IDS, BOT_TOKEN, PORT
from bot.database.mongodb import ensure_indexes
from bot.handlers import admin_handlers, user_handlers


async def health(request: web.Request) -> web.Response:
    return web.Response(text="OK")


async def register_commands(bot: Bot):
    user_commands = [
        BotCommand(command="start", description="Open @NumDropRObot menu"),
        BotCommand(command="lang", description="Change bot language"),
        BotCommand(command="cancel", description="Cancel active deposit"),
    ]
    await bot.set_my_commands(user_commands, scope=BotCommandScopeDefault())

    admin_commands = user_commands + [
        BotCommand(command="stats", description="Admin stats & 5SIM balance"),
        BotCommand(command="dups", description="Inspect duplicate order IDs"),
        BotCommand(command="user", description="Lookup user profile & balance"),
        BotCommand(command="addbal", description="Adjust user balance manually"),
    ]
    for admin_id in ADMIN_IDS:
        try:
            await bot.set_my_commands(admin_commands, scope=BotCommandScopeChat(chat_id=admin_id))
        except Exception:
            pass


async def on_startup(bot: Bot):
    await ensure_indexes()
    await register_commands(bot)
    await user_handlers.recover_pending_orders(bot)


async def on_shutdown(bot: Bot, runner: web.AppRunner):
    try:
        await runner.cleanup()
    except Exception:
        pass
    try:
        await bot.session.close()
    except Exception:
        pass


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

    try:
        await dp.start_polling(bot)
    finally:
        await on_shutdown(bot, runner)


if __name__ == "__main__":
    asyncio.run(main())
