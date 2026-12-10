
import os
from groq import Groq
from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters
)

client = Groq(api_key=os.environ["GROQ_API_KEY"])

MENU = [
    ["🤖 اسأل الذكاء الاصطناعي"],
    ["✍️ كتابة منشور", "🌍 ترجمة"],
    ["📝 تلخيص نص", "💡 أفكار إبداعية"],
]

SYSTEM = """
أنت مساعد ذكي للخدمات العامة.
أجب بلغة المستخدم وبأسلوب واضح ومهذب.
ساعد في الإجابة وكتابة المنشورات والترجمة والتلخيص
وتوليد الأفكار.
لا تخترع المعلومات إذا لم تكن متأكداً منها.
"""

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = ReplyKeyboardMarkup(
        MENU, resize_keyboard=True
    )
    await update.message.reply_text(
        "مرحباً بك في بوت الخدمات الذكي 🤖\n\n"
        "اختر الخدمة التي تريدها من القائمة:",
        reply_markup=keyboard
    )

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text

    if text == "🤖 اسأل الذكاء الاصطناعي":
        context.user_data["mode"] = "أجب عن سؤال المستخدم"
        await update.message.reply_text("اكتب سؤالك الآن:")
        return

    if text == "✍️ كتابة منشور":
        context.user_data["mode"] = "اكتب منشوراً احترافياً وجذاباً"
        await update.message.reply_text("ما موضوع المنشور؟")
        return

    if text == "🌍 ترجمة":
        context.user_data["mode"] = "ترجم النص مع الحفاظ على المعنى"
        await update.message.reply_text("أرسل النص الذي تريد ترجمته:")
        return

    if text == "📝 تلخيص نص":
        context.user_data["mode"] = "لخص النص مع استخراج أهم النقاط"
        await update.message.reply_text("أرسل النص الذي تريد تلخيصه:")
        return

    if text == "💡 أفكار إبداعية":
        context.user_data["mode"] = "اقترح أفكاراً إبداعية وعملية"
        await update.message.reply_text("ما المجال الذي تريد أفكاراً عنه؟")
        return

    mode = context.user_data.get("mode", "أجب عن سؤال المستخدم")

    waiting = await update.message.reply_text("⏳ جاري العمل...")

    try:
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": SYSTEM + "\nالمهمة: " + mode},
                {"role": "user", "content": text}
            ],
            temperature=0.7,
            max_tokens=1500
        )

        answer = response.choices[0].message.content
        await waiting.edit_text(answer[:4000])

    except Exception as e:
        print(f"Groq Error: {type(e).__name__}: {e}")
        await waiting.edit_text(
            "عذراً، حدث خطأ مؤقت. حاول مرة أخرى."
        )

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "أنا بوت الخدمات الذكي 🤖\n"
        "أستطيع الإجابة والكتابة والترجمة والتلخيص."
    )

def main():
    app = Application.builder().token(
        os.environ["TELEGRAM_BOT_TOKEN"]
    ).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message)
    )

    print("Smart bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
