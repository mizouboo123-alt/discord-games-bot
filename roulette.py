"""منطق لعبة الروليت الأوروبية (37 خانة: من 0 إلى 36).

نسب الدفع (مضاعف المبلغ الإجمالي المعاد):
    لون / زوجي / فردي / صغير / كبير  →  x2
    ثلث / عمود                       →  x3
    رقم واحد / الصفر                 →  x36
"""

from __future__ import annotations

from utils import ARABIC_DIGITS

RED_NUMBERS: frozenset[int] = frozenset(
    {1, 3, 5, 7, 9, 12, 14, 16, 18, 19, 21, 23, 25, 27, 30, 32, 34, 36}
)
BLACK_NUMBERS: frozenset[int] = frozenset(range(1, 37)) - RED_NUMBERS

# مفاتيح الأعمدة: العمود الأول = 1،4،7... (الباقي 1)
_COLUMN_MOD = {"col1": 1, "col2": 2, "col3": 0}

_COLOR_EMOJI = {"green": "🟢", "red": "🔴", "black": "⚫"}


def wheel_color(number: int) -> str:
    """لون الخانة: green / red / black."""
    if number == 0:
        return "green"
    return "red" if number in RED_NUMBERS else "black"


def number_emoji(number: int) -> str:
    return _COLOR_EMOJI[wheel_color(number)]


# ------------------------------------------------------------ تسميات الأزرار
CHOICE_LABELS: dict[str, str] = {
    "red": "🔴 أحمر — x2",
    "black": "⚫ أسود — x2",
    "green": "🟢 الصفر (0) — x36",
    "even": "زوجي — x2",
    "odd": "فردي — x2",
    "low": "صغير (1-18) — x2",
    "high": "كبير (19-36) — x2",
    "dozen1": "الثلث الأول (1-12) — x3",
    "dozen2": "الثلث الثاني (13-24) — x3",
    "dozen3": "الثلث الثالث (25-36) — x3",
    "col1": "العمود الأول (1،4،7...) — x3",
    "col2": "العمود الثاني (2،5،8...) — x3",
    "col3": "العمود الثالث (3،6،9...) — x3",
}
for _n in range(37):
    CHOICE_LABELS[str(_n)] = f"الرقم {_n} {number_emoji(_n)} — x36"

# ---------------------------------------------------- مرادفات الرهانات
ALIASES: dict[str, str] = {
    # الألوان
    "red": "red", "احمر": "red", "أحمر": "red", "حمر": "red", "حمراء": "red", "rouge": "red",
    "black": "black", "اسود": "black", "أسود": "black", "سود": "black", "سوداء": "black",
    "green": "green", "اخضر": "green", "أخضر": "green", "خضر": "green", "zero": "green", "صفر": "green",
    # الزوجي / الفردي
    "even": "even", "زوجي": "even", "زوج": "even",
    "odd": "odd", "فردي": "odd", "فرد": "odd",
    # المدى
    "low": "low", "صغير": "low", "1-18": "low",
    "high": "high", "كبير": "high", "19-36": "high",
    # الثلث
    "dozen1": "dozen1", "d1": "dozen1", "1st": "dozen1", "الاول": "dozen1", "الأول": "dozen1",
    "dozen2": "dozen2", "d2": "dozen2", "2nd": "dozen2", "الثاني": "dozen2",
    "dozen3": "dozen3", "d3": "dozen3", "3rd": "dozen3", "الثالث": "dozen3",
    # العمود
    "col1": "col1", "c1": "col1", "عمود1": "col1",
    "col2": "col2", "c2": "col2", "عمود2": "col2",
    "col3": "col3", "c3": "col3", "عمود3": "col3",
}


def normalize_choice(raw: str) -> str | None:
    """يحوّل رهان المستخدم إلى مفتاح معروف، أو ``None``."""
    key = str(raw).strip().lower().translate(ARABIC_DIGITS)
    if key in ALIASES:
        return ALIASES[key]
    if key.isdigit():
        number = int(key)
        if 0 <= number <= 36:
            return str(number)
    return None


def evaluate_bet(choice: str, number: int) -> tuple[bool, int]:
    """يقيّم الرهان على الرقم الناتج.

    يرجّع ``(فاز؟, مضاعف الدفع الإجمالي)``.
    """
    color = wheel_color(number)

    if choice in ("red", "black", "green"):
        if choice == "green":
            return number == 0, 36
        return color == choice, 2

    if choice == "even":
        return number != 0 and number % 2 == 0, 2
    if choice == "odd":
        return number % 2 == 1, 2
    if choice == "low":
        return 1 <= number <= 18, 2
    if choice == "high":
        return 19 <= number <= 36, 2

    if choice in ("dozen1", "dozen2", "dozen3"):
        index = int(choice[-1])
        start = (index - 1) * 12 + 1
        return start <= number <= index * 12, 3

    if choice in _COLUMN_MOD:
        return number != 0 and number % 3 == _COLUMN_MOD[choice], 3

    # رهان على رقم واحد
    return number == int(choice), 36
