import aiosqlite
import asyncio
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "mentions.db"


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS mentions (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker      TEXT    NOT NULL,
                company     TEXT    NOT NULL,
                match_type  TEXT    NOT NULL,
                subreddit   TEXT    NOT NULL,
                post_type   TEXT    NOT NULL,
                url         TEXT,
                snippet     TEXT,
                ts          INTEGER NOT NULL
            )
        """)
        await db.execute("CREATE INDEX IF NOT EXISTS idx_ticker ON mentions(ticker)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_ts     ON mentions(ts)")
        await db.commit()


async def insert_mention(
    ticker: str, company: str, match_type: str,
    subreddit: str, post_type: str, url: str, snippet: str
):
    ts = int(datetime.now(timezone.utc).timestamp())
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO mentions
               (ticker, company, match_type, subreddit, post_type, url, snippet, ts)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (ticker, company, match_type, subreddit, post_type, url, snippet, ts),
        )
        await db.commit()


async def get_top_tickers(hours: int = 24, limit: int = 20) -> list[dict]:
    cutoff = int(datetime.now(timezone.utc).timestamp()) - hours * 3600
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT ticker, company, COUNT(*) as count
               FROM mentions WHERE ts >= ?
               GROUP BY ticker ORDER BY count DESC LIMIT ?""",
            (cutoff, limit),
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def get_mention_history(ticker: str, hours: int = 24) -> list[dict]:
    """Returns hourly mention counts for a ticker over the given window."""
    cutoff = int(datetime.now(timezone.utc).timestamp()) - hours * 3600
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT (ts / 3600) * 3600 as hour_ts, COUNT(*) as count
               FROM mentions WHERE ticker = ? AND ts >= ?
               GROUP BY hour_ts ORDER BY hour_ts""",
            (ticker, cutoff),
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def get_recent_mentions(limit: int = 50) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT ticker, company, subreddit, post_type, url, snippet, ts
               FROM mentions ORDER BY ts DESC LIMIT ?""",
            (limit,),
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def get_total_count(hours: int = 24) -> int:
    cutoff = int(datetime.now(timezone.utc).timestamp()) - hours * 3600
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT COUNT(*) FROM mentions WHERE ts >= ?", (cutoff,)
        ) as cur:
            row = await cur.fetchone()
            return row[0] if row else 0
