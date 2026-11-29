import telebot
from config import BOT_TOKEN
from handlers_admin import register_admin_handlers
from handlers_deposit import register_deposit_handlers
from handlers_user import register_user_handlers

bot = telebot.TeleBot(BOT_TOKEN)

# Handlers registration order: admin -> deposit -> user
register_admin_handlers(bot)
register_deposit_handlers(bot)
register_user_handlers(bot)

if __name__ == "__main__":
    print("Bot is starting...")
    bot.infinity_polling(skip_pending=True)
  
