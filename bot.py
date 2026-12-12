
import os
import asyncio
import logging
import base64
import json
import uuid
import shutil
import tempfile
import urllib.request
from datetime import datetime, timezone, timedelta

from io import BytesIO
from pathlib import Path
from urllib.parse import urlparse

from groq import Groq
from PIL import Image
import yt_dlp

from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters
)

# =============== SETTINGS ===============

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
CF_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN")
CF_ACCOUNT = os.getenv("CLOUDFLARE_ACCOUNT_ID")
ADMIN_USER_ID = os.getenv("ADMIN_USER_ID", "").strip()
STATS_FILE = Path("bot_stats.json")

MODEL = "openai/gpt-oss-120b"

client = Groq(api_key=GROQ_API_KEY) if GROQ_API_KEY else None

MENU = [
    ["🤖 اسأل الذكاء الاصطناعي"],
    ["✍️ كتابة منشور", "🌍 ترجمة"],
    ["📝 تلخيص نص", "💡 أفكار إبداعية"],
    ["💻 مساعد البرمجة"],
    ["🕌 القسم الإسلامي"],
    ["🎨 إنشاء الصور", "🪄 تعديل الصور"],
    ["📥 تنزيل الفيديوهات والصور"],
    ["🎬 إنشاء الفيديوهات"],
    ["🎓 التعليم والدراسة"]
]

AI_MODES = {
    "🤖 اسأل الذكاء الاصطناعي":
        "أجب عن سؤال المستخدم بوضوح وبطريقة مفيدة.",

    "✍️ كتابة منشور":
        "اكتب منشوراً جميلاً وجذاباً حسب طلب المستخدم.",

    "🌍 ترجمة":
        "ترجم النص بدقة مع الحفاظ على المعنى.",

    "📝 تلخيص نص":
        "لخص النص مع الاحتفاظ بأهم المعلومات.",

    "💡 أفكار إبداعية":
        "اقترح أفكاراً إبداعية وعملية.",

    "💻 مساعد البرمجة":
        "أنت مساعد برمجة. اشرح الحل وأعط أمثلة عند الحاجة.",

    "🕌 القسم الإسلامي":
        "أجب بأدب وبالاستناد إلى القرآن والسنة الصحيحة، "
        "ولا تنسب حديثاً للنبي دون التأكد من صحته."
}

SERVICE_BUTTONS = set(AI_MODES) | {
    "📊 إحصائيات البوت",
    "🎨 إنشاء الصور",
    "🪄 تعديل الصور",
    "📥 تنزيل الفيديوهات والصور",
    "🎬 إنشاء الفيديوهات",
    "🎓 التعليم والدراسة",
    "🧠 حل التمارين بالذكاء الاصطناعي",
    "📚 تصفح DzExams",
    "🏫 التعليم المتوسط",
    "1 متوسط",
    "2 متوسط",
    "3 متوسط",
    "4 متوسط",
    "📅 2027",
    "📅 2026",
    "📅 2025",
    "📅 2024",
    "📅 2023",
    "📅 2022",
    "📅 2021",
    "📐 الرياضيات",
    "📝 فروض الفصل الأول",
    "📝 اختبارات الفصل الأول",
    "📝 فروض الفصل الثاني",
    "📝 اختبارات الفصل الثاني",
    "📝 فروض الفصل الثالث",
    "📝 اختبارات الفصل الثالث",
    "📖 دروس وتمارين",
    "🔙 القائمة الرئيسية"
}


# =============== AI ===============

def ask_ai(prompt, system="أنت مساعد ذكي ومفيد. أجب بلغة المستخدم."):
    if not client:
        return "مفتاح Groq غير موجود."

    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": prompt}
        ],
        max_tokens=1800
    )

    return response.choices[0].message.content


# =============== CLOUDFLARE ===============

def cloudflare_request(model, body, content_type="application/json"):
    if not CF_TOKEN or not CF_ACCOUNT:
        raise Exception("معلومات Cloudflare غير موجودة.")

    url = (
        f"https://api.cloudflare.com/client/v4/accounts/"
        f"{CF_ACCOUNT}/ai/run/{model}"
    )

    request = urllib.request.Request(
        url,
        data=body,
        headers={
            "Authorization": f"Bearer {CF_TOKEN}",
            "Content-Type": content_type
        },
        method="POST"
    )

    with urllib.request.urlopen(request, timeout=180) as response:
        data = response.read()

    try:
        result = json.loads(data)

        if not result.get("success", True):
            raise Exception(str(result.get("errors", "Cloudflare error")))

        image_data = result.get("result", {}).get("image")

        if image_data:
            return base64.b64decode(image_data)

        raise Exception("لم يتم العثور على الصورة في النتيجة.")

    except json.JSONDecodeError:
        return data


# =============== CREATE IMAGE ===============

def generate_image(prompt):
    body = json.dumps({
        "prompt": prompt,
        "steps": 4
    }).encode("utf-8")

    return cloudflare_request(
        "@cf/black-forest-labs/flux-1-schnell",
        body
    )


# =============== EDIT IMAGE ===============

def edit_image(image_bytes, prompt):
    image = Image.open(BytesIO(image_bytes)).convert("RGB")
    image.thumbnail((512, 512))

    resized = BytesIO()
    image.save(resized, format="JPEG", quality=90)
    image_bytes = resized.getvalue()

    boundary = "----TelegramBot" + uuid.uuid4().hex

    body = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="prompt"\r\n\r\n'
        f"{prompt}\r\n"
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="input_image_0"; '
        'filename="image.jpg"\r\n'
        "Content-Type: image/jpeg\r\n\r\n"
    ).encode("utf-8")

    body += image_bytes
    body += f"\r\n--{boundary}--\r\n".encode("utf-8")

    return cloudflare_request(
        "@cf/black-forest-labs/flux-2-klein-4b",
        body,
        f"multipart/form-data; boundary={boundary}"
    )


# =============== DOWNLOAD MEDIA ===============

ALLOWED_SITES = (
    "youtube.com",
    "youtu.be",
    "tiktok.com",
    "instagram.com",
    "facebook.com",
    "fb.watch"
)


def valid_media_url(url):
    try:
        host = (urlparse(url).hostname or "").lower()

        return any(
            host == site or host.endswith("." + site)
            for site in ALLOWED_SITES
        )
    except Exception:
        return False



def download_media(url):
    if not valid_media_url(url):
        raise Exception(
            "الرابط غير مدعوم. أرسل رابطاً من المنصات الأربعة."
        )

    folder = tempfile.mkdtemp(prefix="media_")

    is_youtube = (
        "youtube.com" in url.lower()
        or "youtu.be" in url.lower()
    )

    options = {
        "outtmpl": os.path.join(
            folder, "%(title).60s_%(id)s.%(ext)s"
        ),
        "format": "best[filesize<45M]/best",
        "noplaylist": True,
        "max_filesize": 45 * 1024 * 1024,
        "quiet": True,
        "no_warnings": True,
        "retries": 3,
        "fragment_retries": 3,
        "socket_timeout": 45,
        "overwrites": True,
        "extractor_retries": 3,
        "cachedir": False,
    }

    if is_youtube:
        options.update({
            "extractor_args": {
                "youtube": {
                    "player_client": ["android_vr", "web"]
                }
            }
        })

    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            ydl.download([url])

        files = [
            os.path.join(folder, name)
            for name in os.listdir(folder)
            if os.path.isfile(os.path.join(folder, name))
            and not name.endswith((".part", ".ytdl"))
        ]

        if not files:
            raise Exception("لم يتم العثور على ملف قابل للتنزيل.")

        return folder, files[:5]

    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise



async def send_downloaded_files(message, url):
    await message.reply_text("⏳ جاري محاولة تنزيل المحتوى...")

    folder = None

    try:
        folder, files = await asyncio.to_thread(
            download_media, url
        )

        for path in files:
            ext = Path(path).suffix.lower()

            with open(path, "rb") as file:
                if ext in (".jpg", ".jpeg", ".png", ".webp"):
                    await message.reply_photo(photo=file)

                elif ext == ".mp4":
                    await message.reply_video(video=file)

                elif ext == ".gif":
                    await message.reply_animation(animation=file)

                else:
                    await message.reply_document(document=file)

        await message.reply_text("✅ انتهت محاولة التنزيل.")

    except Exception as error:
        logging.exception("Download error")

        await message.reply_text(
            "❌ لم أتمكن من تنزيل هذا الرابط.\n"
            "قد يكون المحتوى خاصاً أو محمياً أو غير مدعوم.\n\n"
            f"التفاصيل: {str(error)[:400]}"
        )

    finally:
        if folder:
            shutil.rmtree(folder, ignore_errors=True)



# =============== DZEXAMS BROWSER ===============

DZEXAMS_BASE = "https://www.dzexams.com/ar"
DZEXAMS_PAGES = {
    ("1 متوسط", "📐 الرياضيات", "📝 فروض الفصل الأول"):
        f"{DZEXAMS_BASE}/1am/mathematiques/d1",
    ("1 متوسط", "📐 الرياضيات", "📝 اختبارات الفصل الأول"):
        f"{DZEXAMS_BASE}/1am/mathematiques/e1",
    ("1 متوسط", "📐 الرياضيات", "📝 فروض الفصل الثاني"):
        f"{DZEXAMS_BASE}/1am/mathematiques/d2",
    ("1 متوسط", "📐 الرياضيات", "📝 اختبارات الفصل الثاني"):
        f"{DZEXAMS_BASE}/1am/mathematiques/e2",
    ("1 متوسط", "📐 الرياضيات", "📝 فروض الفصل الثالث"):
        f"{DZEXAMS_BASE}/1am/mathematiques/d3",
    ("1 متوسط", "📐 الرياضيات", "📝 اختبارات الفصل الثالث"):
        f"{DZEXAMS_BASE}/1am/mathematiques/e3",
    ("1 متوسط", "📐 الرياضيات", "📖 دروس وتمارين"):
        f"{DZEXAMS_BASE}/1am/mathematiques/cours",
}


def education_keyboard(rows):
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


# =============== USER STATISTICS ===============

def record_start_user(user):
    if not user:
        return

    try:
        if STATS_FILE.exists():
            data = json.loads(STATS_FILE.read_text(encoding="utf-8"))
        else:
            data = {}

        now = datetime.now(timezone.utc).isoformat()
        key = str(user.id)
        entry = data.get(key, {
            "first_seen": now,
            "starts": 0
        })
        entry.update({
            "user_id": key,
            "first_name": user.first_name or "مستخدم",
            "username": user.username or "",
            "last_seen": now
        })
        entry["starts"] = int(entry.get("starts", 0)) + 1
        data[key] = entry

        STATS_FILE.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )
    except Exception:
        logging.exception("Could not save bot user statistics")


async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    if not ADMIN_USER_ID:
        await update.effective_message.reply_text(
            "إحصائيات البوت غير مفعّلة بعد. أضف ADMIN_USER_ID "
            "إلى GitHub Secrets ثم أعد تشغيل البوت."
        )
        return

    if not user or str(user.id) != ADMIN_USER_ID:
        await update.effective_message.reply_text("هذا الأمر مخصص لمالك البوت فقط.")
        return

    try:
        if STATS_FILE.exists():
            data = json.loads(STATS_FILE.read_text(encoding="utf-8"))
        else:
            data = {}

        users = list(data.values())
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        recent = 0
        for item in users:
            try:
                seen = datetime.fromisoformat(item.get("first_seen", ""))
                if seen >= cutoff:
                    recent += 1
            except (TypeError, ValueError):
                pass

        lines = [
            "📊 إحصائيات بوت الخدمات الذكي",
            "",
            f"👥 إجمالي من بدأوا البوت: {len(users)}",
            f"🆕 مستخدمون جدد خلال آخر 24 ساعة: {recent}",
            "",
            "👤 آخر 20 مستخدماً:"
        ]

        latest = sorted(
            users,
            key=lambda item: item.get("last_seen", ""),
            reverse=True
        )[:20]

        if not latest:
            lines.append("لا يوجد مستخدمون مسجلون بعد.")
        else:
            for index, item in enumerate(latest, 1):
                name = item.get("first_name", "مستخدم")
                username = item.get("username")
                handle = f" (@{username})" if username else ""
                lines.append(f"{index}. {name}{handle}")

        await update.effective_message.reply_text("\n".join(lines))
    except Exception:
        logging.exception("Could not read bot statistics")
        await update.effective_message.reply_text("تعذر قراءة الإحصائيات حالياً.")


# =============== START ===============

def menu_for_user(user):
    rows = list(MENU)
    if user and ADMIN_USER_ID and str(user.id) == ADMIN_USER_ID:
        rows.append(["📊 إحصائيات البوت"])
    return rows


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    record_start_user(update.effective_user)
    context.user_data.clear()

    keyboard = ReplyKeyboardMarkup(
        menu_for_user(update.effective_user),
        resize_keyboard=True
    )

    await update.message.reply_text(
        "👋 مرحباً بك في بوت الخدمات الذكي.\n\n"
        "اختر الخدمة التي تريد استعمالها:\n\n"
        "ملاحظة: نسجل اسم المستخدم واسم الحساب ووقت بدء الاستخدام لأغراض إحصائيات البوت.",
        reply_markup=keyboard
    )


# =============== TEXT HANDLER ===============

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    text = (message.text or "").strip()

    if not text:
        return

    # Reset previous service when selecting a new menu button
    if text in SERVICE_BUTTONS:
        context.user_data.clear()

    if text == "📊 إحصائيات البوت":
        await stats_command(update, context)
        return

    if text == "🎓 التعليم والدراسة":
        context.user_data.clear()
        keyboard = education_keyboard([
            ["🧠 حل التمارين بالذكاء الاصطناعي"],
            ["📚 تصفح DzExams"],
            ["🔙 القائمة الرئيسية"]
        ])
        await message.reply_text(
            "🎓 قسم التعليم والدراسة\n\n"
            "اختر خدمة الحل بالذكاء الاصطناعي أو تصفح الموارد الرسمية من DzExams.",
            reply_markup=keyboard
        )
        return

    if text == "📚 تصفح DzExams":
        context.user_data.clear()
        context.user_data["education_step"] = "level"
        await message.reply_text(
            "🏫 اختر الطور الدراسي:",
            reply_markup=education_keyboard([
                ["🏫 التعليم المتوسط"],
                ["🔙 القائمة الرئيسية"]
            ])
        )
        return

    if text == "🏫 التعليم المتوسط":
        context.user_data["education_step"] = "grade"
        await message.reply_text(
            "اختر السنة الدراسية:",
            reply_markup=education_keyboard([
                ["1 متوسط", "2 متوسط"],
                ["3 متوسط", "4 متوسط"],
                ["🔙 القائمة الرئيسية"]
            ])
        )
        return

    if text in ("1 متوسط", "2 متوسط", "3 متوسط", "4 متوسط"):
        if text != "1 متوسط":
            context.user_data["education_step"] = "grade"
            await message.reply_text(
                "هذه السنة لم نتحقق بعد من روابطها على DzExams. "
                "حالياً نبدأ بالسنة الأولى متوسط ثم نضيف بقية السنوات بعد اختبار روابطها.",
                reply_markup=education_keyboard([
                    ["1 متوسط", "2 متوسط"],
                    ["3 متوسط", "4 متوسط"],
                    ["🔙 القائمة الرئيسية"]
                ])
            )
            return
        context.user_data["education_grade"] = text
        context.user_data["education_step"] = "year"
        await message.reply_text(
            "📅 اختر السنة الموجودة على النماذج:",
            reply_markup=education_keyboard([
                ["📅 2027", "📅 2026"],
                ["📅 2025", "📅 2024"],
                ["📅 2023", "📅 2022"],
                ["📅 2021"],
                ["🔙 القائمة الرئيسية"]
            ])
        )
        return

    if text in ("📅 2027", "📅 2026", "📅 2025", "📅 2024",
                "📅 2023", "📅 2022", "📅 2021"):
        context.user_data["education_year"] = text.replace("📅 ", "")
        context.user_data["education_step"] = "subject"
        await message.reply_text(
            f"تم اختيار سنة {context.user_data['education_year']}. اختر المادة:",
            reply_markup=education_keyboard([
                ["📐 الرياضيات"],
                ["🔙 القائمة الرئيسية"]
            ])
        )
        return

    if text == "📐 الرياضيات":
        context.user_data["education_subject"] = text
        context.user_data["education_step"] = "type"
        await message.reply_text(
            "اختر نوع المورد:",
            reply_markup=education_keyboard([
                ["📝 فروض الفصل الأول", "📝 اختبارات الفصل الأول"],
                ["📝 فروض الفصل الثاني", "📝 اختبارات الفصل الثاني"],
                ["📝 فروض الفصل الثالث", "📝 اختبارات الفصل الثالث"],
                ["📖 دروس وتمارين"],
                ["🔙 القائمة الرئيسية"]
            ])
        )
        return

    if text in (
        "📝 فروض الفصل الأول", "📝 اختبارات الفصل الأول",
        "📝 فروض الفصل الثاني", "📝 اختبارات الفصل الثاني",
        "📝 فروض الفصل الثالث", "📝 اختبارات الفصل الثالث",
        "📖 دروس وتمارين"
    ):
        grade = context.user_data.get("education_grade")
        subject = context.user_data.get("education_subject")
        year = context.user_data.get("education_year")
        page_url = DZEXAMS_PAGES.get((grade, subject, text))
        if not page_url:
            await message.reply_text("لم نعثر على رابط موثّق لهذا الاختيار بعد.")
            return
        await message.reply_text(
            "✅ هذه صفحة DzExams الرسمية للموارد التي اخترتها:\n\n"
            f"🏫 المستوى: {grade}\n"
            f"📅 السنة المختارة: {year}\n"
            f"📐 المادة: الرياضيات\n"
            f"📚 النوع: {text}\n\n"
            "افتح الرابط، ثم اختر النموذج الموافق للسنة من القائمة داخل الموقع. "
            "الصفحة تعرض النماذج حسب السنوات، لكن اختيار السنة هنا لا يفلتر الصفحة تلقائياً.\n\n"
            f"{page_url}\n\n"
            "ملاحظة: البوت يرسل الرابط الرسمي ولا يعيد استضافة ملفات الموقع.",
            disable_web_page_preview=True
        )
        return

    if text == "🔙 القائمة الرئيسية":
        context.user_data.clear()
        keyboard = ReplyKeyboardMarkup(
            menu_for_user(update.effective_user),
            resize_keyboard=True
        )
        await message.reply_text("القائمة الرئيسية:", reply_markup=keyboard)
        return

    if text == "🧠 حل التمارين بالذكاء الاصطناعي":
        context.user_data["mode"] = "education_solve"
        await message.reply_text(
            "أرسل نص التمرين، وسأساعدك في الحل خطوة بخطوة."
        )
        return

    if context.user_data.get("mode") == "education_solve":
        await message.reply_text("🧠 جاري تحليل التمرين وحله خطوة بخطوة...")
        try:
            answer = await asyncio.to_thread(
                ask_ai,
                "حل التمرين التالي باللغة العربية وبطريقة تعليمية واضحة. " 
                "اشرح المعطيات والقوانين والخطوات، ثم أعط النتيجة النهائية. "
                "إذا كانت معلومات التمرين ناقصة فاطلب توضيحاً ولا تخترع معطيات.\\n\\n"
                + text,
                "أنت أستاذ متمكن. ساعد التلميذ على الفهم ولا تكتف بالنتيجة."
            )
            await message.reply_text(answer[:4000])
        except Exception as error:
            await message.reply_text(f"تعذر حل التمرين: {str(error)[:300]}")
        return

    # Image generation
    if context.user_data.get("mode") == "image":
        await message.reply_text("🎨 جاري إنشاء الصورة...")

        try:
            image = await asyncio.to_thread(generate_image, text)
            await message.reply_photo(photo=BytesIO(image))

        except Exception as error:
            await message.reply_text(
                f"تعذر إنشاء الصورة: {str(error)[:400]}"
            )

        context.user_data.clear()
        return

    # Image editing
    if context.user_data.get("mode") == "edit_prompt":
        image = context.user_data.get("edit_image")

        if not image:
            await message.reply_text("أرسل الصورة أولاً.")
            return

        await message.reply_text("🪄 جاري تعديل الصورة...")

        try:
            result = await asyncio.to_thread(
                edit_image, image, text
            )
            await message.reply_photo(photo=BytesIO(result))

        except Exception as error:
            await message.reply_text(
                f"تعذر تعديل الصورة: {str(error)[:400]}"
            )

        context.user_data.clear()
        return

    # Media download
    if context.user_data.get("mode") == "download":
        await send_downloaded_files(message, text)
        return

    # AI service selection
    if text in AI_MODES:
        context.user_data["mode"] = "ai"
        context.user_data["system"] = AI_MODES[text]

        await message.reply_text("اكتب طلبك الآن ✍️")
        return

    # Image generation selection
    if text == "🎨 إنشاء الصور":
        context.user_data["mode"] = "image"
        await message.reply_text(
            "اكتب وصف الصورة التي تريد إنشاءها 🎨"
        )
        return

    # Image editing selection
    if text == "🪄 تعديل الصور":
        context.user_data["mode"] = "edit_wait_image"

        await message.reply_text(
            "أرسل الصورة التي تريد تعديلها، "
            "ثم اكتب لي التغييرات التي تريدها."
        )
        return

    # Download selection
    if text == "📥 تنزيل الفيديوهات والصور":
        context.user_data["mode"] = "download"

        await message.reply_text(
            "📥 أرسل رابط الفيديو أو الصورة من:\n\n"
            "YouTube\nTikTok\nInstagram\nFacebook"
        )
        return

    # Video generation
    if text == "🎬 إنشاء الفيديوهات":
        await message.reply_text(
            "🎬 إنشاء الفيديوهات غير متاح حالياً في النسخة المجانية."
        )
        return

    # AI conversation
    if context.user_data.get("mode") == "ai":
        system = context.user_data.get(
            "system",
            "أنت مساعد ذكي ومفيد."
        )

        await message.reply_text("⏳ جاري التفكير...")

        try:
            answer = await asyncio.to_thread(
                ask_ai, text, system
            )
            await message.reply_text(answer[:4000])

        except Exception as error:
            await message.reply_text(
                f"حدث خطأ: {str(error)[:400]}"
            )

        return

    await message.reply_text(
        "اختر خدمة من القائمة أولاً، أو أرسل /start."
    )


# =============== PHOTO HANDLER ===============

async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get("mode") != "edit_wait_image":
        await update.message.reply_text(
            "لتعديل الصورة اختر 🪄 تعديل الصور أولاً."
        )
        return

    photo = update.message.photo[-1]
    telegram_file = await photo.get_file()

    buffer = BytesIO()
    await telegram_file.download_to_memory(out=buffer)

    image_bytes = buffer.getvalue()

    if len(image_bytes) > 10 * 1024 * 1024:
        await update.message.reply_text(
            "حجم الصورة كبير. أرسل صورة أصغر."
        )
        return

    context.user_data["edit_image"] = image_bytes
    context.user_data["mode"] = "edit_prompt"

    await update.message.reply_text(
        "✅ وصلت الصورة.\nالآن اكتب كيف تريد تعديلها."
    )


# =============== DOCUMENT HANDLER ===============

async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    document = update.message.document

    if (
        context.user_data.get("mode") == "edit_wait_image"
        and document.mime_type
        and document.mime_type.startswith("image/")
    ):
        if document.file_size and document.file_size > 10 * 1024 * 1024:
            await update.message.reply_text("حجم الصورة كبير.")
            return

        try:
            telegram_file = await document.get_file()
            buffer = BytesIO()
            await telegram_file.download_to_memory(out=buffer)

            context.user_data["edit_image"] = buffer.getvalue()
            context.user_data["mode"] = "edit_prompt"

            await update.message.reply_text(
                "✅ وصلت الصورة. اكتب الآن التعديلات التي تريدها."
            )

        except Exception as error:
            await update.message.reply_text(
                f"تعذر استقبال الصورة: {str(error)[:400]}"
            )

        return

    await update.message.reply_text(
        "هذا الملف غير مدعوم. أرسل صورة إذا كنت تريد تعديلها."
    )


# =============== HELP ===============

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "أرسل /start لعرض الخدمات واختيار الخدمة التي تريدها."
    )


# =============== MAIN ===============

def main():
    if not TELEGRAM_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN غير موجود.")

    app = Application.builder().token(TELEGRAM_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("stats", stats_command))

    app.add_handler(
        MessageHandler(filters.PHOTO, handle_photo)
    )

    app.add_handler(
        MessageHandler(filters.Document.ALL, handle_document)
    )

    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            handle_message
        )
    )

    logging.info("Bot is running...")
    app.run_polling()


if __name__ == "__main__":
    main()
