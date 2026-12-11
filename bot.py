
import os
import asyncio
import logging
import json
import base64
import urllib.request
import urllib.error
from io import BytesIO

from groq import Groq
from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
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
    ["🎬 إنشاء الفيديوهات"]
]

SYSTEM = """
أنت مساعد ذكي متعدد الخدمات.
أجب بلغة المستخدم وبطريقة واضحة ومهذبة.
لا تخترع المعلومات.
إذا لم تكن متأكداً فقل ذلك.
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
        "ساعد المستخدم في فهم الموضوع، ووضح إن كانت المعلومة تحتاج إلى مصدر حديث.",
        "ما المعلومة التي تبحث عنها؟"
    ),
    "🕌 القسم الإسلامي": (
        "أجب بالاعتماد على القرآن والسنة الصحيحة. لا تنسب حديثاً للنبي دون التأكد من صحته.",
        "مرحباً بك في القسم الإسلامي 🕌\nاكتب سؤالك:"
    )
}


def generate_image(prompt):
    account_id = os.environ["CLOUDFLARE_ACCOUNT_ID"]
    api_token = os.environ["CLOUDFLARE_API_TOKEN"]

    url = (
        f"https://api.cloudflare.com/client/v4/accounts/"
        f"{account_id}/ai/run/"
        "@cf/black-forest-labs/flux-1-schnell"
    )

    payload = json.dumps({
        "prompt": prompt,
        "steps": 4
    }).encode("utf-8")

    request = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Authorization": f"Bearer {api_token}",
            "Content-Type": "application/json",
            "Accept": "image/png"
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            content = response.read()
            content_type = response.headers.get("Content-Type", "")

        # بعض الاستجابات تكون صورة مباشرة
        if content_type.startswith("image/"):
            return content

        # وفي حالات أخرى تكون JSON
        result = json.loads(content.decode("utf-8"))

        if not result.get("success"):
            raise Exception(str(result.get("errors", result)))

        image_data = result["result"]["image"]
        return base64.b64decode(image_data)

    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        raise Exception(f"Cloudflare HTTP {error.code}: {details[:1000]}")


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

    if user_text == "🎨 إنشاء الصور":
        context.user_data["mode"] = "image"
        await update.message.reply_text(
            "🎨 اكتب وصف الصورة التي تريد إنشاءها:"
        )
        return

    if user_text == "🎬 إنشاء الفيديوهات":
        await update.message.reply_text(
            "🎬 خدمة إنشاء الفيديوهات سنضيفها في مرحلة قادمة."
        )
        return

    if user_text == "🎤 التحدث بالصوت":
        await update.message.reply_text(
            "🎤 خدمة الصوت سنضيفها لاحقاً."
        )
        return

    if user_text == "🖼️ تحليل الصور":
        await update.message.reply_text(
            "🖼️ خدمة تحليل الصور سنضيفها لاحقاً."
        )
        return

    if user_text == "📄 ملفات PDF":
        await update.message.reply_text(
            "📄 خدمة قراءة ملفات PDF سنضيفها لاحقاً."
        )
        return

    if user_text in SERVICES:
        mode, prompt = SERVICES[user_text]
        context.user_data["mode"] = mode
        await update.message.reply_text(prompt)
        return

    mode = context.user_data.get(
        "mode",
        "أجب عن سؤال المستخدم."
    )

    if mode == "image":
        waiting = await update.message.reply_text(
            "🎨 جاري إنشاء الصورة، انتظر قليلاً..."
        )

        try:
            image_bytes = await asyncio.to_thread(
                generate_image,
                user_text
            )

            await waiting.delete()

            await update.message.reply_photo(
                photo=BytesIO(image_bytes),
                caption="✨ تم إنشاء صورتك بالذكاء الاصطناعي"
            )

        except Exception as error:
            logger.exception("Image generation failed")
            await waiting.edit_text(
                "تعذر إنشاء الصورة.\n\n"
                f"تفاصيل الخطأ:\n{str(error)[:2500]}"
            )

        return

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
