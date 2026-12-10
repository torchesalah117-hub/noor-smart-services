import os
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters
)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "مرحباً بك في بوت الخدمات الذكي 🤖\n\n"
        "أنا هنا لمساعدتك وتقديم خدمات مفيدة لك."
    )

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "خدماتنا قيد التجهيز 🚀"
    )

def main():
    app = Application.builder().token(
    os.environ["TELEGRAM_BOT_TOKEN"]
).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))

    print("Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
