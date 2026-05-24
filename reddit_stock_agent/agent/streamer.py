import asyncio
import logging
import os
import threading
from dataclasses import dataclass
from typing import Callable

import praw

from .detector import detect_mentions
from .tickers import load_tickers

logger = logging.getLogger(__name__)


@dataclass
class MentionEvent:
    ticker: str
    company: str
    match_type: str
    subreddit: str
    post_type: str   # "submission" | "comment"
    url: str
    snippet: str


class RedditStreamer:
    def __init__(self, on_mention: Callable[[MentionEvent], None]):
        self.on_mention = on_mention
        self.tickers: dict[str, str] = {}
        self._stop = threading.Event()

    def start(self):
        """Load tickers then stream in a background thread."""
        self.tickers = load_tickers()
        logger.info(f"Watching {len(self.tickers)} tickers")
        thread = threading.Thread(target=self._run, daemon=True)
        thread.start()

    def stop(self):
        self._stop.set()

    def _build_reddit(self) -> praw.Reddit:
        return praw.Reddit(
            client_id=os.environ["REDDIT_CLIENT_ID"],
            client_secret=os.environ["REDDIT_CLIENT_SECRET"],
            user_agent=os.getenv("REDDIT_USER_AGENT", "StockMentionAgent/1.0"),
            username=os.getenv("REDDIT_USERNAME") or None,
            password=os.getenv("REDDIT_PASSWORD") or None,
        )

    def _process_text(self, text: str, subreddit: str, post_type: str, url: str):
        for mention in detect_mentions(text, self.tickers):
            self.on_mention(MentionEvent(
                ticker=mention.ticker,
                company=mention.company,
                match_type=mention.match_type,
                subreddit=subreddit,
                post_type=post_type,
                url=url,
                snippet=mention.snippet,
            ))

    def _run(self):
        while not self._stop.is_set():
            try:
                reddit = self._build_reddit()
                subreddit = reddit.subreddit("all")
                logger.info("Connected to Reddit — streaming r/all")

                # Interleave submission and comment streams
                streams = [
                    subreddit.stream.submissions(pause_after=0, skip_existing=True),
                    subreddit.stream.comments(pause_after=0, skip_existing=True),
                ]
                stream_meta = [
                    ("submission", lambda s: f"https://reddit.com{s.permalink}", lambda s: f"{s.title} {s.selftext}"),
                    ("comment",    lambda c: f"https://reddit.com{c.permalink}", lambda c: c.body),
                ]

                while not self._stop.is_set():
                    for stream, (post_type, url_fn, text_fn) in zip(streams, stream_meta):
                        item = next(stream)
                        if item is None:
                            continue
                        try:
                            self._process_text(
                                text_fn(item),
                                str(item.subreddit),
                                post_type,
                                url_fn(item),
                            )
                        except Exception as e:
                            logger.debug(f"Error processing item: {e}")

            except KeyboardInterrupt:
                break
            except Exception as e:
                if not self._stop.is_set():
                    logger.warning(f"Stream error, reconnecting in 10s: {e}")
                    self._stop.wait(10)
