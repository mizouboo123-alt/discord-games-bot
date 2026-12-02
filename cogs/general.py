"""أوامر عامة: المساعدة وسرعة البوت."""

from __future__ import annotations

import time

import discord
from discord import app_commands
from discord.ext import commands

import config
from utils import COLOR_INFO, coins


class General(commands.Cog):
    """أوامر عامة."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="help", description="📖 قائمة كل أوامر البوت")
    async def help(self, interaction: discord.Interaction) -> None:
        embed = discord.Embed(
            title="🎮 بوت الألعاب — المساعدة",
            description=(
                f"العملة: **{config.CURRENCY}** — الرصيد الابتدائي: **{coins(config.STARTING_BALANCE)}**\n"
                "كل أوامر اللعب تُستعمل عبر `/` (سلاش كوماند)."
            ),
            color=COLOR_INFO,
        )
        embed.add_field(
            name="🎰 الألعاب",
            value=(
                "`/roulette <مبلغ> <رهان>` — روليت أوروبي (لون، زوجي/فردي، ثلث، عمود، رقم)\n"
                "`/coinflip <مبلغ> <وجه|كتابة>` — قطعة نقدية (x2)\n"
                "`/dice <مبلغ> <1-6>` — نرد (x5.5)\n"
                "`/slots <مبلغ>` — ماكينة سلوتس"
            ),
            inline=False,
        )
        embed.add_field(
            name="🎉 ألعاب جماعية",
            value=(
                "`/party roulette` — روليت الإقصاء (حتى 20 لاعب، آخر واحد كيربح)\n"
                "`/party bomb` — القنبلة (رميها قبل ما تنفجر)\n"
                "`/party wyr` — لو خيروك (تصويت الجماعة)\n"
                "`/party quiz` — تحدي المعلومات (أول جواب صحيح كيربح)\n"
                "`/party poll <سؤال> <خيار> <خيار> ...` — تصويت سريع"
            ),
            inline=False,
        )
        embed.add_field(
            name="💰 الاقتصاد",
            value=(
                "`/balance [عضو]` — شوف الرصيد\n"
                "`/daily` — هدية يومية\n"
                "`/give <عضو> <مبلغ>` — حوّل عملات\n"
                "`/stats [عضو]` — إحصائيات اللعب\n"
                "`/leaderboard` — أغنى الأعضاء"
            ),
            inline=False,
        )
        embed.add_field(
            name="🔊 الصوت",
            value=(
                "`/voice join [قناة]` — يدخل البوت قناة صوتية ويبقى فيها ديما\n"
                "`/voice status` — واش البوت داخل قناة صوت\n"
                "`/voice leave` — يخرج (حتى يتوقف الرجوع التلقائي)"
            ),
            inline=False,
        )
        embed.add_field(
            name="🛠️ الإدارة",
            value="`/admin addcoins` • `/admin removecoins` • `/admin setbalance` • `/admin reset`",
            inline=False,
        )
        embed.add_field(
            name="💡 نصائح",
            value=(
                f"• أقل رهان: **{coins(config.MIN_BET)}** — أقصى رهان: **{coins(config.MAX_BET)}**\n"
                "• في خانة المبلغ يمكنك كتابة `all` (كل الرصيد) أو `half` (النصف)\n"
                "• الهدف في الروليت كيبان فالاقتراحات، تقدر تكتب رقم أيضاً مثل `17`"
            ),
            inline=False,
        )
        embed.set_footer(text="استعمل الرهانات بمسؤولية 🎲")
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="ping", description="🏓 قياس سرعة استجابة البوت")
    async def ping(self, interaction: discord.Interaction) -> None:
        started = time.perf_counter()
        await interaction.response.send_message("🏓 ...")
        latency = (time.perf_counter() - started) * 1000
        await interaction.edit_original_response(
            content=(
                f"🏓 **Pong!**\n"
                f"• الويب سوكت: `{self.bot.latency * 1000:.0f}ms`\n"
                f"• الاستجابة: `{latency:.0f}ms`"
            )
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(General(bot))
