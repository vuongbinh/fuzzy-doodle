"""Turning feed items into stored articles."""

import json
import time
import warnings
from collections.abc import Callable
from dataclasses import dataclass
from itertools import zip_longest


with warnings.catch_warnings():
    # urllib3 warns on import about SOCKS proxies, which are not used here.
    warnings.filterwarnings("ignore", message="SOCKS support")
    import trafilatura

from src.news.fetch import FeedItem, parse_feed
from src.news.store import Article, ArticleStore, article_id, canonical_url
from src.utils.helpers import setup_logger

logger = setup_logger("news.collect")


@dataclass
class CollectResult:
    added: int = 0
    skipped: int = 0
    failed: int = 0


def extract_article(html: bytes) -> tuple[str, str, str] | None:
    """Return (text, title, date) of the article in a page, text unchanged."""
    extracted = trafilatura.extract(html, output_format="json", with_metadata=True)
    if not extracted:
        return None
    data = json.loads(extracted)
    text = data.get("text") or ""
    if not text.strip():
        return None
    return text, data.get("title") or "", data.get("date") or ""


def collect(
    feeds: list[dict],
    limit: int,
    store: ArticleStore,
    get: Callable[[str, tuple[str, ...]], bytes | None],
    min_chars: int,
    delay: float,
    sleep: Callable[[float], None] = time.sleep,
    extract: Callable[[bytes], tuple[str, str, str] | None] = extract_article,
) -> CollectResult:
    """Add up to `limit` new articles, taking the feeds in turn."""
    result = CollectResult()
    requests = 0

    def request(url: str, domains: tuple[str, ...]) -> bytes | None:
        nonlocal requests
        if requests:
            sleep(delay)
        requests += 1
        return get(url, domains)

    per_feed: list[list[FeedItem]] = []
    for feed in feeds:
        domains = tuple(feed["domains"])
        body = request(feed["url"], domains)
        items = parse_feed(body, feed["outlet"], domains) if body else []
        if not items:
            logger.warning(f"No articles from feed: {feed['url']}")
            result.failed += 1
        per_feed.append(items)

    in_turn = (item for row in zip_longest(*per_feed) for item in row if item)
    for item in in_turn:
        if result.added >= limit:
            break
        if store.has_url(item.url) or store.is_skipped(item.url):
            continue
        body = request(item.url, item.domains)
        if body is None:
            result.failed += 1
            continue
        try:
            extracted = extract(body)
        except Exception as error:  # a broken page must not stop the run
            logger.warning(f"Could not read {item.url}: {error}")
            result.failed += 1
            continue
        if extracted is None or len(extracted[0]) < min_chars:
            store.mark_skipped(item.url)
            result.skipped += 1
            continue
        text, title, date = extracted
        added = store.add(
            Article(
                id=article_id(item.url),
                url=canonical_url(item.url),
                title=item.title or title or item.url,
                outlet=item.outlet,
                published=item.published or date,
                text=text,
            )
        )
        result.added += added
    return result
