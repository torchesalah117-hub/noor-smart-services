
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

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

client = Groq(api_key=os.environ["GROQ_API_KEY"])

MODEL = "openai/gpt-oss-120b"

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

SYSTEM = """
أنت مساعد ذكي متعدد الخدمات.
أجب بلغة المستخدم وبطريقة واضحة ومهذبة.
لا تخترع المعلومات.
إذا لم تكن متأكداً من معلومة فقل ذلك.
"""

SERVICES = {
    "🤖 اسأل الذكاء الاصطناعي": (
        "أجب عن سؤال المستخدم.",
        "اكتب سؤالك الآن:"
    ),
    "✍️ كتابة منشور": (
        "اكتب منشوراً احترافياً وجذاباً.",
        "ما موضوع المنشور؟"
    ),
    "🌍 ترجمة": (
        "ترجم النص مع الحفاظ على المعنى.",
        "أرسل النص الذي تريد ترجمته:"
    ),
    "📝 تلخيص نص": (
        "لخص النص واستخرج أهم النقاط.",
        "أرسل النص الذي تريد تلخيصه:"
    ),
    "💡 أفكار إبداعية": (
        "اقترح أفكاراً إبداعية وعملية.",
        "ما المجال الذي تريد أفكاراً عنه؟"
    ),
    "💻 مساعد البرمجة": (
        "أنت خبير برمجة. اشرح الحل خطوة بخطوة واكتب كوداً واضحاً.",
        "ما المشكلة البرمجية التي تريد حلها؟"
    ),
    "🌐 البحث عن المعلومات": (
        "ساعد المستخدم في فهم الموضوع، واذكر إن كانت المعلومة تحتاج إلى تحقق من مصدر حديث.",
        "ما المعلومة التي تبحث عنها؟"
    ),
    "🕌 القسم الإسلامي": (
        "أنت مساعد إسلامي. أجب بالاعتماد على القرآن والسنة الصحيحة. لا تنسب حديثاً للنبي دون التأكد من صحته. وضح مواضع الخلاف، وإذا لم تكن متأكداً فقل ذلك.",
        "مرحباً بك في القسم الإسلامي 🕌\nاكتب سؤالك عن الصلاة أو الأذكار أو الأدعية أو السيرة:"
    ),
}

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["mode"] = None

    keyboard = ReplyKeyboardMarkup(
        MENU,
        resize_keyboard=True
    )

    await update.message.reply_text(
        "مرحباً بك في بوت الخدمات الذكي 🤖\n\n"
        "اختر الخدمة التي تريد استعمالها:",
        reply_markup=keyboard
    )

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_text = update.message.text

    if user_text in SERVICES:
        mode, prompt = SERVICES[user_text]
        context.user_data["mode"] = mode
        await update.message.reply_text(prompt)
        return

    if user_text == "🎤 التحدث بالصوت":
        await update.message.reply_text(
            "🎤 خدمة الصوت تحتاج إلى ربط نظام تحويل الصوت إلى نص. سنضيفها في مرحلة قادمة."
        )
        return

    if user_text == "🖼️ تحليل الصور":
        await update.message.reply_text(
            "🖼️ خدمة تحليل الصور تحتاج إلى ربط نموذج يدعم الصور. سنضيفها في مرحلة قادمة."
        )
        return

    if user_text == "📄 ملفات PDF":
        await update.message.reply_text(
            "📄 أستطيع تلخيص ملفات PDF بعد إضافة نظام قراءة الملفات. سنربطها في مرحلة قادمة."
        )
        return

    if user_text == "🎨 إنشاء الصور":
        await update.message.reply_text(
            "🎨 إنشاء الصور يحتاج إلى خدمة توليد صور وربط مفتاحها. سنضيفها في مرحلة قادمة."
        )
        return

    mode = context.user_data.get(
        "mode",
        "أجب عن سؤال المستخدم."
    )

    waiting = await update.message.reply_text(
        "⏳ جاري العمل، انتظر قليلاً..."
    )

    try:
        response = await asyncio.to_thread(
            client.chat.completions.create,
            model=MODEL,
            messages=[
                {
                    "role": "system",
                    "content": SYSTEM + "\nالمهمة: " + mode
                },
                {
                    "role": "user",
                    "content": user_text
                }
            ],
            temperature=0.7,
            max_tokens=1500
        )

        answer = response.choices[0].message.content

        if not answer:
            answer = "لم أتمكن من إنشاء إجابة. حاول مرة أخرى."

        await waiting.delete()

        for i in range(0, len(answer), 4000):
            await update.message.reply_text(answer[i:i + 4000])

    except Exception:
        logger.exception("AI request failed")
        await waiting.edit_text(
            "عذراً، حدث خطأ مؤقت. حاول مرة أخرى."
        )

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🤖 بوت الخدمات الذكي\n"
        "استعمل /start لعرض قائمة الخدمات."
    )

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
