import os
import aiosqlite
from datetime import datetime, timedelta, timezone

from app.config import config


def _ensure_dir() -> None:
    parent = os.path.dirname(config.db_path)
    if parent:
        os.makedirs(parent, exist_ok=True)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    telegram_id INTEGER PRIMARY KEY,
    username TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS subscriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_id INTEGER NOT NULL UNIQUE,
    plan_id TEXT,
    expires_at TEXT,
    status TEXT NOT NULL DEFAULT 'inactive',
    config TEXT,
    FOREIGN KEY (telegram_id) REFERENCES users (telegram_id)
);

CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_id INTEGER NOT NULL,
    plan_id TEXT NOT NULL,
    stars INTEGER NOT NULL,
    charge_id TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    FOREIGN KEY (telegram_id) REFERENCES users (telegram_id)
);

CREATE TABLE IF NOT EXISTS pending_payments (
    transaction_id TEXT PRIMARY KEY,
    telegram_id INTEGER NOT NULL,
    plan_id TEXT NOT NULL,
    amount REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING',
    created_at TEXT NOT NULL,
    FOREIGN KEY (telegram_id) REFERENCES users (telegram_id)
);
"""


def now() -> datetime:
    return datetime.now(timezone.utc)


def fmt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def parse(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)


async def init_db() -> None:
    _ensure_dir()
    async with aiosqlite.connect(config.db_path, timeout=30) as db:
        await db.execute("PRAGMA journal_mode=WAL")
        await db.executescript(SCHEMA)
        for stmt in (
            "ALTER TABLE users ADD COLUMN trial_used INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE users ADD COLUMN referrer_id INTEGER",
            "ALTER TABLE users ADD COLUMN bonus_balance REAL NOT NULL DEFAULT 0",
        ):
            try:
                await db.execute(stmt)
            except aiosqlite.OperationalError:
                pass
        await db.commit()


async def upsert_user(telegram_id: int, username: str | None) -> None:
    async with aiosqlite.connect(config.db_path, timeout=30) as db:
        await db.execute(
            """
            INSERT INTO users (telegram_id, username, created_at)
            VALUES (?, ?, ?)
            ON CONFLICT(telegram_id) DO UPDATE SET username = excluded.username
            """,
            (telegram_id, username, fmt(now())),
        )
        await db.commit()


async def record_payment(telegram_id: int, plan_id: str, stars: int, charge_id: str) -> None:
    async with aiosqlite.connect(config.db_path, timeout=30) as db:
        await db.execute(
            "INSERT INTO payments (telegram_id, plan_id, stars, charge_id, created_at) VALUES (?, ?, ?, ?, ?)",
            (telegram_id, plan_id, stars, charge_id, fmt(now())),
        )
        await db.commit()


async def activate_subscription(telegram_id: int, plan_id: str, days: int, config_value: str) -> str:
    async with aiosqlite.connect(config.db_path, timeout=30) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM subscriptions WHERE telegram_id = ?", (telegram_id,))
        row = await cur.fetchone()
        base = now()
        if row and row["status"] == "active" and row["expires_at"]:
            expires = parse(row["expires_at"])
            if expires > base:
                base = expires
        expires_at = fmt(base + timedelta(days=days))
        await db.execute(
            """
            INSERT INTO subscriptions (telegram_id, plan_id, expires_at, status, config)
            VALUES (?, ?, ?, 'active', ?)
            ON CONFLICT(telegram_id) DO UPDATE SET
                plan_id = excluded.plan_id,
                expires_at = excluded.expires_at,
                status = 'active',
                config = excluded.config
            """,
            (telegram_id, plan_id, expires_at, config_value),
        )
        await db.commit()
    return expires_at


async def update_subscription_config(telegram_id: int, config_value: str) -> None:
    async with aiosqlite.connect(config.db_path, timeout=30) as db:
        await db.execute(
            "UPDATE subscriptions SET config = ? WHERE telegram_id = ?",
            (config_value, telegram_id),
        )
        await db.commit()


async def trial_used(telegram_id: int) -> bool:
    async with aiosqlite.connect(config.db_path, timeout=30) as db:
        cur = await db.execute("SELECT trial_used FROM users WHERE telegram_id = ?", (telegram_id,))
        row = await cur.fetchone()
        return bool(row and row[0])


async def mark_trial_used(telegram_id: int) -> None:
    async with aiosqlite.connect(config.db_path, timeout=30) as db:
        await db.execute("UPDATE users SET trial_used = 1 WHERE telegram_id = ?", (telegram_id,))
        await db.commit()


async def create_pending_payment(transaction_id: str, telegram_id: int, plan_id: str, amount: float) -> None:
    async with aiosqlite.connect(config.db_path, timeout=30) as db:
        await db.execute(
            "INSERT OR IGNORE INTO pending_payments (transaction_id, telegram_id, plan_id, amount, status, created_at) VALUES (?, ?, ?, ?, 'PENDING', ?)",
            (transaction_id, telegram_id, plan_id, amount, fmt(now())),
        )
        await db.commit()


async def get_pending_payment(transaction_id: str) -> dict | None:
    async with aiosqlite.connect(config.db_path, timeout=30) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM pending_payments WHERE transaction_id = ?", (transaction_id,))
        row = await cur.fetchone()
        return dict(row) if row else None


async def set_pending_status(transaction_id: str, status: str) -> bool:
    async with aiosqlite.connect(config.db_path, timeout=30) as db:
        cur = await db.execute(
            "UPDATE pending_payments SET status = ? WHERE transaction_id = ? AND status != ?",
            (status, transaction_id, status),
        )
        await db.commit()
        return cur.rowcount > 0


async def set_referrer(telegram_id: int, referrer_id: int) -> bool:
    async with aiosqlite.connect(config.db_path, timeout=30) as db:
        cur = await db.execute(
            "UPDATE users SET referrer_id = ? WHERE telegram_id = ? AND referrer_id IS NULL",
            (referrer_id, telegram_id),
        )
        await db.commit()
        return cur.rowcount > 0


async def add_bonus(telegram_id: int, amount: float) -> float:
    async with aiosqlite.connect(config.db_path, timeout=30) as db:
        await db.execute(
            "UPDATE users SET bonus_balance = bonus_balance + ? WHERE telegram_id = ?",
            (amount, telegram_id),
        )
        await db.commit()
        cur = await db.execute("SELECT bonus_balance FROM users WHERE telegram_id = ?", (telegram_id,))
        row = await cur.fetchone()
        return float(row[0]) if row else 0.0


async def list_referrals(telegram_id: int) -> list[dict]:
    async with aiosqlite.connect(config.db_path, timeout=30) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """
            SELECT u.telegram_id, u.username, u.created_at,
                   (EXISTS(SELECT 1 FROM payments p WHERE p.telegram_id = u.telegram_id)
                    OR EXISTS(SELECT 1 FROM pending_payments pp
                              WHERE pp.telegram_id = u.telegram_id AND pp.status = 'CONFIRMED')) AS paid
            FROM users u WHERE u.referrer_id = ?
            ORDER BY u.created_at DESC
            """,
            (telegram_id,),
        )
        return [dict(r) for r in await cur.fetchall()]


async def get_user(telegram_id: int) -> dict | None:
    async with aiosqlite.connect(config.db_path, timeout=30) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE telegram_id = ?", (telegram_id,))
        row = await cur.fetchone()
        return dict(row) if row else None


async def get_subscription(telegram_id: int) -> dict | None:
    async with aiosqlite.connect(config.db_path, timeout=30) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM subscriptions WHERE telegram_id = ?", (telegram_id,))
        row = await cur.fetchone()
        if not row:
            return None
        sub = dict(row)
        if sub["expires_at"]:
            sub["expired"] = parse(sub["expires_at"]) <= now()
        else:
            sub["expired"] = True
        return sub
