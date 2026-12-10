
import os
import asyncio
import logging
from groq import Groq
from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters
)

# إعداد سجل الأخطاء
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# الاتصال بـ Groq
client = Groq(api_key=os.environ["GROQ_API_KEY"])

# قائمة الخدمات
MENU = [
    ["🤖 اسأل الذكاء الاصطناعي"],
    ["✍️ كتابة منشور", "🌍 ترجمة"],
    ["📝 تلخيص نص", "💡 أفكار إبداعية"],
    ["🎤 التحدث بالصوت", "🖼️ تحليل الصور"],
    ["📄 ملفات PDF", "💻 مساعد البرمجة"],
    ["🌐 البحث عن المعلومات"],
    ["🕌 القسم الإسلامي"],
    ["🎨 إنشاء الصور"],
]

# تعليمات المساعد
SYSTEM = """
أنت مساعد ذكي للخدمات العامة.
أجب باللغة التي يستعملها المستخدم.
كن واضحاً ومهذباً ومفيداً.
ساعد في الإجابة والكتابة والترجمة والتلخيص
وتوليد الأفكار.
لا تخترع المعلومات إذا لم تكن متأكداً منها.
"""

# رسالة البداية
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = ReplyKeyboardMarkup(
        MENU,
        resize_keyboard=True
    )

    context.user_data["mode"] = None

    await update.message.reply_text(
        "مرحباً بك في بوت الخدمات الذكي 🤖\n\n"
        "أنا مساعدك الذكي، أستطيع مساعدتك في:\n"
        "✅ الإجابة عن الأسئلة\n"
        "✅ كتابة المنشورات\n"
        "✅ الترجمة\n"
        "✅ تلخيص النصوص\n"
        "✅ اقتراح الأفكار\n\n"
        "اختر الخدمة من القائمة:",
        reply_markup=keyboard
    )

# معالجة الرسائل
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):

    text = update.message.text

    services = {
        "🤖 اسأل الذكاء الاصطناعي": (
            "أجب عن سؤال المستخدم",
            "اكتب سؤالك الآن:"
        ),
        "✍️ كتابة منشور": (
            "اكتب منشوراً احترافياً وجذاباً",
            "ما موضوع المنشور؟"
        ),
        "🌍 ترجمة": (
            "ترجم النص مع الحفاظ على المعنى",
            "أرسل النص الذي تريد ترجمته:"
        ),
        "📝 تلخيص نص": (
            "لخص النص واستخرج أهم النقاط",
            "أرسل النص الذي تريد تلخيصه:"
        ),
        "💡 أفكار إبداعية": (
            "اقترح أفكاراً إبداعية وعملية",
            "ما المجال الذي تريد أفكاراً عنه؟"
        )
    }

    if text in services:
        mode, question = services[text]
        context.user_data["mode"] = mode
        await update.message.reply_text(question)
        return

    mode = context.user_data.get(
        "mode",
        "أجب عن سؤال المستخدم"
    )

    waiting = await update.message.reply_text(
        "⏳ جاري العمل، انتظر قليلاً..."
    )

    try:
        response = await asyncio.to_thread(
            client.chat.completions.create,
            model="openai/gpt-oss-120b",
            messages=[
                {
                    "role": "system",
                    "content": SYSTEM + "\nالمهمة: " + mode
                },
                {
                    "role": "user",
                    "content": text
                }
            ],
            temperature=0.7,
            max_tokens=1500
        )

        answer = response.choices[0].message.content

        if not answer:
            answer = "لم أتمكن من إنشاء إجابة. حاول مرة أخرى."

        # إرسال الإجابة على أجزاء إذا كانت طويلة
        for i in range(0, len(answer), 4000):
            await update.message.reply_text(answer[i:i + 4000])

        await waiting.delete()

    except Exception as e:
        logger.exception("Groq Error")
        await waiting.edit_text(
            "عذراً، حدث خطأ مؤقت. حاول مرة أخرى."
        )

# أمر المساعدة
async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🤖 بوت الخدمات الذكي\n\n"
        "أستطيع الإجابة والكتابة والترجمة والتلخيص "
        "واقتراح الأفكار.\n\n"
        "اضغط /start لعرض الخدمات."
    )

# تشغيل البوت
def main():
    app = Application.builder().token(
        os.environ["TELEGRAM_BOT_TOKEN"]
    ).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))

    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            handle_message
        )
    )

    print("Smart bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
