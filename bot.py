
import os
from groq import Groq
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters
)

client = Groq(api_key=os.environ["GROQ_API_KEY"])

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "مرحباً بك في بوت الخدمات الذكي 🤖\n\n"
        "أنا مساعدك الذكي، اسألني أي سؤال وسأساعدك!\n\n"
        "أرسل رسالتك للبدء."
    )

async def ai_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = await update.message.reply_text("⏳ جاري التفكير...")

    try:
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {
                    "role": "system",
                    "content": "أنت مساعد ذكي ومفيد. أجب باللغة التي يستعملها المستخدم، وكن واضحاً ومهذباً."
                },
                {
                    "role": "user",
                    "content": update.message.text
                }
            ]
        )

        answer = response.choices[0].message.content
        await message.edit_text(answer[:4000])

        except Exception as e:
        print(f"Groq Error: {type(e).__name__}: {e}")
        await message.edit_text(
            "عذراً، حدث خطأ مؤقت. حاول مرة أخرى بعد قليل."
        )

def main():
    app = Application.builder().token(
        os.environ["TELEGRAM_BOT_TOKEN"]
    ).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, ai_reply)
    )

    print("Smart bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
