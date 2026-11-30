"""أدوات مشتركة: تنسيق العملة وأرقام الرهانات."""

from __future__ import annotations

import config

# مستخدم للتحويل بين الأرقام العربية والإنجليزية (٢٥ ← 25)
ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")

# ألوان الواجهة
COLOR_WIN = 0x2ECC71
COLOR_LOSE = 0xE74C3C
COLOR_INFO = 0xF1C40F
COLOR_DARK = 0x2C3E50


def coins(amount: int) -> str:
    """تنسيق المبلغ مع العملة، مثال: ``1,500 🪙``."""
    return f"{int(amount):,} {config.CURRENCY}"


def parse_amount(raw: str, balance: int) -> int | None:
    """يحوّل نص الرهان إلى رقم.

    يقبل: ``100``، ``1,000``، ``1.5k``، ``2m``، ``all``، ``half``
    والأرقام العربية. يرجّع ``None`` إذا كان النص غير صالح.
    """
    if raw is None:
        return None

    text = str(raw).strip().lower().translate(ARABIC_DIGITS)
    if not text:
        return None

    if text in {"all", "كل", "الكل", "tout"}:
        return balance
    if text in {"half", "نص", "النص", "نصف"}:
        return balance // 2

    text = text.replace(",", "").replace("_", "").replace(" ", "")

    multiplier = 1
    if text.endswith("k"):
        multiplier, text = 1_000, text[:-1]
    elif text.endswith("m"):
        multiplier, text = 1_000_000, text[:-1]

    try:
        value = int(float(text) * multiplier)
    except (TypeError, ValueError):
        return None

    return value if value > 0 else None
