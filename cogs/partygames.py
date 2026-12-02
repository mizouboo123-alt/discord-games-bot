"""ألعاب جماعية تفاعلية: روليت الإقصاء، القنبلة، لو خيروك، تحدي المعلومات، تصويت."""

from __future__ import annotations

import asyncio
import random
from typing import Any

import discord
from discord import app_commands
from discord.ext import commands

import config
from utils import COLOR_INFO, COLOR_LOSE, COLOR_WIN, COLOR_DARK, coins

MAX_PLAYERS = 20

# ------------------------------------------------------------------ البنوك
WYR_QUESTIONS: list[tuple[str, str]] = [
    ("تكون غني بلا صحاب", "تكون فقير مع صحاب أوفياء"),
    ("تاكل كسكس كل نهار", "تاكل بيتزا كل نهار"),
    ("تسافر للمستقبل 100 عام", "ترجع للماضي 100 عام"),
    ("تكون عندك طيارة خاصة", "تكون عندك يخت خاص"),
    ("تقرا أفكار الناس", "تولي غير مرئي"),
    ("تعيش فجبل بلا إنترنت", "تعيش فمدينة بلا هدوء"),
    ("تخدم 4 أيام فالأسبوع 12 ساعة", "تخدم 7 أيام 6 ساعات"),
    ("تربح 1 مليون دابا", "تربح 10 مليون بعد 10 سنين"),
    ("ما تاكلش الحلويات أبداً", "ما تشربش أتاي أبداً"),
    ("تكون مشهور ومكروه", "تكون مجهول ومحبوك"),
    ("تعرف كل اللغات", "تعرف كل الآلات الموسيقية"),
    ("عندك سيارة خارقة", "عندك بيت فالبحر"),
]

QUIZ_BANK: list[dict[str, Any]] = [
    {
        "q": "ما هي عاصمة المغرب؟",
        "options": ["الدار البيضاء", "الرباط", "مراكش", "فاس"],
        "answer": 1,
    },
    {
        "q": "شحال هي أكبر قارة فالعالم؟",
        "options": ["أفريقيا", "أوروبا", "آسيا", "أمريكا الشمالية"],
        "answer": 2,
    },
    {
        "q": "أي حيوان كيتعرف بسمعة «ملك الغابة»؟",
        "options": ["النمر", "الأسد", "الفيل", "الدب"],
        "answer": 1,
    },
    {
        "q": "شحال كاين من لاعب ففريق كرة القدم فوق الميدان؟",
        "options": ["9", "10", "11", "12"],
        "answer": 2,
    },
    {
        "q": "ما هو أكبر محيط فالدنيا؟",
        "options": ["المحيط الأطلسي", "المحيط الهندي", "المحيط الهادي", "المحيط المتجمد"],
        "answer": 2,
    },
    {
        "q": "فأي عام هبط الإنسان على القمر؟",
        "options": ["1965", "1969", "1972", "1959"],
        "answer": 1,
    },
    {
        "q": "ما هي العملة الرسمية فالمغرب؟",
        "options": ["الدينار", "الدرهم", "الريال", "اليورو"],
        "answer": 1,
    },
    {
        "q": "أي عضو فالجسم كيضخ الدم؟",
        "options": ["الرئة", "الكبد", "القلب", "الكلية"],
        "answer": 2,
    },
    {
        "q": "ما هو أطول نهر فالعالم؟",
        "options": ["النيل", "الأمازون", "الميسيسيبي", "الدانوب"],
        "answer": 0,
    },
    {
        "q": "شحال من لون فقوس قزح؟",
        "options": ["5", "6", "7", "8"],
        "answer": 2,
    },
    {
        "q": "ما هي أكبر دولة فالعالم من حيث المساحة؟",
        "options": ["الصين", "كندا", "روسيا", "الولايات المتحدة"],
        "answer": 2,
    },
    {
        "q": "أي مادة كتستعمل باش تصنع الزجاج؟",
        "options": ["الرمل", "الحديد", "الخشب", "الملح"],
        "answer": 0,
    },
]


# ------------------------------------------------------------------ أدوات
def _name(member: discord.abc.User) -> str:
    name = getattr(member, "display_name", member.name)
    return name[:24]


def _bar(count: int, total: int, width: int = 10) -> str:
    filled = round(count / total * width) if total else 0
    return "█" * filled + "░" * (width - filled)


def _result_lines(votes: dict[int, int], labels: list[str]) -> str:
    total = len(votes)
    if total == 0:
        return "ما صوّت حتى واحد 😴"
    counts = [0] * len(labels)
    for choice in votes.values():
        if 0 <= choice < len(counts):
            counts[choice] += 1
    lines = []
    for index, label in enumerate(labels):
        count = counts[index]
        percent = round(count / total * 100)
        lines.append(f"**{label}** — {count} صوت ({percent}%)\n`{_bar(count, total)}`")
    return "\n".join(lines)


class PartyGames(commands.Cog):
    """ألعاب جماعية تفاعلية بالضغط على الأزرار."""

    party = app_commands.Group(
        name="party",
        description="🎉 ألعاب جماعية: روليت، قنبلة، لو خيروك، كويز، تصويت",
    )

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.active: dict[int, str] = {}
        self._tasks: set[asyncio.Task[Any]] = set()

    # ------------------------------------------------------------ داخلي
    def _spawn(self, coro: Any) -> asyncio.Task[Any]:
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    def _claim(self, channel_id: int, kind: str) -> bool:
        if channel_id in self.active:
            return False
        self.active[channel_id] = kind
        return True

    def _release(self, channel_id: int) -> None:
        self.active.pop(channel_id, None)

    async def _busy(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(
            "⚠️ كاين لعبة خدامة فهاد القناة. ساليها قبل ما تبدا وحدة أخرى.",
            ephemeral=True,
        )

    async def _reward(self, user_id: int, amount: int) -> int:
        balance = await self.bot.db.add_coins(user_id, amount, config.STARTING_BALANCE)
        await self.bot.db.record_game(user_id, 0, amount)
        return balance

    async def cog_unload(self) -> None:
        for task in list(self._tasks):
            task.cancel()

    # ==================================================== 1) روليت الإقصاء
    @party.command(
        name="roulette",
        description="🎡 روليت الإقصاء — اختار رقمك، العجلة كتطير واحد واحد، آخر واحد كيربح",
    )
    @app_commands.checks.cooldown(1, 30.0, key=lambda i: i.user.id)
    async def roulette(self, interaction: discord.Interaction) -> None:
        if not self._claim(interaction.channel_id, "roulette"):  # type: ignore[arg-type]
            await self._busy(interaction)
            return
        view = RouletteLobby(self, interaction.user)
        await interaction.response.send_message(embed=view.embed(), view=view)
        view.message = await interaction.original_response()

    # ========================================================== 2) القنبلة
    @party.command(
        name="bomb",
        description="💣 القنبلة — عمّرها بسرعة ورميها لصاحبك قبل ما تنفجر",
    )
    @app_commands.checks.cooldown(1, 30.0, key=lambda i: i.user.id)
    async def bomb(self, interaction: discord.Interaction) -> None:
        if not self._claim(interaction.channel_id, "bomb"):  # type: ignore[arg-type]
            await self._busy(interaction)
            return
        view = BombLobby(self, interaction.user)
        await interaction.response.send_message(embed=view.embed(), view=view)
        view.message = await interaction.original_response()

    # ======================================================== 3) لو خيروك
    @party.command(name="wyr", description="🤔 لو خيروك — صوّت مع الجماعة على الاختيار الصعب")
    @app_commands.checks.cooldown(1, 30.0, key=lambda i: i.user.id)
    async def wyr(self, interaction: discord.Interaction) -> None:
        if not self._claim(interaction.channel_id, "wyr"):  # type: ignore[arg-type]
            await self._busy(interaction)
            return
        view = WYRView(self)
        await interaction.response.send_message(embed=view.embed(), view=view)
        view.message = await interaction.original_response()
        self._spawn(view.run())

    # ==================================================== 4) تحدي المعلومات
    @party.command(
        name="quiz", description="🧠 تحدي المعلومات — أول واحد كيعطي الجواب الصحيح كيربح"
    )
    @app_commands.checks.cooldown(1, 45.0, key=lambda i: i.user.id)
    async def quiz(self, interaction: discord.Interaction) -> None:
        if not self._claim(interaction.channel_id, "quiz"):  # type: ignore[arg-type]
            await self._busy(interaction)
            return
        view = QuizView(self)
        await interaction.response.send_message(embed=view.embed(), view=view)
        view.message = await interaction.original_response()
        self._spawn(view.run())

    # ========================================================== 5) تصويت
    @party.command(name="poll", description="📊 تصويت سريع بين الجماعة (2 حتى 4 اختيارات)")
    @app_commands.describe(
        question="السؤال",
        option1="الاختيار الأول",
        option2="الاختيار الثاني",
        option3="اختيار ثالث (اختياري)",
        option4="اختيار رابع (اختياري)",
    )
    @app_commands.checks.cooldown(1, 20.0, key=lambda i: i.user.id)
    async def poll(
        self,
        interaction: discord.Interaction,
        question: str,
        option1: str,
        option2: str,
        option3: str | None = None,
        option4: str | None = None,
    ) -> None:
        if not self._claim(interaction.channel_id, "poll"):  # type: ignore[arg-type]
            await self._busy(interaction)
            return
        options = [option1, option2]
        if option3:
            options.append(option3)
        if option4:
            options.append(option4)
        view = PollView(self, question[:250], options[:4])
        await interaction.response.send_message(embed=view.embed(), view=view)
        view.message = await interaction.original_response()
        self._spawn(view.run())


# ==================================================================== الروليت
class RouletteLobby(discord.ui.View):
    def __init__(self, cog: PartyGames, host: discord.abc.User) -> None:
        super().__init__(timeout=240)
        self.cog = cog
        self.host_id = host.id
        self.slots: dict[int, discord.abc.User] = {}
        self.started = False
        self.message: discord.Message | None = None
        for number in range(1, MAX_PLAYERS + 1):
            button = discord.ui.Button(
                label=str(number),
                style=discord.ButtonStyle.secondary,
                row=(number - 1) // 5,
            )
            button.callback = self._slot_callback(number)
            self.add_item(button)

        start = discord.ui.Button(
            label="▶️ بدء اللعبة", style=discord.ButtonStyle.success, row=4
        )
        start.callback = self._start
        self.add_item(start)

        cancel = discord.ui.Button(
            label="✖️ إلغاء", style=discord.ButtonStyle.danger, row=4
        )
        cancel.callback = self._cancel
        self.add_item(cancel)

    def _slot_callback(self, number: int) -> Any:
        async def callback(interaction: discord.Interaction) -> None:
            if self.started:
                await interaction.response.send_message(
                    "اللعبة بدات ديجا 🎡", ephemeral=True
                )
                return
            owner = self.slots.get(number)
            if owner is not None and owner.id != interaction.user.id:
                await interaction.response.send_message(
                    f"❌ الرقم **{number}** محجوز من **{_name(owner)}**. اختار رقم آخر.",
                    ephemeral=True,
                )
                return
            if owner is not None:
                self.slots.pop(number, None)
                await interaction.response.edit_message(embed=self.embed(), view=self)
                return

            for slot, member in list(self.slots.items()):
                if member.id == interaction.user.id:
                    self.slots.pop(slot, None)
            self.slots[number] = interaction.user
            await interaction.response.edit_message(embed=self.embed(), view=self)

        return callback

    def embed(self) -> discord.Embed:
        lines = []
        for number in sorted(self.slots):
            lines.append(f"`{number:>2}` — {_name(self.slots[number])}")
        roster = "\n".join(lines) if lines else "_ما دخل حتى واحد بعد..._"
        embed = discord.Embed(
            title="🎡 روليت الإقصاء",
            description=(
                "**كيفاش كتلعب:**\n"
                "1️⃣ كل واحد كيختار رقم من **1** حتى **20**.\n"
                "2️⃣ المضيف كيضغط **بدء اللعبة**.\n"
                "3️⃣ فكل جولة العجلة كتطير لاعب عشوائي.\n"
                "4️⃣ آخر واحد كيبقى فالقناة هو الرابح — **500 🪙**.\n\n"
                f"👥 **اللاعبين ({len(self.slots)}/{MAX_PLAYERS}):**\n{roster}"
            ),
            color=COLOR_INFO,
        )
        embed.set_footer(text="اضغط نفس الرقم باش تخرج • 2 لاعبين على الأقل")
        return embed

    async def _start(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.host_id:
            await interaction.response.send_message(
                "❌ غير اللي بدا اللعبة يقدر يبداها.", ephemeral=True
            )
            return
        if len(self.slots) < 2:
            await interaction.response.send_message(
                "❌ خاصك على الأقل **2 لاعبين** باش تبدا.", ephemeral=True
            )
            return
        if self.started:
            return
        self.started = True
        for child in self.children:
            child.disabled = True  # type: ignore[attr-defined]
        await interaction.response.defer()
        self.cog._spawn(self.run())

    async def _cancel(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.host_id:
            await interaction.response.send_message(
                "❌ غير اللي بدا اللعبة يقدر يلغيها.", ephemeral=True
            )
            return
        self.started = True
        for child in self.children:
            child.disabled = True  # type: ignore[attr-defined]
        self.stop()
        self.cog._release(interaction.channel_id)  # type: ignore[arg-type]
        embed = discord.Embed(
            title="🎡 روليت الإقصاء",
            description="✖️ تلغات اللعبة. بدا وحدة جديدة فاش تبغي!",
            color=COLOR_LOSE,
        )
        await interaction.response.edit_message(embed=embed, view=self)

    async def run(self) -> None:
        try:
            if self.message is None:
                return
            alive = list(self.slots.items())
            random.shuffle(alive)
            eliminated: list[str] = []
            round_no = 1
            while len(alive) > 1:
                embed = discord.Embed(
                    title=f"🎡 الجولة {round_no}",
                    description=(
                        f"**العجلة كتدور...** 🎡\n\n"
                        f"👥 باقي **{len(alive)}** لاعبين\n"
                        + (
                            "\n**خرجوا:**\n" + "\n".join(eliminated[-8:])
                            if eliminated
                            else ""
                        )
                    ),
                    color=COLOR_INFO,
                )
                await self.message.edit(embed=embed, view=self)
                await asyncio.sleep(1.5)
                index = random.randrange(len(alive))
                number, member = alive.pop(index)
                eliminated.append(f"`{number:>2}` — {_name(member)}")
                embed = discord.Embed(
                    title=f"🎡 الجولة {round_no} — طارت!",
                    description=(
                        f"☠️ **{_name(member)}** (رقم `{number}`) خرج من اللعبة!\n\n"
                        f"👥 باقي **{len(alive)}** لاعبين\n\n"
                        "**خرجوا:**\n" + "\n".join(eliminated[-8:])
                    ),
                    color=COLOR_LOSE,
                )
                await self.message.edit(embed=embed, view=self)
                await asyncio.sleep(1.4)
                round_no += 1

            if not alive:
                return
            number, winner = alive[0]
            balance = await self.cog._reward(winner.id, 500)
            embed = discord.Embed(
                title="🏆 روليت الإقصاء — عندنا رابح!",
                description=(
                    f"🎉 **{winner.mention}** (رقم `{number}`) هو آخر واحد وبقا!\n\n"
                    f"💰 ربح **{coins(500)}**\n"
                    f"👛 رصيدو دابا: **{coins(balance)}**\n\n"
                    "**الترتيب النهائي:**\n" + "\n".join(eliminated[-20:])
                ),
                color=COLOR_WIN,
            )
            self.stop()
            await self.message.edit(embed=embed, view=self)
        finally:
            if self.message is not None:
                self.cog._release(self.message.channel.id)

    async def on_timeout(self) -> None:
        if self.started:
            return
        for child in self.children:
            child.disabled = True  # type: ignore[attr-defined]
        if self.message is not None:
            self.cog._release(self.message.channel.id)
            embed = discord.Embed(
                title="🎡 روليت الإقصاء",
                description="⌛ انتهى الوقت. بدا لعبة جديدة من `/party roulette`.",
                color=COLOR_DARK,
            )
            try:
                await self.message.edit(embed=embed, view=self)
            except discord.HTTPException:
                pass


# ==================================================================== القنبلة
class BombLobby(discord.ui.View):
    def __init__(self, cog: PartyGames, host: discord.abc.User) -> None:
        super().__init__(timeout=180)
        self.cog = cog
        self.host_id = host.id
        self.players: dict[int, discord.abc.User] = {}
        self.started = False
        self.done = False
        self.holder: discord.abc.User | None = None
        self.message: discord.Message | None = None

    def embed(self) -> discord.Embed:
        lines = [f"• {_name(member)}" for member in self.players.values()]
        roster = "\n".join(lines) if lines else "_ما دخل حتى واحد بعد..._"
        embed = discord.Embed(
            title="💣 القنبلة",
            description=(
                "**كيفاش كتلعب:**\n"
                "1️⃣ دخل للعبة.\n"
                "2️⃣ المضيف كيبدا، والقنبلة كتطيح عند واحد عشوائي.\n"
                "3️⃣ اللي عندو القنبلة كيضغط الزر بسرعة ويرميها لواحد آخر.\n"
                "4️⃣ فاش كتنفجر، اللي عندو كيخسر والباقي كيربحو **100 🪙** لكل واحد.\n\n"
                f"👥 **اللاعبين ({len(self.players)}):**\n{roster}"
            ),
            color=COLOR_LOSE,
        )
        embed.set_footer(text="الوقت اللي كتشد فيه القنبلة سري 🔥")
        return embed

    @discord.ui.button(label="🎟️ دخول", style=discord.ButtonStyle.primary, row=0)
    async def join(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        if self.started:
            await interaction.response.send_message("اللعبة بدات ديجا 💣", ephemeral=True)
            return
        self.players[interaction.user.id] = interaction.user
        await interaction.response.edit_message(embed=self.embed(), view=self)

    @discord.ui.button(label="🚪 خروج", style=discord.ButtonStyle.secondary, row=0)
    async def leave(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        if self.started:
            return
        self.players.pop(interaction.user.id, None)
        await interaction.response.edit_message(embed=self.embed(), view=self)

    @discord.ui.button(label="▶️ بدء", style=discord.ButtonStyle.success, row=1)
    async def start(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        if interaction.user.id != self.host_id:
            await interaction.response.send_message(
                "❌ غير اللي بدا اللعبة يقدر يبداها.", ephemeral=True
            )
            return
        if len(self.players) < 2:
            await interaction.response.send_message(
                "❌ خاصك على الأقل **2 لاعبين**.", ephemeral=True
            )
            return
        if self.started:
            return
        self.started = True
        for child in self.children:
            child.disabled = True  # type: ignore[attr-defined]
        await interaction.response.defer()
        self.cog._spawn(self.run())

    @discord.ui.button(label="✖️ إلغاء", style=discord.ButtonStyle.danger, row=1)
    async def cancel(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        if interaction.user.id != self.host_id:
            await interaction.response.send_message(
                "❌ غير اللي بدا اللعبة يقدر يلغيها.", ephemeral=True
            )
            return
        self.done = True
        self.stop()
        self.cog._release(interaction.channel_id)  # type: ignore[arg-type]
        embed = discord.Embed(
            title="💣 القنبلة",
            description="✖️ تلغات اللعبة.",
            color=COLOR_DARK,
        )
        await interaction.response.edit_message(embed=embed, view=self)

    def _pass_button(self) -> discord.ui.Button:
        button = discord.ui.Button(
            label="💣 رمي القنبلة!", style=discord.ButtonStyle.danger, row=0
        )
        button.callback = self._pass  # type: ignore[method-assign]
        return button

    async def _pass(self, interaction: discord.Interaction) -> None:
        if self.done or self.holder is None:
            await interaction.response.send_message("سالاات اللعبة 💥", ephemeral=True)
            return
        if interaction.user.id != self.holder.id:
            await interaction.response.send_message(
                f"😅 القنبلة ماشي عندك، راه عند **{_name(self.holder)}**!", ephemeral=True
            )
            return
        others = [m for m in self.players.values() if m.id != interaction.user.id]
        if not others:
            return
        self.holder = random.choice(others)
        embed = discord.Embed(
            title="💣 القنبلة — شد راسك!",
            description=(
                f"🔥 القنبلة دابا عند **{self.holder.mention}**!\n\n"
                "اضغط الزر بسرعة ورميها لواحد آخر قبل ما تنفجر."
            ),
            color=COLOR_LOSE,
        )
        await interaction.response.edit_message(embed=embed, view=self)

    async def run(self) -> None:
        try:
            if self.message is None or not self.players:
                return
            self.clear_items()
            self.add_item(self._pass_button())
            self.holder = random.choice(list(self.players.values()))
            fuse = random.uniform(10.0, 28.0)
            embed = discord.Embed(
                title="💣 القنبلة — بدات!",
                description=(
                    f"🔥 القنبلة عند **{self.holder.mention}**!\n\n"
                    "رميها بسرعة لواحد آخر... ما تعرفش امتى غادي تنفجر 😈"
                ),
                color=COLOR_LOSE,
            )
            await self.message.edit(embed=embed, view=self)
            await asyncio.sleep(fuse)
            if self.done:
                return
            self.done = True
            for child in self.children:
                child.disabled = True  # type: ignore[attr-defined]
            loser = self.holder
            survivors = [m for m in self.players.values() if m.id != loser.id]
            for member in survivors:
                await self.cog._reward(member.id, 100)
            winners = "، ".join(member.mention for member in survivors[:10])
            embed = discord.Embed(
                title="💥 القنبلة طارت!",
                description=(
                    f"☠️ طلعت على **{loser.mention}** — خسر!\n\n"
                    f"🏆 الباقي ربحو **{coins(100)}** لكل واحد:\n{winners}"
                ),
                color=COLOR_WIN,
            )
            self.stop()
            await self.message.edit(embed=embed, view=self)
        finally:
            if self.message is not None:
                self.cog._release(self.message.channel.id)

    async def on_timeout(self) -> None:
        if self.started:
            return
        self.cog._release(self.message.channel.id) if self.message else None


# ================================================================== لو خيروك
class WYRView(discord.ui.View):
    def __init__(self, cog: PartyGames) -> None:
        super().__init__(timeout=None)
        self.cog = cog
        self.message: discord.Message | None = None
        self.question_index = 1
        self.votes: dict[int, int] = {}
        self.accepting = False
        self.option_a, self.option_b = WYR_QUESTIONS[0]

    @discord.ui.button(label="🅰️", style=discord.ButtonStyle.primary, row=0)
    async def vote_a(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self._vote(interaction, 0)

    @discord.ui.button(label="🅱️", style=discord.ButtonStyle.success, row=0)
    async def vote_b(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self._vote(interaction, 1)

    async def _vote(self, interaction: discord.Interaction, choice: int) -> None:
        if not self.accepting:
            await interaction.response.send_message(
                "⌛ فات الوقت ديال هاد السؤال.", ephemeral=True
            )
            return
        self.votes[interaction.user.id] = choice
        picked = self.option_a if choice == 0 else self.option_b
        await interaction.response.send_message(
            f"✅ تسجل صوتك على **{picked}**. شوف النتيجة من بعد!",
            ephemeral=True,
        )

    def embed(self, reveal: bool = False) -> discord.Embed:
        if not reveal:
            total = len(self.votes)
            return discord.Embed(
                title=f"🤔 لو خيروك — السؤال {self.question_index}/{len(WYR_QUESTIONS)}",
                description=(
                    f"## 🅰️ {self.option_a}\n\n**ولا**\n\n## 🅱️ {self.option_b}\n\n"
                    f"⏳ عندكم **20 ثانية** — صوّت بالزر تحت.\n"
                    f"👥 صوّتو: **{total}**"
                ),
                color=COLOR_INFO,
            )
        total = len(self.votes)
        counts = [0, 0]
        for value in self.votes.values():
            counts[value] += 1
        percent_a = round(counts[0] / total * 100) if total else 0
        percent_b = round(counts[1] / total * 100) if total else 0
        return discord.Embed(
            title=f"📊 النتيجة — السؤال {self.question_index}/{len(WYR_QUESTIONS)}",
            description=(
                f"🅰️ **{self.option_a}** — {counts[0]} ({percent_a}%)\n"
                f"`{_bar(counts[0], total)}`\n\n"
                f"🅱️ **{self.option_b}** — {counts[1]} ({percent_b}%)\n"
                f"`{_bar(counts[1], total)}`\n\n"
                f"👥 مجموع الأصوات: **{total}**"
            ),
            color=COLOR_WIN if counts[0] >= counts[1] else COLOR_LOSE,
        )

    async def run(self) -> None:
        try:
            if self.message is None:
                return
            for index, (option_a, option_b) in enumerate(WYR_QUESTIONS, start=1):
                self.question_index = index
                self.option_a, self.option_b = option_a, option_b
                self.votes.clear()
                self.accepting = True
                self.children[0].label = f"🅰️ {option_a}"[:80]  # type: ignore[attr-defined]
                self.children[1].label = f"🅱️ {option_b}"[:80]  # type: ignore[attr-defined]
                for child in self.children:
                    child.disabled = False  # type: ignore[attr-defined]
                await self.message.edit(embed=self.embed(), view=self)
                await asyncio.sleep(20)
                self.accepting = False
                for child in self.children:
                    child.disabled = True  # type: ignore[attr-defined]
                await self.message.edit(embed=self.embed(reveal=True), view=self)
                await asyncio.sleep(4)

            self.stop()
            embed = discord.Embed(
                title="🤔 لو خيروك — سالينا!",
                description="شكراً على المشاركة 😄 بدا جولة جديدة من `/party wyr`.",
                color=COLOR_DARK,
            )
            await self.message.edit(embed=embed, view=self)
        finally:
            if self.message is not None:
                self.cog._release(self.message.channel.id)

    async def on_timeout(self) -> None:
        if self.message is not None:
            self.cog._release(self.message.channel.id)


# ===================================================================== الكويز
class QuizView(discord.ui.View):
    def __init__(self, cog: PartyGames) -> None:
        super().__init__(timeout=None)
        self.cog = cog
        self.message: discord.Message | None = None
        self.questions = random.sample(QUIZ_BANK, 6)
        self.index = 0
        self.event = asyncio.Event()
        self.winner: discord.abc.User | None = None
        self.answered: set[int] = set()
        self.locked = True
        for slot in range(4):
            button = discord.ui.Button(
                label=f"اختيار {slot + 1}",
                style=discord.ButtonStyle.secondary,
                row=0,
                custom_id=f"quiz-{id(self)}-{slot}",
            )
            button.callback = self._option_callback(slot)
            self.add_item(button)

    def _option_callback(self, choice: int) -> Any:
        async def callback(interaction: discord.Interaction) -> None:
            question = self.questions[self.index]
            if self.locked:
                await interaction.response.send_message(
                    "⌛ السؤال سالا، تسنى السؤال الجاي.", ephemeral=True
                )
                return
            if interaction.user.id in self.answered:
                await interaction.response.send_message(
                    "صوّتّي ديجا فهاد السؤال 😅", ephemeral=True
                )
                return
            self.answered.add(interaction.user.id)
            if choice == question["answer"]:
                if self.winner is None:
                    self.winner = interaction.user
                    self.event.set()
                    await interaction.response.send_message(
                        "✅ **صحيح!** سبقت الجميع 🏆", ephemeral=True
                    )
                else:
                    await interaction.response.send_message(
                        "✅ صحيح، ولكن سبقك واحد 😅", ephemeral=True
                    )
            else:
                await interaction.response.send_message("❌ ماشي هي، جرّب مرة أخرى!", ephemeral=True)

        return callback

    def embed(self, reveal: bool = False, timed_out: bool = False) -> discord.Embed:
        question = self.questions[self.index]
        options = question["options"]
        lines = [f"**{index + 1}.** {option}" for index, option in enumerate(options)]
        if not reveal:
            return discord.Embed(
                title=f"🧠 تحدي المعلومات — {self.index + 1}/{len(self.questions)}",
                description=(
                    f"## {question['q']}\n\n" + "\n".join(lines) + "\n\n"
                    "⏳ أول واحد كيضغط الجواب الصحيح كيربح **150 🪙** — عندكم **18 ثانية**."
                ),
                color=COLOR_INFO,
            )
        answer = options[question["answer"]]
        if self.winner is not None:
            result = f"🏆 **{_name(self.winner)}** جاوب أول وجاب **{coins(150)}**!"
        elif timed_out:
            result = "⌛ سالا الوقت وما جاوب حتى واحد."
        else:
            result = "😅 ما جاوب حتى واحد."
        return discord.Embed(
            title=f"✅ الجواب — {self.index + 1}/{len(self.questions)}",
            description=(
                f"**{question['q']}**\n\n"
                f"الجواب الصحيح: **{answer}**\n\n{result}"
            ),
            color=COLOR_WIN,
        )

    async def run(self) -> None:
        try:
            if self.message is None:
                return
            for index in range(len(self.questions)):
                self.index = index
                self.event = asyncio.Event()
                self.winner = None
                self.answered.clear()
                self.locked = False
                question = self.questions[index]
                for slot, child in enumerate(self.children):
                    child.label = question["options"][slot][:80]  # type: ignore[attr-defined]
                    child.style = discord.ButtonStyle.secondary  # type: ignore[attr-defined]
                    child.disabled = False  # type: ignore[attr-defined]
                await self.message.edit(embed=self.embed(), view=self)

                timed_out = False
                try:
                    await asyncio.wait_for(self.event.wait(), timeout=18)
                except asyncio.TimeoutError:
                    timed_out = True
                self.locked = True

                if self.winner is not None:
                    await self.cog._reward(self.winner.id, 150)
                for slot, child in enumerate(self.children):
                    child.disabled = True  # type: ignore[attr-defined]
                    if slot == question["answer"]:
                        child.style = discord.ButtonStyle.success  # type: ignore[attr-defined]
                await self.message.edit(embed=self.embed(reveal=True, timed_out=timed_out), view=self)
                await asyncio.sleep(4)

            self.stop()
            embed = discord.Embed(
                title="🧠 تحدي المعلومات — سالا!",
                description="بدا جولة جديدة من `/party quiz` 🎯",
                color=COLOR_DARK,
            )
            await self.message.edit(embed=embed, view=self)
        finally:
            if self.message is not None:
                self.cog._release(self.message.channel.id)

    async def on_timeout(self) -> None:
        if self.message is not None:
            self.cog._release(self.message.channel.id)


# =================================================================== التصويت
class PollView(discord.ui.View):
    def __init__(self, cog: PartyGames, question: str, options: list[str]) -> None:
        super().__init__(timeout=None)
        self.cog = cog
        self.message: discord.Message | None = None
        self.question = question
        self.options = options
        self.votes: dict[int, int] = {}
        self.accepting = True
        for index, option in enumerate(options):
            button = discord.ui.Button(
                label=f"{index + 1}. {option}"[:80],
                style=discord.ButtonStyle.primary,
                row=0,
                custom_id=f"poll-{id(self)}-{index}",
            )
            button.callback = self._vote_callback(index)
            self.add_item(button)

    def _vote_callback(self, choice: int) -> Any:
        async def callback(interaction: discord.Interaction) -> None:
            if not self.accepting:
                await interaction.response.send_message("⌛ التصويت تسدّ.", ephemeral=True)
                return
            self.votes[interaction.user.id] = choice
            await interaction.response.send_message(
                f"✅ تسجل صوتك على **{self.options[choice]}**.", ephemeral=True
            )

        return callback

    def embed(self, reveal: bool = False) -> discord.Embed:
        if not reveal:
            lines = "\n".join(
                f"**{index + 1}.** {option}" for index, option in enumerate(self.options)
            )
            return discord.Embed(
                title="📊 تصويت",
                description=(
                    f"## {self.question}\n\n{lines}\n\n"
                    f"⏳ عندكم **30 ثانية** — صوّت بالزر تحت.\n"
                    f"👥 صوّتو: **{len(self.votes)}**"
                ),
                color=COLOR_INFO,
            )
        return discord.Embed(
            title="📊 النتيجة",
            description=f"## {self.question}\n\n{_result_lines(self.votes, self.options)}",
            color=COLOR_WIN,
        )

    async def run(self) -> None:
        try:
            if self.message is None:
                return
            await asyncio.sleep(30)
            self.accepting = False
            for child in self.children:
                child.disabled = True  # type: ignore[attr-defined]
            self.stop()
            await self.message.edit(embed=self.embed(reveal=True), view=self)
        finally:
            if self.message is not None:
                self.cog._release(self.message.channel.id)

    async def on_timeout(self) -> None:
        if self.message is not None:
            self.cog._release(self.message.channel.id)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(PartyGames(bot))
