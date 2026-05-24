import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Query
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles

from agent.database import (
    init_db, insert_mention,
    get_top_tickers, get_mention_history,
    get_recent_mentions, get_total_count,
)
from agent.streamer import MentionEvent

logger = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).parent.parent / "static"

app = FastAPI(title="Stock Reddit Mention Agent")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# ── WebSocket connection manager ──────────────────────────────────────────────

class ConnectionManager:
    def __init__(self):
        self._clients: list[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self._clients.append(ws)
        logger.info(f"WS client connected. Total: {len(self._clients)}")

    def disconnect(self, ws: WebSocket):
        self._clients.remove(ws)
        logger.info(f"WS client disconnected. Total: {len(self._clients)}")

    async def broadcast(self, data: dict):
        dead = []
        for client in self._clients:
            try:
                await client.send_json(data)
            except Exception:
                dead.append(client)
        for c in dead:
            self._clients.remove(c)


manager = ConnectionManager()


# ── Called by the streamer thread (via asyncio) ───────────────────────────────

_loop: Optional[asyncio.AbstractEventLoop] = None


def set_event_loop(loop: asyncio.AbstractEventLoop):
    global _loop
    _loop = loop


def on_mention_sync(event: MentionEvent):
    """Bridge from the sync streamer thread into async land."""
    if _loop is None:
        return
    asyncio.run_coroutine_threadsafe(_on_mention_async(event), _loop)


async def _on_mention_async(event: MentionEvent):
    ts = int(datetime.now(timezone.utc).timestamp())
    await insert_mention(
        event.ticker, event.company, event.match_type,
        event.subreddit, event.post_type, event.url, event.snippet,
    )
    payload = {
        "type": "mention",
        "ticker": event.ticker,
        "company": event.company,
        "match_type": event.match_type,
        "subreddit": event.subreddit,
        "post_type": event.post_type,
        "url": event.url,
        "snippet": event.snippet,
        "ts": ts,
    }
    await manager.broadcast(payload)


# ── REST endpoints ────────────────────────────────────────────────────────────

@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/top")
async def top_tickers(hours: int = Query(24, ge=1, le=168)):
    return await get_top_tickers(hours=hours)


@app.get("/api/history/{ticker}")
async def ticker_history(ticker: str, hours: int = Query(24, ge=1, le=168)):
    return await get_mention_history(ticker.upper(), hours=hours)


@app.get("/api/recent")
async def recent_mentions(limit: int = Query(50, ge=1, le=200)):
    return await get_recent_mentions(limit=limit)


@app.get("/api/stats")
async def stats(hours: int = Query(24, ge=1, le=168)):
    total = await get_total_count(hours=hours)
    top = await get_top_tickers(hours=hours, limit=1)
    return {
        "total_mentions": total,
        "top_ticker": top[0] if top else None,
        "window_hours": hours,
    }


# ── WebSocket endpoint ────────────────────────────────────────────────────────

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await manager.connect(ws)
    try:
        # Send recent data immediately on connect
        recent = await get_recent_mentions(limit=30)
        await ws.send_json({"type": "init", "recent": recent})
        while True:
            # Keep alive — client can send pings
            await ws.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(ws)


# ── Startup / shutdown ────────────────────────────────────────────────────────

@app.on_event("startup")
async def startup():
    await init_db()
    set_event_loop(asyncio.get_event_loop())
    logger.info("Database ready")
