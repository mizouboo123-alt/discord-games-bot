"""ألعاب المراهنة: الروليت، قطعة النقد، النرد، السلوتس."""

from __future__ import annotations

import asyncio
import random

import discord
from discord import app_commands
from discord.ext import commands

import config
import roulette
from utils import ARABIC_DIGITS, COLOR_DARK, COLOR_INFO, COLOR_LOSE, COLOR_WIN, coins, parse_amount

# ------------------------------------------------------------------ السلوتس
SLOT_SYMBOLS = (
    # (الرمز، الوزن، مضاعف ثلاث رمزات متشابهة)
    ("🍒", 30, 5),
    ("🍋", 25, 6),
    ("🍇", 20, 8),
    ("🔔", 12, 12),
    ("⭐", 8, 18),
    ("💎", 4, 30),
    ("7️⃣", 1, 60),
)
_SLOT_FACES = [face for face, _, _ in SLOT_SYMBOLS]
_SLOT_WEIGHTS = [weight for _, weight, _ in SLOT_SYMBOLS]
_SLOT_MULTIPLIER = {face: mult for face, _, mult in SLOT_SYMBOLS}

WHEEL_COLORS = {"red": COLOR_LOSE, "black": COLOR_DARK, "green": COLOR_WIN}


def spin_slots() -> list[str]:
    return random.choices(_SLOT_FACES, weights=_SLOT_WEIGHTS, k=3)


def slots_multiplier(faces: list[str]) -> int:
    if faces[0] == faces[1] == faces[2]:
        return _SLOT_MULTIPLIER[faces[0]]
    if faces[0] == faces[1] or faces[1] == faces[2] or faces[0] == faces[2]:
        return 2
    return 0


# ------------------------------------------------------------ الاقتراحات
async def roulette_choice_autocomplete(
    interaction: discord.Interaction, current: str
) -> list[app_commands.Choice[str]]:
    query = current.strip().lower().translate(ARABIC_DIGITS)
    results: list[app_commands.Choice[str]] = []
    for value, label in roulette.CHOICE_LABELS.items():
        if not query or query in value or query in label.lower():
            results.append(app_commands.Choice(name=label, value=value))
    return results[:25]


class Games(commands.Cog):
    """ألعاب الحظ والمراهنات."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    # ============================================================== أدوات

    async def _charge(self, interaction: discord.Interaction, raw_amount: str) -> int | None:
        """يتحقق من الرهان ويخصمه من الرصيد.

        يرجّع مبلغ الرهان، أو ``None`` بعد إرسال رسالة خطأ للمستخدم.
        """
        balance = await self.bot.db.get_balance(interaction.user.id, config.STARTING_BALANCE)
        bet = parse_amount(raw_amount, balance)

        if bet is None:
            await interaction.followup.send(
                "❌ مبلغ غير صالح. أمثلة: `100`، `1k`، `all`، `half`.", ephemeral=True
            )
            return None
        if bet < config.MIN_BET:
            await interaction.followup.send(
                f"❌ أقل رهان هو **{coins(config.MIN_BET)}**.", ephemeral=True
            )
            return None
        if bet > config.MAX_BET:
            await interaction.followup.send(
                f"❌ أقصى رهان هو **{coins(config.MAX_BET)}**.", ephemeral=True
            )
            return None
        if bet > balance:
            await interaction.followup.send(
                f"❌ رصيدك غير كافٍ. عندك **{coins(balance)}** فقط.", ephemeral=True
            )
            return None

        remaining = await self.bot.db.try_deduct(
            interaction.user.id, bet, config.STARTING_BALANCE
        )
        if remaining is None:
            await interaction.followup.send("❌ رصيدك غير كافٍ.", ephemeral=True)
            return None
        return bet

    async def _settle(self, interaction: discord.Interaction, bet: int, payout: int) -> int:
        """يمنح الأرباح ويسجّل الإحصائيات، ويرجّع الرصيد الجديد."""
        if payout > 0:
            balance = await self.bot.db.add_coins(
                interaction.user.id, payout, config.STARTING_BALANCE
            )
        else:
            balance = await self.bot.db.get_balance(
                interaction.user.id, config.STARTING_BALANCE
            )
        await self.bot.db.record_game(interaction.user.id, bet, payout)
        return balance

    # ============================================================ الروليت
    @app_commands.command(
        name="roulette", description="🎰 روليت أوروبي — راهن على لون، زوجي/فردي، ثلث، عمود أو رقم"
    )
    @app_commands.describe(
        amount="مقدار الرهان (رقم، أو all / half)",
        choice="نوع الرهان (اختار من القائمة أو كتب رقم من 0 إلى 36)",
    )
    @app_commands.autocomplete(choice=roulette_choice_autocomplete)
    @app_commands.checks.cooldown(1, 3.0, key=lambda i: i.user.id)
    async def roulette(self, interaction: discord.Interaction, amount: str, choice: str) -> None:
        await interaction.response.defer()

        pick = roulette.normalize_choice(choice)
        if pick is None:
            await interaction.followup.send(
                "❌ رهان غير معروف.\n"
                "جرّب: `red`، `black`، `green`، `even`، `odd`، `low`، `high`، "
                "`dozen1`، `col2`، أو رقم من `0` إلى `36`.",
                ephemeral=True,
            )
            return

        bet = await self._charge(interaction, amount)
        if bet is None:
            return

        # أنيميشن الدوران
        await interaction.edit_original_response(
            embed=discord.Embed(description="🎡 **الروليت كيدور...**", color=COLOR_INFO)
        )
        for _ in range(2):
            await asyncio.sleep(0.7)
            preview = random.randint(0, 36)
            await interaction.edit_original_response(
                embed=discord.Embed(
                    description=(
                        f"🎡 الروليت كيدور... **{preview}** "
                        f"{roulette.number_emoji(preview)}"
                    ),
                    color=COLOR_INFO,
                )
            )

        number = random.randint(0, 36)
        won, multiplier = roulette.evaluate_bet(pick, number)
        payout = bet * multiplier if won else 0
        balance = await self._settle(interaction, bet, payout)

        embed = discord.Embed(
            title="🎡 الروليت",
            color=WHEEL_COLORS[roulette.wheel_color(number)],
        )
        embed.add_field(
            name="رهانك",
            value=f"{coins(bet)} على **{roulette.CHOICE_LABELS[pick]}**",
            inline=False,
        )
        embed.add_field(
            name="الرقم الناتج",
            value=f"## {number} {roulette.number_emoji(number)}",
            inline=True,
        )
        if won:
            embed.add_field(
                name="النتيجة",
                value=f"🎉 ربحتي **{coins(payout)}**\nصافي: **+{coins(payout - bet)}**",
                inline=True,
            )
        else:
            embed.add_field(
                name="النتيجة",
                value=f"😢 خسرتي **{coins(bet)}**",
                inline=True,
            )
        embed.add_field(name="رصيدك", value=f"**{coins(balance)}**", inline=False)
        await interaction.edit_original_response(embed=embed)

    # ======================================================== قطعة النقد
    @app_commands.command(name="coinflip", description="🪙 ارمي قطعة نقدية — الفوز يضاعف رهانك (x2)")
    @app_commands.describe(amount="مقدار الرهان", side="وجه أو كتابة")
    @app_commands.choices(
        side=[
            app_commands.Choice(name="👑 وجه (heads)", value="heads"),
            app_commands.Choice(name="🪙 كتابة (tails)", value="tails"),
        ]
    )
    @app_commands.checks.cooldown(1, 2.0, key=lambda i: i.user.id)
    async def coinflip(
        self, interaction: discord.Interaction, amount: str, side: str
    ) -> None:
        await interaction.response.defer()

        bet = await self._charge(interaction, amount)
        if bet is None:
            return

        await interaction.edit_original_response(
            embed=discord.Embed(description="🪙 **القطعة في الهواء...**", color=COLOR_INFO)
        )
        await asyncio.sleep(0.8)

        labels = {"heads": "👑 وجه", "tails": "🪙 كتابة"}
        result = random.choice(("heads", "tails"))
        won = result == side
        payout = bet * 2 if won else 0
        balance = await self._settle(interaction, bet, payout)

        embed = discord.Embed(
            title="🪙 قطعة النقد",
            color=COLOR_WIN if won else COLOR_LOSE,
        )
        embed.add_field(name="الرمية", value=f"## {labels[result]}", inline=True)
        embed.add_field(name="اختيارك", value=labels[side], inline=True)
        embed.add_field(
            name="النتيجة",
            value=(
                f"🎉 ربحتي **{coins(payout)}** (صافي +{coins(payout - bet)})"
                if won
                else f"😢 خسرتي **{coins(bet)}**"
            ),
            inline=False,
        )
        embed.add_field(name="رصيدك", value=f"**{coins(balance)}**", inline=False)
        await interaction.edit_original_response(embed=embed)

    # ============================================================== النرد
    @app_commands.command(name="dice", description="🎲 خمّن نتيجة النرد من 1 إلى 6 — الفوز x5.5")
    @app_commands.describe(amount="مقدار الرهان", guess="رقمك من 1 إلى 6")
    @app_commands.checks.cooldown(1, 2.0, key=lambda i: i.user.id)
    async def dice(
        self,
        interaction: discord.Interaction,
        amount: str,
        guess: app_commands.Range[int, 1, 6],
    ) -> None:
        await interaction.response.defer()

        bet = await self._charge(interaction, amount)
        if bet is None:
            return

        await interaction.edit_original_response(
            embed=discord.Embed(description="🎲 **النرد كيتدحرج...**", color=COLOR_INFO)
        )
        await asyncio.sleep(0.9)

        roll = random.randint(1, 6)
        won = roll == guess
        payout = bet * 11 // 2 if won else 0  # x5.5
        balance = await self._settle(interaction, bet, payout)

        embed = discord.Embed(
            title="🎲 النرد",
            color=COLOR_WIN if won else COLOR_LOSE,
        )
        embed.add_field(name="النتيجة", value=f"## 🎲 {roll}", inline=True)
        embed.add_field(name="تخمينك", value=f"**{guess}**", inline=True)
        embed.add_field(
            name="النتيجة",
            value=(
                f"🎉 ربحتي **{coins(payout)}** (صافي +{coins(payout - bet)})"
                if won
                else f"😢 خسرتي **{coins(bet)}**"
            ),
            inline=False,
        )
        embed.add_field(name="رصيدك", value=f"**{coins(balance)}**", inline=False)
        await interaction.edit_original_response(embed=embed)

    # ============================================================ السلوتس
    @app_commands.command(name="slots", description="🎰 جرّب حظك في ماكينة السلوتس")
    @app_commands.describe(amount="مقدار الرهان")
    @app_commands.checks.cooldown(1, 3.0, key=lambda i: i.user.id)
    async def slots(self, interaction: discord.Interaction, amount: str) -> None:
        await interaction.response.defer()

        bet = await self._charge(interaction, amount)
        if bet is None:
            return

        # أنيميشن بسيط
        for _ in range(2):
            preview = spin_slots()
            await interaction.edit_original_response(
                embed=discord.Embed(
                    title="🎰 السلوتس",
                    description=f"## {' | '.join(preview)}",
                    color=COLOR_INFO,
                )
            )
            await asyncio.sleep(0.6)

        faces = spin_slots()
        multiplier = slots_multiplier(faces)
        payout = bet * multiplier
        balance = await self._settle(interaction, bet, payout)

        if multiplier >= 5:
            title = "🎰 السلوتس — 💥 جاكبوت!"
        elif multiplier > 0:
            title = "🎰 السلوتس — فوز!"
        else:
            title = "🎰 السلوتس — خسارة"

        embed = discord.Embed(
            title=title,
            description=f"## {' | '.join(faces)}",
            color=COLOR_WIN if payout > bet else COLOR_LOSE,
        )
        embed.add_field(name="رهانك", value=coins(bet), inline=True)
        embed.add_field(
            name="المضاعف",
            value=f"x{multiplier}" if multiplier else "—",
            inline=True,
        )
        embed.add_field(
            name="النتيجة",
            value=(
                f"🎉 ربحتي **{coins(payout)}**\nصافي: **+{coins(payout - bet)}**"
                if payout > bet
                else f"😢 خسرتي **{coins(bet)}**"
            ),
            inline=False,
        )
        embed.add_field(name="رصيدك", value=f"**{coins(balance)}**", inline=False)
        await interaction.edit_original_response(embed=embed)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Games(bot))
