"""نظام الاقتصاد: الرصيد، الهدية اليومية، التحويل، الإحصائيات، المتصدرون."""

from __future__ import annotations

import time

import discord
from discord import app_commands
from discord.ext import commands

import config
from utils import COLOR_INFO, COLOR_LOSE, COLOR_WIN, coins, parse_amount


class Economy(commands.Cog):
    """إدارة العملات."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    # ------------------------------------------------------------- الرصيد
    @app_commands.command(name="balance", description="💰 شوف رصيدك أو رصيد عضو آخر")
    @app_commands.describe(member="العضو اللي بغيتي تشوف رصيدو (اختياري)")
    async def balance(
        self, interaction: discord.Interaction, member: discord.Member | None = None
    ) -> None:
        target = member or interaction.user
        user = await self.bot.db.get_user(target.id, config.STARTING_BALANCE)

        embed = discord.Embed(
            title=f"💰 محفظة {target.display_name}",
            description=f"## {coins(user.get('balance', 0))}",
            color=COLOR_INFO,
        )
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.set_footer(text=f"ID: {target.id}")
        await interaction.response.send_message(embed=embed)

    # ------------------------------------------------------ الهدية اليومية
    @app_commands.command(name="daily", description="🎁 استلم هديتك اليومية")
    async def daily(self, interaction: discord.Interaction) -> None:
        claimed, value, balance = await self.bot.db.claim_daily(
            interaction.user.id,
            config.DAILY_AMOUNT,
            config.DAILY_COOLDOWN,
            config.STARTING_BALANCE,
        )

        if not claimed:
            next_time = int(time.time()) + value
            await interaction.response.send_message(
                f"⏳ استلمتي الهدية ديالك! ترجع بعد <t:{next_time}:R>.\n"
                f"رصيدك الحالي: **{coins(balance)}**",
                ephemeral=True,
            )
            return

        embed = discord.Embed(
            title="🎁 هدية يومية",
            description=(
                f"ربحتي **{coins(value)}**!\n"
                f"رصيدك الجديد: **{coins(balance)}**"
            ),
            color=COLOR_WIN,
        )
        await interaction.response.send_message(embed=embed)

    # ----------------------------------------------------------- التحويل
    @app_commands.command(name="give", description="🤝 حوّل عملات لعضو آخر")
    @app_commands.describe(member="العضو اللي غادي تعطيه", amount="المبلغ (أو all / half)")
    @app_commands.guild_only()
    async def give(
        self, interaction: discord.Interaction, member: discord.Member, amount: str
    ) -> None:
        if member.bot:
            await interaction.response.send_message("❌ ما تقدرش تحوّل لبوت.", ephemeral=True)
            return
        if member.id == interaction.user.id:
            await interaction.response.send_message("❌ ما تقدرش تحوّل لنفسك.", ephemeral=True)
            return

        balance = await self.bot.db.get_balance(interaction.user.id, config.STARTING_BALANCE)
        value = parse_amount(amount, balance)

        if value is None:
            await interaction.response.send_message("❌ مبلغ غير صالح.", ephemeral=True)
            return
        if value < 1:
            await interaction.response.send_message("❌ المبلغ خاصو يكون أكبر من صفر.", ephemeral=True)
            return
        if value > balance:
            await interaction.response.send_message(
                f"❌ رصيدك غير كافٍ. عندك **{coins(balance)}** فقط.", ephemeral=True
            )
            return

        remaining = await self.bot.db.try_deduct(
            interaction.user.id, value, config.STARTING_BALANCE
        )
        if remaining is None:
            await interaction.response.send_message("❌ رصيدك غير كافٍ.", ephemeral=True)
            return

        await self.bot.db.add_coins(member.id, value, config.STARTING_BALANCE)

        embed = discord.Embed(
            title="🤝 تحويل ناجح",
            description=(
                f"حوّلتي **{coins(value)}** لـ {member.mention}\n"
                f"رصيدك المتبقي: **{coins(remaining)}**"
            ),
            color=COLOR_WIN,
        )
        await interaction.response.send_message(embed=embed)

    # --------------------------------------------------------- الإحصائيات
    @app_commands.command(name="stats", description="📊 إحصائيات اللعب ديالك")
    @app_commands.describe(member="العضو (اختياري)")
    async def stats(
        self, interaction: discord.Interaction, member: discord.Member | None = None
    ) -> None:
        target = member or interaction.user
        user = await self.bot.db.get_user(target.id, config.STARTING_BALANCE)

        played = int(user.get("games_played", 0))
        won = int(user.get("games_won", 0))
        rate = (won / played * 100) if played else 0.0
        net = int(user.get("total_won", 0)) - int(user.get("total_lost", 0))

        embed = discord.Embed(title=f"📊 {target.display_name}", color=COLOR_INFO)
        embed.add_field(name="💰 الرصيد", value=coins(user.get("balance", 0)), inline=True)
        embed.add_field(name="🎮 جولات", value=f"{played:,}", inline=True)
        embed.add_field(name="🏆 فوز", value=f"{won:,} ({rate:.1f}%)", inline=True)
        embed.add_field(name="📈 إجمالي الربح", value=coins(user.get("total_won", 0)), inline=True)
        embed.add_field(name="📉 إجمالي الخسارة", value=coins(user.get("total_lost", 0)), inline=True)
        embed.add_field(
            name="⚖️ الصافي",
            value=f"{'+' if net >= 0 else '-'}{coins(abs(net))}",
            inline=True,
        )
        embed.colour = COLOR_WIN if net >= 0 else COLOR_LOSE
        await interaction.response.send_message(embed=embed)

    # ------------------------------------------------------- المتصدرون
    @app_commands.command(name="leaderboard", description="🏆 أغنى 10 أعضاء في السيرفر")
    async def leaderboard(self, interaction: discord.Interaction) -> None:
        rows = await self.bot.db.top_users(10)
        if not rows:
            await interaction.response.send_message("📭 ما كاين حتى واحد فالمتصدرين بعد.", ephemeral=True)
            return

        medals = ("🥇", "🥈", "🥉")
        lines: list[str] = []
        for index, row in enumerate(rows):
            prefix = medals[index] if index < 3 else f"`#{index + 1}`"
            lines.append(f"{prefix} <@{row['user_id']}> — **{coins(row['balance'])}**")

        embed = discord.Embed(
            title="🏆 المتصدرون",
            description="\n".join(lines),
            color=COLOR_INFO,
        )
        await interaction.response.send_message(embed=embed)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Economy(bot))
