import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
import telebot
from config import BOT_TOKEN, MONGO_URI
from db import init_defaults
from handlers_admin import register_admin_handlers
from handlers_deposit import register_deposit_handlers
from handlers_user import register_user_handlers

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN missing in environment variables.")
if not MONGO_URI:
    raise RuntimeError("MONGO_URI missing in environment variables.")

init_defaults()

bot = telebot.TeleBot(BOT_TOKEN)

register_admin_handlers(bot)
register_deposit_handlers(bot)
register_user_handlers(bot)


class HealthCheckHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/plain")
        self.end_headers()
        self.wfile.write(b"Bot is running!")

    def log_message(self, format, *args):
        return


def run_web_server():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), HealthCheckHandler)
    print(f"Health check server listening on port {port}")
    server.serve_forever()


if __name__ == "__main__":
    threading.Thread(target=run_web_server, daemon=True).start()
    print("Bot is starting...")
    bot.infinity_polling(skip_pending=True, timeout=20, long_polling_timeout=20)
