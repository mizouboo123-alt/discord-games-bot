"""طبقة قاعدة البيانات (SQLite عبر aiosqlite).

كل عمليات الرصيد الحرجة (خصم، إضافة) تتم داخل قفل واحد وباستعلامات ذرية،
حتى لا يصير «تبييض» أو خصم مزدوج عند إرسال أوامر متزامنة.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id      INTEGER PRIMARY KEY,
    balance      INTEGER NOT NULL DEFAULT 0,
    last_daily   REAL,
    games_played INTEGER NOT NULL DEFAULT 0,
    games_won    INTEGER NOT NULL DEFAULT 0,
    total_won    INTEGER NOT NULL DEFAULT 0,
    total_lost   INTEGER NOT NULL DEFAULT 0,
    created_at   REAL NOT NULL DEFAULT (strftime('%s', 'now'))
);
CREATE INDEX IF NOT EXISTS idx_users_balance ON users (balance DESC);
"""


class Database:
    def __init__(self, path: str = "bot.db") -> None:
        self.path = path
        self._conn: aiosqlite.Connection | None = None
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------- اتصال
    async def connect(self) -> None:
        self._conn = await aiosqlite.connect(self.path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.execute("PRAGMA journal_mode = WAL")
        await self._conn.execute("PRAGMA synchronous = NORMAL")
        await self._conn.executescript(SCHEMA)
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("قاعدة البيانات غير متصلة — نادِ connect() أولاً.")
        return self._conn

    # ------------------------------------------------------------- داخلي
    async def _fetchone(self, sql: str, params: tuple[Any, ...] = ()) -> aiosqlite.Row | None:
        cur = await self.conn.execute(sql, params)
        row = await cur.fetchone()
        await cur.close()
        return row

    async def _ensure_user_nolock(self, user_id: int, starting_balance: int) -> None:
        await self.conn.execute(
            "INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, ?)",
            (user_id, starting_balance),
        )

    # ------------------------------------------------------------- أعضاء
    async def ensure_user(self, user_id: int, starting_balance: int) -> None:
        async with self._lock:
            await self._ensure_user_nolock(user_id, starting_balance)
            await self.conn.commit()

    async def get_user(self, user_id: int, starting_balance: int) -> dict[str, Any]:
        await self.ensure_user(user_id, starting_balance)
        row = await self._fetchone("SELECT * FROM users WHERE user_id = ?", (user_id,))
        return dict(row) if row else {}

    async def get_balance(self, user_id: int, starting_balance: int) -> int:
        user = await self.get_user(user_id, starting_balance)
        return int(user.get("balance", 0))

    # ------------------------------------------------------------- الرصيد
    async def try_deduct(self, user_id: int, amount: int, starting_balance: int) -> int | None:
        """يخصم المبلغ إذا كان الرصيد كافياً، ويرجّع الرصيد الجديد أو ``None``."""
        async with self._lock:
            await self._ensure_user_nolock(user_id, starting_balance)
            cur = await self.conn.execute(
                "UPDATE users SET balance = balance - ? WHERE user_id = ? AND balance >= ?",
                (amount, user_id, amount),
            )
            changed = cur.rowcount > 0
            await cur.close()
            await self.conn.commit()
            if not changed:
                return None

            row = await self._fetchone("SELECT balance FROM users WHERE user_id = ?", (user_id,))
            return int(row["balance"]) if row else None

    async def add_coins(self, user_id: int, amount: int, starting_balance: int) -> int:
        """يضيف مبلغاً ويرجّع الرصيد الجديد."""
        async with self._lock:
            await self._ensure_user_nolock(user_id, starting_balance)
            await self.conn.execute(
                "UPDATE users SET balance = balance + ? WHERE user_id = ?",
                (amount, user_id),
            )
            await self.conn.commit()
            row = await self._fetchone("SELECT balance FROM users WHERE user_id = ?", (user_id,))
            return int(row["balance"]) if row else 0

    async def set_balance(self, user_id: int, amount: int, starting_balance: int) -> int:
        async with self._lock:
            await self._ensure_user_nolock(user_id, starting_balance)
            await self.conn.execute(
                "UPDATE users SET balance = ? WHERE user_id = ?", (max(0, amount), user_id)
            )
            await self.conn.commit()
            return max(0, amount)

    # --------------------------------------------------------- الهدية اليومية
    async def claim_daily(
        self, user_id: int, amount: int, cooldown: int, starting_balance: int
    ) -> tuple[bool, int, int]:
        """يحاول استلام الهدية اليومية.

        يرجّع ``(هل نجح؟, المبلغ أو الثواني المتبقية, الرصيد الحالي)``.
        """
        async with self._lock:
            await self._ensure_user_nolock(user_id, starting_balance)
            row = await self._fetchone(
                "SELECT balance, last_daily FROM users WHERE user_id = ?", (user_id,)
            )
            if row is None:
                return False, cooldown, 0

            now = time.time()
            last = row["last_daily"]
            if last is not None and now - float(last) < cooldown:
                remaining = int(cooldown - (now - float(last))) + 1
                return False, remaining, int(row["balance"])

            new_balance = int(row["balance"]) + amount
            await self.conn.execute(
                "UPDATE users SET balance = ?, last_daily = ? WHERE user_id = ?",
                (new_balance, now, user_id),
            )
            await self.conn.commit()
            return True, amount, new_balance

    # --------------------------------------------------------- الإحصائيات
    async def record_game(self, user_id: int, bet: int, payout: int) -> None:
        """يسجّل نتيجة جولة: عدد الألعاب، مرات الفوز، إجمالي الربح/الخسارة."""
        won = payout > bet
        net = payout - bet
        async with self._lock:
            await self.conn.execute(
                """
                UPDATE users
                SET games_played = games_played + 1,
                    games_won    = games_won + ?,
                    total_won    = total_won + ?,
                    total_lost   = total_lost + ?
                WHERE user_id = ?
                """,
                (int(won), max(net, 0), max(-net, 0), user_id),
            )
            await self.conn.commit()

    async def top_users(self, limit: int = 10) -> list[dict[str, Any]]:
        cur = await self.conn.execute(
            "SELECT user_id, balance FROM users ORDER BY balance DESC LIMIT ?", (limit,)
        )
        rows = await cur.fetchall()
        await cur.close()
        return [dict(row) for row in rows]
