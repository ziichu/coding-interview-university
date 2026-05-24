import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


def _check_env():
    missing = [v for v in ("REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET") if not os.getenv(v)]
    if missing:
        logger.error(
            f"Missing environment variables: {', '.join(missing)}\n"
            "Copy .env.example → .env and fill in your Reddit API credentials.\n"
            "Get them at: https://www.reddit.com/prefs/apps"
        )
        sys.exit(1)


if __name__ == "__main__":
    _check_env()

    import uvicorn
    from agent.streamer import RedditStreamer
    from api.server import on_mention_sync

    streamer = RedditStreamer(on_mention=on_mention_sync)
    streamer.start()

    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))

    logger.info(f"Dashboard → http://localhost:{port}")
    uvicorn.run(
        "api.server:app",
        host=host,
        port=port,
        log_level="warning",
    )
