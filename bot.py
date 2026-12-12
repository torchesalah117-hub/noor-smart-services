
import os
import asyncio
import logging
import base64
import json
import re
import uuid
import shutil
import tempfile
import urllib.request
from html.parser import HTMLParser
from urllib.parse import urlparse, urljoin, unquote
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
    "🏫 التعليم الابتدائي",
    "🏫 التعليم المتوسط",
    "🏫 التعليم الثانوي",
    "🔙 القائمة الرئيسية",
    "🎓 مواضيع وحلول البيام",
    "🎓 مواضيع وحلول البكالوريا"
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



# =============== EDUCATION PLATFORM ===============

DZEXAMS_BASE = "https://www.dzexams.com/ar"

EDU_LEVELS = {
    "🏫 التعليم الابتدائي": [
        ("1 ابتدائي", "1ap"),
        ("2 ابتدائي", "2ap"),
        ("3 ابتدائي", "3ap"),
        ("4 ابتدائي", "4ap"),
        ("5 ابتدائي", "5ap"),
    ],
    "🏫 التعليم المتوسط": [
        ("1 متوسط", "1am"),
        ("2 متوسط", "2am"),
        ("3 متوسط", "3am"),
        ("4 متوسط", "4am"),
    ],
    "🏫 التعليم الثانوي": [
        ("1 ثانوي", "1as"),
        ("2 ثانوي", "2as"),
        ("3 ثانوي", "3as"),
    ],
}

EDU_SUBJECTS = {
    "primary": [
        ("📐 الرياضيات", "mathematiques"),
        ("📖 اللغة العربية", "arabe"),
        ("🇫🇷 اللغة الفرنسية", "francais"),
        ("🇬🇧 اللغة الإنجليزية", "anglais"),
        ("🕌 التربية الإسلامية", "education-islamique"),
        ("🏛️ التربية المدنية", "education-civique"),
        ("🔬 التربية العلمية والتكنولوجية", "education-scientifique"),
        ("🎨 التربية الفنية", "education-artistique"),
        ("🎵 التربية الموسيقية", "education-musicale"),
        ("🗣️ اللغة الأمازيغية", "tamazight"),
    ],
    "middle": [
        ("📐 الرياضيات", "mathematiques"),
        ("📖 اللغة العربية", "arabe"),
        ("🇫🇷 اللغة الفرنسية", "francais"),
        ("🇬🇧 اللغة الإنجليزية", "anglais"),
        ("🗺️ التاريخ والجغرافيا", "histoire-geographie"),
        ("⚛️ العلوم الفيزيائية", "physique"),
        ("🧬 علوم الطبيعة والحياة", "sciences"),
        ("🕌 التربية الإسلامية", "education-islamique"),
        ("🏛️ التربية المدنية", "education-civique"),
        ("🗣️ اللغة الأمازيغية", "tamazight"),
        ("💻 الإعلام الآلي", "informatique"),
        ("🎨 التربية الفنية", "education-artistique"),
        ("🎵 التربية الموسيقية", "education-musicale"),
    ],
    "secondary": [
        ("📐 الرياضيات", "mathematiques"),
        ("📖 اللغة العربية", "arabe"),
        ("🇫🇷 اللغة الفرنسية", "francais"),
        ("🇬🇧 اللغة الإنجليزية", "anglais"),
        ("🗺️ التاريخ والجغرافيا", "histoire-geographie"),
        ("⚛️ العلوم الفيزيائية", "physique"),
        ("🧬 علوم الطبيعة والحياة", "sciences"),
        ("🕌 العلوم الإسلامية", "education-islamique"),
        ("🗣️ اللغة الأمازيغية", "tamazight"),
        ("💻 الإعلام الآلي", "informatique"),
        ("📊 الاقتصاد والمناجمنت", "economie"),
        ("🧾 التسيير المحاسبي والمالي", "gestion-comptable"),
        ("⚖️ القانون", "droit"),
        ("🏗️ الهندسة المدنية", "genie-civil"),
        ("⚙️ الهندسة الميكانيكية", "genie-mecanique"),
        ("🔌 الهندسة الكهربائية", "genie-electrique"),
        ("🧪 هندسة الطرائق", "genie-procedes"),
        ("🇩🇪 اللغة الألمانية", "allemand"),
        ("🇪🇸 اللغة الإسبانية", "espagnol"),
        ("🇮🇹 اللغة الإيطالية", "italien"),
        ("📚 الفلسفة", "philosophie"),
        ("🎨 التربية الفنية", "education-artistique"),
    ],
}


def education_keyboard(rows):
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


def education_level_group(level_name):
    if "الابتدائي" in level_name:
        return "primary"
    if "المتوسط" in level_name:
        return "middle"
    return "secondary"


def education_resource_url(grade_code, subject_code, term_code, resource_code):
    subject_url = f"{DZEXAMS_BASE}/{grade_code}/{subject_code}"
    if resource_code == "cours":
        return f"{subject_url}/cours"
    if resource_code == "all":
        return subject_url
    if grade_code.endswith("as"):
        return f"{subject_url}/category/{resource_code}{term_code}"
    return f"{subject_url}/{resource_code}{term_code}"

# PDFs are fetched on demand from the selected DzExams resource page.
# Existing local files remain a fast fallback for resources already bundled.
EDUCATION_PDF_DIR = Path("documents")
EDUCATION_PDF_OVERRIDES = {
    ("4am", "mathematiques", "e", "1"): "dzexams-4am-mathematiques.pdf",
}
MAX_EDUCATION_PDF_BYTES = 25 * 1024 * 1024
EDUCATION_ALLOWED_HOSTS = {
    "dzexams.com", "www.dzexams.com", "uploads.dzexams.com"
}


class DzExamsLinkParser(HTMLParser):
    """Collect URLs from links, data attributes, inline handlers and scripts."""
    URL_RE = re.compile(
        r"""(?:(?:https?:)?//|/)[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]+""",
        re.I
    )

    def __init__(self):
        super().__init__()
        self.links = []

    def _collect(self, value):
        if not value:
            return
        value = unquote(str(value).replace("\\/", "/").replace("&amp;", "&"))
        value = value.strip()
        if value.startswith(("https://", "http://", "//", "/")):
            self.links.append(value)
        self.links.extend(self.URL_RE.findall(value))

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            key = (key or "").lower()
            if key in ("href", "src", "data", "action", "formaction", "onclick") or key.startswith("data-"):
                self._collect(value)

    def handle_data(self, data):
        self._collect(data)


def _fetch_page(url):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/122.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/pdf,*/*",
            "Accept-Language": "ar,en-US;q=0.8,en;q=0.6",
            "Referer": "https://www.dzexams.com/",
        }
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        final_url = response.geturl()
        data = response.read(6 * 1024 * 1024)
        content_type = response.headers.get("Content-Type", "").lower()
    logging.info(
        "DzExams page fetched: requested=%s final=%s type=%s bytes=%s",
        url, final_url, content_type, len(data)
    )
    return final_url, data, content_type


def _is_allowed_education_url(url):
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    return parsed.scheme == "https" and (
        host in EDUCATION_ALLOWED_HOSTS or host.endswith(".dzexams.com")
    )


def _page_links(url, html_bytes):
    parser = DzExamsLinkParser()
    parser.feed(html_bytes.decode("utf-8", errors="replace"))
    found = []
    for raw in parser.links:
        raw = raw.strip().strip(chr(34) + chr(39))
        if not raw or raw.startswith(("javascript:", "mailto:", "tel:", "#")):
            continue
        candidate = urljoin(url, raw.replace("&amp;", "&"))
        parsed = urlparse(candidate)
        if parsed.scheme not in ("http", "https"):
            continue
        if _is_allowed_education_url(candidate) and candidate not in found:
            found.append(candidate)
    logging.info("DzExams links extracted: page=%s count=%d", url, len(found))
    return found


def _pdf_candidates(page_url, html_bytes):
    links = _page_links(page_url, html_bytes)
    candidates = []
    for link in links:
        path = unquote(urlparse(link).path).lower()
        query = urlparse(link).query.lower()
        if (
            path.endswith(".pdf") or ".pdf/" in path
            or "download" in path or "download" in query
            or "attachment" in query or "file=" in query
        ) and link not in candidates:
            candidates.append(link)

    text = html_bytes.decode("utf-8", errors="replace")
    text = text.replace("\\/", "/").replace("\\u0026", "&").replace("&amp;", "&")
    patterns = (
        r"""(?:(?:https?:)?//|/)[^\s"'<>\\]+?\.pdf(?:\?[^\s"'<>]*)?""",
        r"""(?:file|url|pdf|download|document)\s*[:=]\s*['"]([^'"]+)['"]""",
    )
    for pattern in patterns:
        for raw in re.findall(pattern, text, re.I):
            link = urljoin(page_url, raw.strip())
            if _is_allowed_education_url(link) and link not in candidates:
                candidates.append(link)

    logging.info(
        "DzExams PDF candidates: page=%s links=%d pdf_candidates=%d",
        page_url, len(links), len(candidates)
    )
    return candidates, links

def _download_pdf(url, target_dir):
    if not _is_allowed_education_url(url):
        return None
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; NoorEducationBot/1.0)"}
    )
    try:
        with urllib.request.urlopen(request, timeout=35) as response:
            final_url = response.geturl()
            if not _is_allowed_education_url(final_url):
                return None
            content_type = response.headers.get("Content-Type", "").lower()
            data = response.read(MAX_EDUCATION_PDF_BYTES + 1)
        if len(data) < 5 or len(data) > MAX_EDUCATION_PDF_BYTES:
            return None
        if not data.startswith(b"%PDF-"):
            return None
        filename = Path(unquote(urlparse(final_url).path)).name or "document.pdf"
        filename = re.sub(r"[^A-Za-z0-9._-]+", "_", filename)
        if not filename.lower().endswith(".pdf"):
            filename += ".pdf"
        output = Path(target_dir) / filename
        output.write_bytes(data)
        return output
    except Exception:
        logging.exception("DzExams PDF download failed: %s", url)
        return None


def fetch_education_links(category_url, limit=20):
    page_url, page_data, content_type = _fetch_page(category_url)
    if "pdf" in content_type and page_data.startswith(b"%PDF-"):
        return [page_url]
    links = _page_links(page_url, page_data)
    category_path = urlparse(page_url).path.rstrip("/")
    parts = [p for p in category_path.split("/") if p]
    subject_prefix = "/" + "/".join(parts[:3]) if len(parts) >= 3 else category_path
    detail_pages = []
    for link in links:
        parsed = urlparse(link)
        path = unquote(parsed.path).rstrip("/")
        low_path = path.lower()
        if link == page_url or path == category_path or not _is_allowed_education_url(link):
            continue
        if low_path.endswith((".jpg", ".jpeg", ".png", ".webp", ".gif", ".css", ".js")):
            continue
        if (path.startswith(category_path + "/") or path.startswith(subject_prefix + "/")
            or "/ar/sujets/" in low_path or "/ar/sujet/" in low_path
            or any(token in low_path for token in ("/exam/", "/document/", "/model/"))):
            if link not in detail_pages:
                detail_pages.append(link)
    return detail_pages[:limit] or [page_url]

def fetch_education_pdf(category_url):
    """Discover and download a PDF from a DzExams category or its model pages."""
    temp_dir = tempfile.mkdtemp(prefix="dzexams_pdf_")
    try:
        page_url, page_data, content_type = _fetch_page(category_url)
        if "pdf" in content_type and page_data.startswith(b"%PDF-"):
            direct = Path(temp_dir) / "resource.pdf"
            direct.write_bytes(page_data)
            return temp_dir, direct
        direct_candidates, links = _pdf_candidates(page_url, page_data)
        logging.info(
            "DzExams category scan: url=%s links=%d direct_pdfs=%d",
            page_url, len(links), len(direct_candidates)
        )

        for pdf_url in direct_candidates[:30]:
            path = _download_pdf(pdf_url, temp_dir)
            if path:
                logging.info("DzExams PDF downloaded from category: %s", pdf_url)
                return temp_dir, path

        parsed_category = urlparse(page_url)
        category_parts = [p for p in parsed_category.path.rstrip("/").split("/") if p]
        subject_prefix = "/" + "/".join(category_parts[:3]) if len(category_parts) >= 3 else parsed_category.path.rstrip("/")
        detail_pages = []
        for link in links:
            parsed = urlparse(link)
            path = parsed.path.rstrip("/")
            low_path = path.lower()
            if link == page_url or path == parsed_category.path.rstrip("/"):
                continue
            if not _is_allowed_education_url(link):
                continue
            # DzExams stores individual exam/model pages under /ar/sujets/<id>.
            # These pages are not nested under the selected subject/category URL.
            if not (
                path.startswith(parsed_category.path.rstrip("/") + "/")
                or path.startswith(subject_prefix + "/")
                or "/ar/sujets/" in low_path
                or "/ar/sujet/" in low_path
                or any(token in low_path for token in ("/exam/", "/document/", "/model/"))
            ):
                continue
            if low_path.endswith((".jpg", ".jpeg", ".png", ".webp", ".gif", ".css", ".js")):
                continue
            if link not in detail_pages:
                detail_pages.append(link)

        logging.info("DzExams model/detail pages discovered: %d", len(detail_pages))
        for detail_url in detail_pages[:60]:
            try:
                detail_final, detail_data, detail_type = _fetch_page(detail_url)
                if "pdf" in detail_type and detail_data.startswith(b"%PDF-"):
                    direct = Path(temp_dir) / "resource.pdf"
                    direct.write_bytes(detail_data)
                    return temp_dir, direct
                pdfs, _ = _pdf_candidates(detail_final, detail_data)
                for pdf_url in pdfs[:15]:
                    path = _download_pdf(pdf_url, temp_dir)
                    if path:
                        logging.info("DzExams PDF downloaded from detail: %s", pdf_url)
                        return temp_dir, path
            except Exception:
                logging.exception("Skipping DzExams detail page: %s", detail_url)

        logging.warning(
            "No downloadable PDF found: category=%s discovered_links=%d detail_pages=%d",
            category_url, len(links), len(detail_pages)
        )
        shutil.rmtree(temp_dir, ignore_errors=True)
        return None, None
    except Exception:
        logging.exception("Could not inspect DzExams category: %s", category_url)
        shutil.rmtree(temp_dir, ignore_errors=True)
        return None, None

def find_education_pdf(grade_code, subject_code, resource_code, term_code):
    filename = EDUCATION_PDF_OVERRIDES.get(
        (grade_code, subject_code, resource_code, term_code)
    )
    if not filename:
        filename = f"{grade_code}-{subject_code}-{resource_code}{term_code}.pdf"
    path = EDUCATION_PDF_DIR / filename
    return path if path.is_file() else None


async def send_education_pdf(message, pdf_path, grade, subject, term, resource):
    caption = (
        "📄 ملف تعليمي جاهز للتحميل\n\n"
        f"🏫 السنة: {grade}\n"
        f"📘 المادة: {subject}\n"
        f"🗓️ الفصل: {term}\n"
        f"📂 المحتوى: {resource}"
    )
    with pdf_path.open("rb") as pdf_file:
        await message.reply_document(
            document=pdf_file,
            filename=pdf_path.name,
            caption=caption
        )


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
        await message.reply_text(
            "🎓 منصة التعليم والدراسة\n\n"
            "اختر الخدمة التي تحتاجها:",
            reply_markup=education_keyboard([
                ["🧠 حل التمارين بالذكاء الاصطناعي"],
                ["📚 المكتبة التعليمية"],
                ["🔙 القائمة الرئيسية"]
            ])
        )
        return

    if text == "📚 المكتبة التعليمية":
        context.user_data.clear()
        context.user_data["edu_step"] = "level"
        await message.reply_text(
            "🏫 اختر الطور الدراسي:",
            reply_markup=education_keyboard([
                ["🏫 التعليم الابتدائي"],
                ["🏫 التعليم المتوسط"],
                ["🏫 التعليم الثانوي"],
                ["🔙 القائمة الرئيسية"]
            ])
        )
        return

    if text in EDU_LEVELS:
        context.user_data.clear()
        context.user_data["edu_step"] = "grade"
        context.user_data["edu_level"] = text
        rows = [[name] for name, code in EDU_LEVELS[text]]
        if text == "🏫 التعليم المتوسط":
            rows.append(["🎓 مواضيع وحلول البيام"])
        elif text == "🏫 التعليم الثانوي":
            rows.append(["🎓 مواضيع وحلول البكالوريا"])
        rows.append(["⬅️ رجوع"])
        await message.reply_text(
            f"{text}\n\nاختر السنة الدراسية:",
            reply_markup=education_keyboard(rows)
        )
        return

    if text == "⬅️ رجوع" and context.user_data.get("edu_step") == "grade":
        context.user_data.clear()
        context.user_data["edu_step"] = "level"
        await message.reply_text(
            "🏫 اختر الطور الدراسي:",
            reply_markup=education_keyboard([
                ["🏫 التعليم الابتدائي"],
                ["🏫 التعليم المتوسط"],
                ["🏫 التعليم الثانوي"],
                ["🔙 القائمة الرئيسية"]
            ])
        )
        return

    if text == "🎓 مواضيع وحلول البيام":
        await message.reply_text(
            "🎓 مواضيع شهادة التعليم المتوسط مع التصحيح النموذجي لجميع المواد:",
            disable_web_page_preview=True
        )
        await message.reply_text(
            f"{DZEXAMS_BASE}/bem",
            disable_web_page_preview=True
        )
        return

    if text == "🎓 مواضيع وحلول البكالوريا":
        await message.reply_text(
            "🎓 مواضيع شهادة البكالوريا مع التصحيح النموذجي لجميع المواد:",            disable_web_page_preview=True
        )
        await message.reply_text(
            f"{DZEXAMS_BASE}/bac",
            disable_web_page_preview=True
        )
        return

    selected_grades = {
        name: (level, code)
        for level, grades in EDU_LEVELS.items()
        for name, code in grades
    }
    if text in selected_grades and context.user_data.get("edu_step") == "grade":
        level, grade_code = selected_grades[text]
        context.user_data["edu_grade"] = text
        context.user_data["edu_grade_code"] = grade_code
        context.user_data["edu_step"] = "subject"
        group = education_level_group(level)
        rows = [[name] for name, code in EDU_SUBJECTS[group]]
        rows.append(["⬅️ رجوع"])
        await message.reply_text(
            f"📚 السنة: {text}\n\nاختر المادة:",
            reply_markup=education_keyboard(rows)
        )
        return

    if text == "⬅️ رجوع" and context.user_data.get("edu_step") == "subject":
        level = context.user_data.get("edu_level")
        grades = EDU_LEVELS.get(level, [])
        rows = [[name] for name, code in grades]
        rows.append(["⬅️ رجوع"])
        context.user_data["edu_step"] = "grade"
        await message.reply_text(
            "اختر السنة الدراسية:",
            reply_markup=education_keyboard(rows)
        )
        return

    current_group = education_level_group(
        context.user_data.get("edu_level", "")
    ) if context.user_data.get("edu_level") else None
    subject_choices = dict(EDU_SUBJECTS.get(current_group, []))
    if text in subject_choices and context.user_data.get("edu_step") == "subject":
        context.user_data["edu_subject"] = text
        context.user_data["edu_subject_code"] = subject_choices[text]
        context.user_data["edu_step"] = "term"
        await message.reply_text(
            f"📘 المادة: {text}\n\nاختر الفصل الدراسي:",
            reply_markup=education_keyboard([
                ["الفصل الأول"],
                ["الفصل الثاني"],
                ["الفصل الثالث"],
                ["كل الفصول"],
                ["⬅️ رجوع"]
            ])
        )
        return

    if text == "⬅️ رجوع" and context.user_data.get("edu_step") == "term":
        level = context.user_data.get("edu_level", "")
        group = education_level_group(level)
        rows = [[name] for name, code in EDU_SUBJECTS[group]]
        rows.append(["⬅️ رجوع"])
        context.user_data["edu_step"] = "subject"
        await message.reply_text(
            "اختر المادة:",
            reply_markup=education_keyboard(rows)
        )
        return

    term_codes = {
        "الفصل الأول": "1",
        "الفصل الثاني": "2",
        "الفصل الثالث": "3",
        "كل الفصول": "all"
    }
    if text in term_codes and context.user_data.get("edu_step") == "term":
        context.user_data["edu_term"] = text
        context.user_data["edu_term_code"] = term_codes[text]
        context.user_data["edu_step"] = "resource"
        await message.reply_text(
            f"📚 {context.user_data.get('edu_grade')} - "
            f"{context.user_data.get('edu_subject')}\n"
            f"🗓️ {text}\n\nاختر نوع المحتوى:",
            reply_markup=education_keyboard([
                ["📖 دروس وتمارين"],
                ["📝 فروض"],
                ["📄 اختبارات"],
                ["📚 جميع موارد المادة"],
                ["⬅️ رجوع"]
            ])
        )
        return

    if text == "⬅️ رجوع" and context.user_data.get("edu_step") == "resource":
        context.user_data["edu_step"] = "term"
        await message.reply_text(
            "اختر الفصل الدراسي:",
            reply_markup=education_keyboard([
                ["الفصل الأول"],
                ["الفصل الثاني"],
                ["الفصل الثالث"],
                ["كل الفصول"],
                ["⬅️ رجوع"]
            ])
        )
        return

    resource_choices = {
        "📖 دروس وتمارين": "cours",
        "📝 فروض": "d",
        "📄 اختبارات": "e",
        "📚 جميع موارد المادة": "all"
    }
    if text in resource_choices and context.user_data.get("edu_step") == "resource":
        grade_code = context.user_data.get("edu_grade_code")
        subject_code = context.user_data.get("edu_subject_code")
        term_code = context.user_data.get("edu_term_code", "all")
        resource_code = resource_choices[text]

        if resource_code in ("d", "e") and term_code == "all":
            await message.reply_text(
                "اختر فصلاً محدداً للفروض أو الاختبارات.",
                reply_markup=education_keyboard([
                    ["الفصل الأول"],
                    ["الفصل الثاني"],
                    ["الفصل الثالث"],
                    ["⬅️ رجوع"]
                ])
            )
            context.user_data["edu_step"] = "term"
            return

        url = education_resource_url(
            grade_code, subject_code, term_code, resource_code
        )

        await message.reply_text("⏳ أبحث عن ملف PDF في DzExams...")
        temp_dir = None
        try:
            temp_dir, pdf_path = await asyncio.to_thread(
                fetch_education_pdf, url
            )

            # Use a bundled PDF only when the automatic DzExams search finds none.
            if not pdf_path:
                pdf_path = find_education_pdf(
                    grade_code, subject_code, resource_code, term_code
                )

            if pdf_path:
                await send_education_pdf(
                    message,
                    pdf_path,
                    context.user_data.get("edu_grade", ""),
                    context.user_data.get("edu_subject", ""),
                    context.user_data.get("edu_term", ""),
                    text
                )
            else:
                await message.reply_text(
                    "⚠️ لم أجد ملف PDF قابلاً للتنزيل لهذا الاختيار حالياً.\n"
                    "لم أرسل رابطاً بديلاً. جرّب مادة أو فصلاً آخر."
                )

            await message.reply_text(
                "تقدر تختار مادة أو فصلاً آخر من المكتبة التعليمية.",
                reply_markup=education_keyboard([
                    ["📚 المكتبة التعليمية"],
                    ["🔙 القائمة الرئيسية"]
                ])
            )
        except Exception:
            logging.exception("Education PDF workflow failed")
            await message.reply_text(
                "❌ تعذر جلب ملف PDF من DzExams حالياً. حاول مرة أخرى لاحقاً."
            )
        finally:
            if temp_dir:
                shutil.rmtree(temp_dir, ignore_errors=True)
            context.user_data.clear()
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

# =============== BOT ENTRY POINT ===============

def main():
    if not TELEGRAM_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is missing.")

    application = Application.builder().token(TELEGRAM_TOKEN).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("stats", stats_command))
    application.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    application.add_handler(MessageHandler(filters.Document.ALL, handle_document))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    logging.info("Telegram bot is starting; polling for updates.")
    application.run_polling(drop_pending_updates=False)


if __name__ == "__main__":
    main()
