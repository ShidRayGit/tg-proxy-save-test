import os
import re
import asyncio
from pathlib import Path
from datetime import datetime

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, FSInputFile
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is not set. Put it in .env")

# ----------------------------
# Storage (simple local file)
# ----------------------------
DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)
PROXIES_FILE = DATA_DIR / "proxies.txt"

# ----------------------------
# Proxy link patterns
# ----------------------------
# 1) tg://proxy?server=...&port=...&secret=...
# 2) https://t.me/proxy?server=...&port=...&secret=...
# 3) https://telegram.me/proxy?server=...&port=...&secret=...
PROXY_REGEX = re.compile(
    r"(tg:\/\/proxy\?[^\s]+|https?:\/\/(?:t\.me|telegram\.me)\/proxy\?[^\s]+)",
    re.IGNORECASE
)

def normalize_proxy_link(link: str) -> str:
    # Remove common trailing punctuation that sticks to links
    return link.strip().rstrip(").,؛،!؟]}>\"'")

def extract_proxies_from_text(text: str) -> list[str]:
    if not text:
        return []
    found = PROXY_REGEX.findall(text)
    return [normalize_proxy_link(x) for x in found if x]

def extract_proxies_from_entities(message: Message) -> list[str]:
    """
    Extract URLs from Telegram entities, including:
    - text_link: hyperlink with hidden URL
    - url: visible URL in message text/caption
    """
    links = []

    entities = []
    if message.entities:
        entities.extend(message.entities)
    if message.caption_entities:
        entities.extend(message.caption_entities)

    # Base text that entities refer to
    base_text = message.text or message.caption or ""

    for ent in entities:
        # Hyperlink: URL is stored in ent.url
        if ent.type == "text_link" and getattr(ent, "url", None):
            links.append(ent.url)

        # Plain URL: slice from message text using offset/length
        elif ent.type == "url":
            try:
                links.append(base_text[ent.offset : ent.offset + ent.length])
            except Exception:
                pass

    proxies = []
    for link in links:
        proxies.extend(extract_proxies_from_text(link))

    return proxies

def load_proxies() -> set[str]:
    if not PROXIES_FILE.exists():
        return set()
    return set(
        line.strip()
        for line in PROXIES_FILE.read_text(encoding="utf-8").splitlines()
        if line.strip()
    )

def save_proxies(all_proxies: set[str]) -> None:
    sorted_list = sorted(all_proxies)
    PROXIES_FILE.write_text(
        "\n".join(sorted_list) + ("\n" if sorted_list else ""),
        encoding="utf-8"
    )

# ----------------------------
# Bot setup
# ----------------------------
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

@dp.message(Command("start"))
async def start(m: Message):
    await m.answer(
        "سلام!\n"
        "هر چیزی بفرستی، لینک‌های پروکسی تلگرام داخلش رو استخراج و ذخیره می‌کنم (حتی هایپرلینک).\n"
        "با دستور /prox فایل لیست همه پروکسی‌ها رو می‌فرستم."
    )

@dp.message(Command("prox"))
async def send_proxy_file(m: Message):
    proxies = load_proxies()
    if not proxies:
        await m.answer("فعلاً هیچ پروکسی‌ای ذخیره نشده.")
        return

    export_name = f"telegram_proxies_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    export_path = DATA_DIR / export_name
    export_path.write_text("\n".join(sorted(proxies)) + "\n", encoding="utf-8")

    await m.answer_document(
        FSInputFile(export_path),
        caption=f"{len(proxies)} پروکسی ذخیره شده."
    )

    # Optional cleanup of export file
    try:
        export_path.unlink()
    except OSError:
        pass

@dp.message(F.text | F.caption)
async def handle_any_text(m: Message):
    collected: list[str] = []

    # 1) Extract from raw text/caption
    text_parts = []
    if m.text:
        text_parts.append(m.text)
    if m.caption:
        text_parts.append(m.caption)
    collected.extend(extract_proxies_from_text("\n".join(text_parts)))

    # 2) Extract from entities/hyperlinks
    collected.extend(extract_proxies_from_entities(m))

    # Normalize and deduplicate within this message
    collected = [normalize_proxy_link(x) for x in collected if x]
    collected = list(dict.fromkeys(collected))  # keep order, remove duplicates

    if not collected:
        return

    existing = load_proxies()
    before = len(existing)

    existing.update(collected)
    after = len(existing)

    if after > before:
        save_proxies(existing)
        await m.answer(f"✅ {after - before} پروکسی جدید ذخیره شد. (کل: {after})")
    else:
        await m.answer("ℹ️ همه‌ی پروکسی‌های این پیام از قبل ذخیره شده بودن.")

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())