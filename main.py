"""نقطة انطلاق بوت الألعاب — التشغيل: python main.py"""

from __future__ import annotations

import asyncio
import logging
import os

import discord
from discord import app_commands
from discord.ext import commands

import config
from database import Database

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
log = logging.getLogger("games-bot")

EXTENSIONS = (
    "cogs.general",
    "cogs.economy",
    "cogs.games",
    "cogs.partygames",
    "cogs.voice",
    "cogs.admin",
)

_LOCK_HANDLE = None


def acquire_single_instance(lock_path: str = "bot.lock") -> bool:
    """يمنع تشغيل نسختين من البوت فنفس الوقت (يحمي من الردود المزدوجة)."""
    global _LOCK_HANDLE
    try:
        handle = open(lock_path, "a+")
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write("lock\n")
            handle.flush()
        handle.seek(0)
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        try:
            handle.close()  # type: ignore[possibly-undefined]
        except (NameError, OSError):
            pass
        return False

    _LOCK_HANDLE = handle
    return True


class GamesBot(commands.Bot):
    def __init__(self) -> None:
        super().__init__(
            command_prefix=commands.when_mentioned,
            intents=discord.Intents.default(),
            help_command=None,
        )
        self.db = Database(config.DB_PATH)

    # ------------------------------------------------------------ التهيئة
    async def setup_hook(self) -> None:
        await self.db.connect()

        for extension in EXTENSIONS:
            await self.load_extension(extension)
            log.info("تم تحميل الوحدة: %s", extension)

        self.tree.on_error = self.on_app_command_error

        if config.GUILD_ID:
            guild = discord.Object(id=config.GUILD_ID)
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            log.info("تم تسجيل الأوامر في السيرفر %s فوراً.", config.GUILD_ID)
        else:
            await self.tree.sync()
            log.info("تم تسجيل الأوامر عالمياً (قد تحتاج حتى ساعة لتظهر).")

    async def on_ready(self) -> None:
        assert self.user is not None
        log.info("البوت متصل: %s (%s)", self.user, self.user.id)
        await self.change_presence(
            activity=discord.Activity(type=discord.ActivityType.playing, name="/party roulette 🎉")
        )

        # تحديث أوامر كل السيرفرات عند كل تشغيل، حتى تظهر الأوامر الجديدة فوراً
        # فجميع السيرفرات (ماشي غير السيرفر المحدد فـ GUILD_ID).
        for guild in self.guilds:
            try:
                self.tree.copy_global_to(guild=guild)
                await self.tree.sync(guild=guild)
                log.info("تم تحديث أوامر السيرفر: %s (%s)", guild.name, guild.id)
            except discord.HTTPException as error:
                log.warning("فشل تحديث أوامر السيرفر %s: %s", guild.id, error)

    async def on_guild_join(self, guild: discord.Guild) -> None:
        """يسجل الأوامر فوراً فأي سيرفر جديد يدخل ليه البوت."""
        try:
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            log.info("تم تسجيل الأوامر في السيرفر الجديد: %s (%s)", guild.name, guild.id)
        except discord.HTTPException as error:
            log.warning("فشل تسجيل الأوامر في السيرفر %s: %s", guild.id, error)

    # ------------------------------------------------------- معالجة الأخطاء
    async def on_app_command_error(
        self, interaction: discord.Interaction, error: app_commands.AppCommandError
    ) -> None:
        if isinstance(error, app_commands.CommandOnCooldown):
            message = f"⏳ استنى شوية! جرّب بعد **{error.retry_after:.1f}** ثانية."
        elif isinstance(error, app_commands.CheckFailure):
            message = "🚫 ما عندكش الصلاحية باش تستعمل هذا الأمر."
        else:
            log.error("خطأ في أمر سلاش: %s", error, exc_info=error)
            message = "💥 وقع خطأ غير متوقع. جرّب مرة أخرى."

        try:
            if interaction.response.is_done():
                await interaction.followup.send(message, ephemeral=True)
            else:
                await interaction.response.send_message(message, ephemeral=True)
        except discord.HTTPException:
            pass

    async def close(self) -> None:
        await self.db.close()
        await super().close()


def start_health_server() -> None:
    """سيرفر HTTP صغير باش منصات الاستضافة (Render وغيرها) تعرف البوت حي.

    كيشتغل غير إلا كان متغير البيئة PORT موجود (بحال فـ Render).
    """
    port = os.getenv("PORT", "").strip()
    if not port.isdigit():
        return

    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread

    class Handler(BaseHTTPRequestHandler):
        def _ok(self) -> None:
            body = b"Bot is alive"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            self._ok()

        def do_HEAD(self) -> None:  # noqa: N802
            self._ok()

        def log_message(self, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("0.0.0.0", int(port)), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    log.info("سيرفر الصحة شغال على المنفذ %s", port)


async def main() -> None:
    if not acquire_single_instance():
        log.error("البوت شغّال ديجا فنسخة أخرى — غادي نوقف هاد النسخة.")
        raise SystemExit(3)

    if not config.TOKEN:
        raise SystemExit(
            "❌ ما لقيتش التوكن.\n"
            "انسخ ملف .env.example إلى .env وحط فيه:\n"
            "DISCORD_TOKEN=توكن_البوت_هنا"
        )

    start_health_server()

    async with GamesBot() as bot:
        await bot.start(config.TOKEN)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("تم إيقاف البوت.")
