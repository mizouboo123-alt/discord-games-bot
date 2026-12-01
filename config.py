"""إعدادات البوت — تُقرأ من ملف .env مع قيم افتراضية آمنة."""

from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()


def _int(name: str, default: int) -> int:
    """يقرأ عدداً صحيحاً من متغيرات البيئة ويتجاهل القيم غير الصالحة."""
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.replace("_", "").replace(",", "").strip())
    except ValueError:
        return default


# ------------------------------------------------------------------ البوت
TOKEN: str = os.getenv("DISCORD_TOKEN", "").strip()
GUILD_ID: int | None = _int("GUILD_ID", 0) or None
DB_PATH: str = os.getenv("DB_PATH", "bot.db").strip() or "bot.db"

# ------------------------------------------------------------- الاقتصاد
STARTING_BALANCE: int = _int("STARTING_BALANCE", 1000)
DAILY_AMOUNT: int = _int("DAILY_AMOUNT", 500)
DAILY_COOLDOWN: int = _int("DAILY_COOLDOWN", 24 * 60 * 60)  # بالثواني
MIN_BET: int = _int("MIN_BET", 10)
MAX_BET: int = _int("MAX_BET", 100_000)
CURRENCY: str = os.getenv("CURRENCY", "🪙").strip() or "🪙"

# ---------------------------------------------------------------- الصوت
def _id_list(name: str) -> tuple[int, ...]:
    """يقرأ قائمة IDs مفصولة بفواصل من متغيرات البيئة."""
    raw = os.getenv(name, "")
    ids: list[int] = []
    for part in raw.replace(";", ",").split(","):
        part = part.strip()
        if part.isdigit():
            value = int(part)
            if value not in ids:
                ids.append(value)
    return tuple(ids)


# قنوات صوتية باش البوت يبقى فيها ديما (اختياري).
# يمكن وضع أكثر من قناة (فكل سيرفر) مفصولة بفواصل، مثال:
# VOICE_CHANNEL_ID=123456789,987654321
VOICE_CHANNEL_IDS: tuple[int, ...] = _id_list("VOICE_CHANNEL_IDS") or _id_list(
    "VOICE_CHANNEL_ID"
)
VOICE_CHANNEL_ID: int | None = VOICE_CHANNEL_IDS[0] if VOICE_CHANNEL_IDS else None
