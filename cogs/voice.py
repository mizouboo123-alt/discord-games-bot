"""البقاء داخل قنوات صوتية: اتصال دائم + رجوع تلقائي إلا تطرد البوت.

يدعم عدة سيرفرات فنفس الوقت: كل سيرفر عندو قناة صوتية مستهدفة،
والبوت كيحافظ على الاتصال فيها بلا ما يخرج من السيرفرات الأخرى.

ملاحظة مهمة: كل العمليات فهاد الملف محدودة بالوقت (timeout) حيت
discord.py يقدر يبقى معلق فـ disconnect/connect إلا كان الاتصال ميت.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time

import discord
from discord import app_commands
from discord.ext import commands

import config

log = logging.getLogger("games-bot.voice")

# المدة القصوى للاتصال بمرحلة الصوت (ثواني)
CONNECT_TIMEOUT = 25.0
# المدة القصوى باش نحيدو اتصال قديم/ميت
DISCONNECT_TIMEOUT = 8.0
# كل شحال كنراقبو القنوات
LOOP_INTERVAL = 20.0


class Voice(commands.Cog):
    """يدير بقاء البوت فقنوات صوتية محددة (قناة واحدة لكل سيرفر)."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.channel_ids: list[int] = list(config.VOICE_CHANNEL_IDS)
        self.auto: bool = bool(self.channel_ids)
        self._lock = asyncio.Lock()
        self._task: asyncio.Task[None] | None = None
        self._watchdog_task: asyncio.Task[None] | None = None
        self._last_tick: float = time.monotonic()
        self._failures: dict[int, int] = {}
        self._next_try: dict[int, float] = {}

    # ------------------------------------------------------------- الحياة
    async def cog_load(self) -> None:
        self._last_tick = time.monotonic()
        if self.auto:
            self._start()
        self._watchdog_task = asyncio.create_task(self._watchdog(), name="voice-watchdog")

    async def cog_unload(self) -> None:
        for task in (self._task, self._watchdog_task):
            if task is not None:
                task.cancel()

    def _start(self) -> None:
        if self._task is None or self._task.done():
            self._last_tick = time.monotonic()
            self._task = asyncio.create_task(self._keepalive(), name="voice-keepalive")

    async def _keepalive(self) -> None:
        try:
            await self.bot.wait_until_ready()
            while not self.bot.is_closed():
                self._last_tick = time.monotonic()
                if self.auto:
                    try:
                        await asyncio.wait_for(self._ensure_connected(), timeout=180.0)
                    except asyncio.TimeoutError:
                        log.warning("المراقبة ديال الصوت تسنّت بزاف — غادي نعاود نبدا من جديد.")
                    except asyncio.CancelledError:
                        raise
                    except Exception as error:  # noqa: BLE001
                        log.warning("فشل الاتصال بالصوت: %s", error)
                await asyncio.sleep(LOOP_INTERVAL)
        except asyncio.CancelledError:
            raise
        except BaseException:  # noqa: BLE001
            log.exception("المهمة ديال الصوت طاحت — كنعاود نشغلها.")
            await asyncio.sleep(10)
            self._start()

    async def _watchdog(self) -> None:
        """إلا ماتت المهمة ولا تعلّقت، كنعاودو نشعلوها."""
        while not self.bot.is_closed():
            await asyncio.sleep(45)
            try:
                if not self.auto:
                    continue
                if self._task is None or self._task.done():
                    log.warning("حارس الصوت: المهمة ماشي خدامة — كنعاود نشغلها.")
                    self._start()
                elif time.monotonic() - self._last_tick > 240.0:
                    log.warning("حارس الصوت: المراقبة معلقة — كنعاود نشغلها.")
                    self._task.cancel()
                    self._start()
            except asyncio.CancelledError:
                raise
            except Exception as error:  # noqa: BLE001
                log.warning("حارس الصوت: %s", error)

    # ------------------------------------------------------------ الاتصال
    async def _resolve_channel(self, channel_id: int) -> discord.VoiceChannel | None:
        channel = self.bot.get_channel(channel_id)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                return None
        return channel if isinstance(channel, discord.VoiceChannel) else None

    async def _targets(self) -> list[discord.VoiceChannel]:
        """يرجع القنوات المستهدفة المتوفرة، قناة واحدة كحد أقصى لكل سيرفر."""
        per_guild: dict[int, discord.VoiceChannel] = {}
        for channel_id in list(self.channel_ids):
            channel = await self._resolve_channel(channel_id)
            if channel is not None:
                per_guild[channel.guild.id] = channel
        return list(per_guild.values())

    async def _ensure_connected(self) -> None:
        async with self._lock:
            for channel in await self._targets():
                await self._ensure_guild(channel)

    async def _drop_client(self, voice_client: discord.VoiceClient) -> None:
        """كنحيدو اتصال قديم بلا ما نخليوه يعلق."""
        with contextlib.suppress(Exception):
            voice_client.stop()
        try:
            await asyncio.wait_for(
                voice_client.disconnect(force=True), timeout=DISCONNECT_TIMEOUT
            )
        except Exception:  # noqa: BLE001  (TimeoutError داخل فيها)
            pass
        # نمسحو من الكاش ديال discord.py باش نقدر ندخلو من جديد
        with contextlib.suppress(Exception):
            voice_client.cleanup()

    async def _ensure_guild(self, channel: discord.VoiceChannel) -> None:
        guild = channel.guild
        guild_id = guild.id
        voice_client = guild.voice_client

        # الحالة الحقيقية حسب Discord (ماشي غير الكائن المحلي)
        me = guild.me
        live_id: int | None = None
        if me is not None and me.voice is not None and me.voice.channel is not None:
            live_id = me.voice.channel.id

        if voice_client is not None and voice_client.is_connected():
            if live_id == channel.id:
                self._failures[guild_id] = 0
                self._next_try.pop(guild_id, None)
                return
            if live_id is not None:
                try:
                    await asyncio.wait_for(
                        voice_client.move_to(channel), timeout=DISCONNECT_TIMEOUT
                    )
                    log.info("رجعت لقناة الصوت: %s", channel.name)
                    self._failures[guild_id] = 0
                    return
                except Exception as error:  # noqa: BLE001
                    log.warning("ما قدرتش نتنقل لـ %s: %s", channel.name, error)

        if time.monotonic() < self._next_try.get(guild_id, 0.0):
            return  # مازال فمدة الانتظار ديال هاد السيرفر

        # واش كاين اتصال ميت؟ نحيدوه قبل ما نعاودو
        if voice_client is not None:
            await self._drop_client(voice_client)

        try:
            await asyncio.wait_for(
                channel.connect(
                    timeout=CONNECT_TIMEOUT,
                    reconnect=True,
                    self_deaf=True,
                ),
                timeout=CONNECT_TIMEOUT + 15.0,
            )
            log.info("دخلت لقناة الصوت: %s", channel.name)
            self._failures[guild_id] = 0
            self._next_try.pop(guild_id, None)
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001
            fails = self._failures.get(guild_id, 0) + 1
            self._failures[guild_id] = fails
            delay = min(120.0, LOOP_INTERVAL * (2 ** min(fails - 1, 3)))
            self._next_try[guild_id] = time.monotonic() + delay
            log.warning(
                "ما قدرتش ندخل لقناة الصوت %s (محاولة %s، كنعاود من بعد %ss): %s",
                channel.name,
                fails,
                int(delay),
                error or "انتهت المدة",
            )

    # ------------------------------------------------------------ الأحداث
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

        guild = after.channel.guild if after.channel else before.channel.guild if before.channel else None
        if guild is None:
            return

        # شنو هي القنوات المستهدفة فهاد السيرفر؟
        target_ids: set[int] = set()
        for channel_id in self.channel_ids:
            channel = self.bot.get_channel(channel_id)
            if channel is not None and channel.guild.id == guild.id:
                target_ids.add(channel_id)
        if not target_ids:
            return

        # واقف فالقناة الصحيحة؟ ما نديرو والو.
        if after.channel is not None and after.channel.id in target_ids:
            self._failures[guild.id] = 0
            self._next_try.pop(guild.id, None)
            return

        log.warning("تطردت/تنقلت من قناة الصوت فـ %s — غادي نرجع بعد ثانيتين.", guild.name)
        await asyncio.sleep(2)
        self._next_try.pop(guild.id, None)  # نحيدو الانتظار باش يرجع دغيا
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
        if target is None and interaction.guild is not None:
            for channel_id in self.channel_ids:
                resolved = self.bot.get_channel(channel_id)
                if resolved is not None and resolved.guild.id == interaction.guild.id:
                    target = resolved  # type: ignore[assignment]
                    break
        if target is None:
            await interaction.response.send_message(
                "❌ ما لقيتش قناة صوتية. حدد قناة أو ادخل لقناة صوتية أولاً.", ephemeral=True
            )
            return

        # نحيدو القناة القديمة ديال نفس السيرفر ونزيدو هادي.
        kept: list[int] = []
        for channel_id in self.channel_ids:
            resolved = self.bot.get_channel(channel_id)
            if resolved is not None and resolved.guild.id == target.guild.id:
                continue
            kept.append(channel_id)
        if target.id not in kept:
            kept.append(target.id)
        self.channel_ids = kept
        self.auto = True
        self._next_try.pop(target.guild.id, None)
        self._failures[target.guild.id] = 0
        self._start()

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

    @group.command(name="leave", description="خرج البوت من قناة الصوت ديال هاد السيرفر")
    async def leave(self, interaction: discord.Interaction) -> None:
        kept: list[int] = []
        for channel_id in self.channel_ids:
            resolved = self.bot.get_channel(channel_id)
            if resolved is not None and interaction.guild is not None and resolved.guild.id == interaction.guild.id:
                continue
            kept.append(channel_id)
        self.channel_ids = kept
        if not self.channel_ids:
            self.auto = False

        voice_client = interaction.guild.voice_client if interaction.guild else None
        if voice_client is not None:
            await self._drop_client(voice_client)
        await interaction.response.send_message(
            "👋 خرجت من قناة الصوت ديال هاد السيرفر. استعمل `/voice join` باش يرجع.", ephemeral=True
        )

    @group.command(name="status", description="واش البوت داخل قناة صوت دابا؟")
    async def status(self, interaction: discord.Interaction) -> None:
        voice_client = interaction.guild.voice_client if interaction.guild else None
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
