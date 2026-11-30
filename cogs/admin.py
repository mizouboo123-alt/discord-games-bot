"""أوامر إدارية لإدارة اقتصاد السيرفر (للمشرفين فقط)."""

from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

import config
from utils import coins


@app_commands.guild_only()
class Admin(commands.Cog):
    """أوامر المشرفين."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    group = app_commands.Group(
        name="admin",
        description="🛠️ إدارة عملات الأعضاء (للمشرفين فقط)",
        default_permissions=discord.Permissions(administrator=True),
    )

    @group.command(name="addcoins", description="إضافة عملات لعضو")
    @app_commands.describe(member="العضو", amount="المبلغ المراد إضافته")
    async def addcoins(
        self, interaction: discord.Interaction, member: discord.Member, amount: int
    ) -> None:
        if amount <= 0:
            await interaction.response.send_message("❌ المبلغ خاصو يكون أكبر من صفر.", ephemeral=True)
            return
        balance = await self.bot.db.add_coins(member.id, amount, config.STARTING_BALANCE)
        await interaction.response.send_message(
            f"✅ أضفتي **{coins(amount)}** لـ {member.mention}.\n"
            f"رصيدو الجديد: **{coins(balance)}**",
            ephemeral=True,
        )

    @group.command(name="removecoins", description="خصم عملات من عضو")
    @app_commands.describe(member="العضو", amount="المبلغ المراد خصمه")
    async def removecoins(
        self, interaction: discord.Interaction, member: discord.Member, amount: int
    ) -> None:
        if amount <= 0:
            await interaction.response.send_message("❌ المبلغ خاصو يكون أكبر من صفر.", ephemeral=True)
            return
        remaining = await self.bot.db.try_deduct(member.id, amount, config.STARTING_BALANCE)
        if remaining is None:
            await interaction.response.send_message(
                "❌ العضو ما عندوش رصيد كافٍ للخصم.", ephemeral=True
            )
            return
        await interaction.response.send_message(
            f"✅ خصمتي **{coins(amount)}** من {member.mention}.\n"
            f"رصيدو الجديد: **{coins(remaining)}**",
            ephemeral=True,
        )

    @group.command(name="setbalance", description="تحديد رصيد عضو بشكل ثابت")
    @app_commands.describe(member="العضو", amount="الرصيد الجديد")
    async def setbalance(
        self, interaction: discord.Interaction, member: discord.Member, amount: int
    ) -> None:
        if amount < 0:
            await interaction.response.send_message("❌ الرصيد ما يقدرش يكون سالب.", ephemeral=True)
            return
        await self.bot.db.set_balance(member.id, amount, config.STARTING_BALANCE)
        await interaction.response.send_message(
            f"✅ رصيد {member.mention} ولّى **{coins(amount)}**.", ephemeral=True
        )

    @group.command(name="reset", description="إعادة رصيد عضو للقيمة الابتدائية")
    @app_commands.describe(member="العضو")
    async def reset(self, interaction: discord.Interaction, member: discord.Member) -> None:
        await self.bot.db.set_balance(
            member.id, config.STARTING_BALANCE, config.STARTING_BALANCE
        )
        await interaction.response.send_message(
            f"♻️ رصيد {member.mention} رجع لـ **{coins(config.STARTING_BALANCE)}**.",
            ephemeral=True,
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Admin(bot))
