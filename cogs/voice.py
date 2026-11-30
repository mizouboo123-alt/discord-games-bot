"""البقاء داخل قناة صوتية: اتصال دائم + رجوع تلقائي إلا تطرد البوت."""

from __future__ import annotations

import asyncio
import logging

import discord
from discord import app_commands
from discord.ext import commands

import config

log = logging.getLogger("games-bot.voice")


class Voice(commands.Cog):
    """يدير بقاء البوت فقناة صوتية معينة."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.channel_id: int | None = config.VOICE_CHANNEL_ID
        self.auto: bool = bool(self.channel_id)
        self._lock = asyncio.Lock()
        self._task: asyncio.Task[None] | None = None

    # ------------------------------------------------------------- الحياة
    async def cog_load(self) -> None:
        if self.auto:
            self._task = asyncio.create_task(self._keepalive(), name="voice-keepalive")

    async def cog_unload(self) -> None:
        if self._task is not None:
            self._task.cancel()

    async def _keepalive(self) -> None:
        await self.bot.wait_until_ready()
        while not self.bot.is_closed():
            if self.auto:
                try:
                    await self._ensure_connected()
                except asyncio.CancelledError:
                    raise
                except Exception as error:  # noqa: BLE001
                    log.warning("فشل الاتصال بالصوت: %s", error)
            await asyncio.sleep(30)

    # ------------------------------------------------------------ الاتصال
    async def _resolve_channel(self) -> discord.VoiceChannel | None:
        if not self.channel_id:
            return None
        channel = self.bot.get_channel(self.channel_id)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(self.channel_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                return None
        return channel if isinstance(channel, discord.VoiceChannel) else None

    async def _ensure_connected(self) -> None:
        async with self._lock:
            channel = await self._resolve_channel()
            if channel is None:
                log.warning("قناة الصوت %s ما كايناش أو ما عندهاش صلاحية الوصول.", self.channel_id)
                return

            voice_client = channel.guild.voice_client
            if voice_client is not None and voice_client.is_connected():
                if voice_client.channel and voice_client.channel.id != channel.id:
                    await voice_client.move_to(channel)
                    log.info("رجعت لقناة الصوت: %s", channel.name)
                return

            if voice_client is not None:
                try:
                    await voice_client.disconnect(force=True)
                except Exception:  # noqa: BLE001
                    pass

            try:
                await channel.connect(timeout=30.0, reconnect=True, self_deaf=True)
                log.info("دخلت لقناة الصوت: %s", channel.name)
            except Exception as error:  # noqa: BLE001
                log.warning("ما قدرتش ندخل لقناة الصوت %s: %s", channel.name, error)

    @commands.Cog.listener()
    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        if self.bot.user is None or member.id != self.bot.user.id:
            return
        if not self.auto:
            return

        kicked = after.channel is None
        moved_away = (
            self.channel_id is not None
            and after.channel is not None
            and after.channel.id != self.channel_id
        )
        if kicked or moved_away:
            log.warning("تطردت/تنقلت من قناة الصوت — غادي نرجع بعد ثانيتين.")
            await asyncio.sleep(2)
            await self._ensure_connected()

    # ------------------------------------------------------------ الأوامر
    group = app_commands.Group(
        name="voice",
        description="🔊 التحكم فقناة الصوت ديال البوت",
        default_permissions=discord.Permissions(manage_guild=True),
        guild_only=True,
    )

    @group.command(name="join", description="خلي البوت يدخل قناة صوتية ويبقى فيها ديما")
    @app_commands.describe(channel="القناة الصوتية (افتراضياً القناة المسجلة أو القناة اللي فيها راك)")
    async def join(
        self, interaction: discord.Interaction, channel: discord.VoiceChannel | None = None
    ) -> None:
        target = channel
        if target is None and interaction.user.voice and interaction.user.voice.channel:
            target = interaction.user.voice.channel
        if target is None:
            target = await self._resolve_channel()
        if target is None:
            await interaction.response.send_message(
                "❌ ما لقيتش قناة صوتية. حدد قناة أو ادخل لقناة صوتية أولاً.", ephemeral=True
            )
            return

        self.channel_id = target.id
        self.auto = True
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._keepalive(), name="voice-keepalive")

        await interaction.response.defer(ephemeral=True)
        await self._ensure_connected()

        voice_client = target.guild.voice_client
        if voice_client is not None and voice_client.is_connected():
            await interaction.followup.send(
                f"✅ البوت دابا فـ **{target.name}** وغادي يبقى فيها ديما.", ephemeral=True
            )
        else:
            await interaction.followup.send(
                "❌ ما قدرتش ندخل للقناة. تأكد من صلاحية **Connect** للبوت.", ephemeral=True
            )

    @group.command(name="leave", description="خرج البوت من قناة الصوت (حتى يتوقف الرجوع التلقائي)")
    async def leave(self, interaction: discord.Interaction) -> None:
        self.auto = False
        voice_client = interaction.guild.voice_client
        if voice_client is not None:
            await voice_client.disconnect(force=True)
        await interaction.response.send_message(
            "👋 خرجت من قناة الصوت. استعمل `/voice join` باش يرجع.", ephemeral=True
        )

    @group.command(name="status", description="واش البوت داخل قناة صوت دابا؟")
    async def status(self, interaction: discord.Interaction) -> None:
        voice_client = interaction.guild.voice_client
        if voice_client is not None and voice_client.is_connected():
            state = "مفعّل ✅" if self.auto else "متوقف ⏸️"
            await interaction.response.send_message(
                f"🔊 البوت فـ **{voice_client.channel.name}** — الرجوع التلقائي: {state}",
                ephemeral=True,
            )
        else:
            await interaction.response.send_message(
                "🔇 البوت ماشي فقناة صوت.", ephemeral=True
            )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Voice(bot))
