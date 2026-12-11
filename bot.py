
import os
import asyncio
import logging
import base64
import json
import uuid
import shutil
import tempfile
import urllib.request

from io import BytesIO
from pathlib import Path
from urllib.parse import urlparse, urljoin
from html.parser import HTMLParser

from groq import Groq
from ddgs import DDGS
from pypdf import PdfReader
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

MODEL = "openai/gpt-oss-120b"

client = Groq(api_key=GROQ_API_KEY) if GROQ_API_KEY else None

MENU = [
    ["🤖 اسأل الذكاء الاصطناعي"],
    ["✍️ كتابة منشور", "🌍 ترجمة"],
    ["📝 تلخيص نص", "💡 أفكار إبداعية"],
    ["📄 ملفات PDF", "💻 مساعد البرمجة"],
    ["🌐 البحث الحقيقي في الإنترنت"],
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
    "🎨 إنشاء الصور",
    "🪄 تعديل الصور",
    "📥 تنزيل الفيديوهات والصور",
    "🌐 البحث الحقيقي في الإنترنت",
    "📄 ملفات PDF",
    "🎬 إنشاء الفيديوهات",
    "🎓 التعليم والدراسة",
    "📚 الفروض والاختبارات",
    "🧠 حل التمارين بالذكاء الاصطناعي",
    "🎓 شهادة التعليم المتوسط BEM",
    "🎓 شهادة البكالوريا BAC",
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


# =============== WEB SEARCH ===============

def web_search(query):
    results = DDGS().text(query, max_results=5)

    if not results:
        return "لم أجد نتائج لهذا البحث."

    output = "🔎 نتائج البحث:\n\n"

    for item in results:
        output += (
            f"📌 {item.get('title', '')}\n"
            f"{item.get('body', '')}\n"
            f"🔗 {item.get('href', '')}\n\n"
        )

    return output[:12000]


# =============== EDUCATION PDF SEARCH ===============

class PDFLinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self._href = None
        self._text = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            attrs = dict(attrs)
            href = attrs.get("href")
            if href:
                self._href = href
                self._text = []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            self.links.append((self._href, " ".join(self._text).strip()))
            self._href = None
            self._text = []


def fetch_pdf_bytes(url):
    """Fetch a PDF from a result page, following DzExams model pages when needed."""
    headers = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}
    queue = [(url, 0)]
    visited = set()
    max_pages = 28

    while queue and len(visited) < max_pages:
        current, depth = queue.pop(0)
        if current in visited:
            continue
        visited.add(current)

        try:
            request = urllib.request.Request(current, headers=headers)
            with urllib.request.urlopen(request, timeout=25) as response:
                data = response.read(16 * 1024 * 1024 + 1)
                final_url = response.geturl()
                content_type = response.headers.get("Content-Type", "").lower()

            if len(data) > 16 * 1024 * 1024:
                continue
            if data.startswith(b"%PDF-"):
                return data
            if "application/pdf" in content_type:
                if data.startswith(b"%PDF"):
                    return data
                continue
            if "html" not in content_type and not data.lstrip().startswith((b"<", b"<!")):
                continue

            html = data.decode("utf-8", errors="ignore")
            parser = PDFLinkParser()
            parser.feed(html)

            direct = []
            internal = []
            base_host = (urlparse(final_url).hostname or "").lower()

            for href, label in parser.links:
                absolute = urljoin(final_url, href).split("#", 1)[0]
                parsed = urlparse(absolute)
                host = (parsed.hostname or "").lower()
                hint = (href + " " + label).lower()

                if parsed.scheme not in ("http", "https"):
                    continue
                if host == base_host or host.endswith(".dzexams.com") or base_host.endswith(".dzexams.com") and host.endswith("dzexams.com"):
                    if ".pdf" in hint or ".pdf" in parsed.path.lower() or any(word in hint for word in ("تحميل", "download", "pdf", "document", "تنزيل")):
                        direct.append(absolute)
                    elif depth < 2 and absolute not in visited and absolute != final_url:
                        # DzExams lists each exam as a model page; its link text is often only "النموذج 1".
                        if any(word in (label + " " + href).lower() for word in ("نموذج", "اختبار", "فرض", "exam", "test", "document", "pdf")) or depth == 0:
                            internal.append(absolute)

            for candidate in direct[:12]:
                try:
                    req = urllib.request.Request(candidate, headers=headers)
                    with urllib.request.urlopen(req, timeout=25) as response:
                        pdf = response.read(16 * 1024 * 1024 + 1)
                        ctype = response.headers.get("Content-Type", "").lower()
                    if len(pdf) <= 16 * 1024 * 1024 and (pdf.startswith(b"%PDF-") or "application/pdf" in ctype and pdf.startswith(b"%PDF")):
                        return pdf
                except Exception:
                    continue

            # Follow the first model pages, not every navigation/footer link.
            for link in internal[:18]:
                if link not in visited:
                    queue.append((link, depth + 1))

        except Exception:
            logging.debug("Could not inspect education page %s", current, exc_info=True)
            continue

    return None

def search_education_pdfs(query, max_files=3):
    searches = [
        f"site:dzexams.com {query} filetype:pdf",
        f"site:dzexams.com {query} تحميل PDF"
    ]
    found = []
    seen = set()
    for search_query in searches:
        try:
            results = DDGS().text(search_query, max_results=8)
        except Exception:
            continue

        for item in results or []:
            url = item.get("href", "")
            title = item.get("title", "امتحان أو اختبار")
            if not url or url in seen:
                continue
            seen.add(url)
            try:
                data = fetch_pdf_bytes(url)
                if data:
                    found.append((title[:150], data))
                    if len(found) >= max_files:
                        return found
            except Exception:
                logging.exception("PDF retrieval failed for %s", url)
    return found


# =============== PDF ===============

def read_pdf(pdf_bytes):
    reader = PdfReader(BytesIO(pdf_bytes))
    text = ""

    for page in reader.pages[:30]:
        text += page.extract_text() or ""

    if not text.strip():
        return ""

    return text[:18000]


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


# =============== START ===============

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()

    keyboard = ReplyKeyboardMarkup(
        MENU,
        resize_keyboard=True
    )

    await update.message.reply_text(
        "👋 مرحباً بك في بوت الخدمات الذكي.\n\n"
        "اختر الخدمة التي تريد استعمالها:",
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

    # Education section and actions
    if text == "🎓 التعليم والدراسة":
        context.user_data.clear()
        keyboard = ReplyKeyboardMarkup(
            [
                ["📚 الفروض والاختبارات"],
                ["🧠 حل التمارين بالذكاء الاصطناعي"],
                ["🎓 شهادة التعليم المتوسط BEM"],
                ["🎓 شهادة البكالوريا BAC"],
                ["🔙 القائمة الرئيسية"]
            ],
            resize_keyboard=True
        )
        await message.reply_text(
            "🎓 قسم التعليم والدراسة\\n\\n"
            "اختر الخدمة التي تحتاجها:",
            reply_markup=keyboard
        )
        return

    if text == "🔙 القائمة الرئيسية":
        context.user_data.clear()
        keyboard = ReplyKeyboardMarkup(MENU, resize_keyboard=True)
        await message.reply_text(
            "القائمة الرئيسية:",
            reply_markup=keyboard
        )
        return

    if text in ("📚 الفروض والاختبارات", "🎓 شهادة التعليم المتوسط BEM", "🎓 شهادة البكالوريا BAC"):
        context.user_data["education_type"] = text
        if text == "📚 الفروض والاختبارات":
            context.user_data["mode"] = "education_level"
            keyboard = ReplyKeyboardMarkup(
                [
                    ["🏫 ابتدائي", "📘 متوسط"],
                    ["📗 ثانوي"],
                    ["🔙 القائمة الرئيسية"]
                ],
                resize_keyboard=True
            )
            await message.reply_text(
                "🎓 اختر الطور الدراسي:",
                reply_markup=keyboard
            )
        else:
            context.user_data["mode"] = "education_subject"
            level = "الرابعة متوسط (BEM)" if "BEM" in text else "الثالثة ثانوي (BAC)"
            context.user_data["education_level"] = level
            await message.reply_text(
                f"📚 اخترت {level}.\\nاكتب المادة والسنة أو الفصل المطلوب."
            )
        return

    if context.user_data.get("mode") == "education_level":
        levels = {
            "🏫 ابتدائي": "ابتدائي",
            "📘 متوسط": "متوسط",
            "📗 ثانوي": "ثانوي"
        }
        if text in levels:
            context.user_data["education_level"] = levels[text]
            context.user_data["mode"] = "education_subject"
            await message.reply_text(
                f"✅ الطور: {levels[text]}\\n"
                "اكتب المادة والسنة الدراسية والفصل (مثال: رياضيات السنة الرابعة متوسط الفصل الثاني)."
            )
        else:
            await message.reply_text("اختر طوراً من الأزرار.")
        return

    if context.user_data.get("mode") == "education_subject":
        level = context.user_data.get("education_level", "")
        category = context.user_data.get("education_type", "الفروض والاختبارات")
        query = f"{category} {level} {text}"
        await message.reply_text(
            "🔎 جاري البحث عن ملفات PDF...\\n"
            "سأرسل الملفات هنا مباشرة إذا توفرت."
        )
        try:
            files = await asyncio.to_thread(search_education_pdfs, query, 3)
            if not files:
                await message.reply_text(
                    "لم أعثر حالياً على ملف PDF مباشر مناسب لهذا الطلب.\\n"
                    "جرّب تغيير المادة أو السنة أو الفصل."
                )
            else:
                for title, pdf_data in files:
                    await message.reply_document(
                        document=BytesIO(pdf_data),
                        filename=(title[:70] + ".pdf"),
                        caption=f"📚 {title}\\n📥 ملف PDF مباشر"
                    )
        except Exception as error:
            logging.exception("Education PDF search failed")
            await message.reply_text(
                f"تعذر جلب ملفات PDF حالياً: {str(error)[:250]}"
            )
        context.user_data.clear()
        return

    if text == "🧠 حل التمارين بالذكاء الاصطناعي":
        context.user_data["mode"] = "education_solve"
        await message.reply_text(
            "أرسل نص التمرين، وسأساعدك في الحل خطوة بخطوة."
        )
        return

    if context.user_data.get("mode") == "education_search":
        category = context.user_data.get("education_type", "الفروض والاختبارات")
        query = f"site:dzexams.com {category} {text}"
        await message.reply_text("🔎 أبحث عن الدروس والمواضيع...")
        try:
            result = await asyncio.to_thread(web_search, query)
            await message.reply_text(result[:4000], disable_web_page_preview=True)
        except Exception as error:
            await message.reply_text(f"تعذر البحث: {str(error)[:300]}")
        context.user_data.clear()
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

    # Web search
    if context.user_data.get("mode") == "search":
        await message.reply_text("🔎 أبحث في الإنترنت...")

        try:
            result = await asyncio.to_thread(web_search, text)
            await message.reply_text(
                result,
                disable_web_page_preview=True
            )

        except Exception as error:
            await message.reply_text(
                f"تعذر البحث: {str(error)[:400]}"
            )

        context.user_data.clear()
        return

    # PDF question
    if context.user_data.get("mode") == "pdf":
        pdf_text = context.user_data.get("pdf_text", "")

        await message.reply_text("📄 جاري قراءة الملف والإجابة...")

        try:
            answer = await asyncio.to_thread(
                ask_ai,
                f"اعتمد على محتوى الملف التالي للإجابة:\n\n"
                f"{pdf_text}\n\nالسؤال: {text}"
            )

            await message.reply_text(answer[:4000])

        except Exception as error:
            await message.reply_text(
                f"حدث خطأ: {str(error)[:400]}"
            )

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

    # Search selection
    if text == "🌐 البحث الحقيقي في الإنترنت":
        context.user_data["mode"] = "search"
        await message.reply_text("اكتب ما تريد البحث عنه 🔎")
        return

    # PDF selection
    if text == "📄 ملفات PDF":
        context.user_data["mode"] = "pdf_upload"
        await message.reply_text("أرسل ملف PDF ثم اكتب سؤالك عنه.")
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

    if not document:
        return

    filename = (document.file_name or "").lower()

    # PDF upload
    if (
        filename.endswith(".pdf")
        and context.user_data.get("mode") == "pdf_upload"
    ):
        if document.file_size and document.file_size > 15 * 1024 * 1024:
            await update.message.reply_text("حجم ملف PDF كبير جداً.")
            return

        await update.message.reply_text("📄 جاري قراءة الملف...")

        try:
            telegram_file = await document.get_file()
            buffer = BytesIO()
            await telegram_file.download_to_memory(out=buffer)

            pdf_text = await asyncio.to_thread(
                read_pdf, buffer.getvalue()
            )

            if not pdf_text:
                await update.message.reply_text(
                    "لم أستطع استخراج النص. ربما الملف ممسوح ضوئياً كصور."
                )
                return

            context.user_data["pdf_text"] = pdf_text
            context.user_data["mode"] = "pdf"

            await update.message.reply_text(
                "✅ تمت قراءة الملف.\nالآن اكتب سؤالك عنه."
            )

        except Exception as error:
            await update.message.reply_text(
                f"تعذر قراءة PDF: {str(error)[:400]}"
            )

        return

    # Image upload for editing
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

    await update.message.reply_text("هذا الملف غير مدعوم.")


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
