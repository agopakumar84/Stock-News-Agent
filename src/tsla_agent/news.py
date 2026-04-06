from __future__ import annotations

import hashlib
from typing import Iterable
from urllib.parse import quote_plus

import feedparser

from .models import NewsItem


DEFAULT_QUERIES = [
    "TSLA stock",
    "Tesla stock",
    "Tesla earnings",
    "Tesla deliveries",
]


def _story_id(title: str, link: str) -> str:
    raw = f"{title}|{link}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _feed_url(query: str) -> str:
    encoded_query = quote_plus(f"{query} when:1d")
    return f"https://news.google.com/rss/search?q={encoded_query}&hl=en-US&gl=US&ceid=US:en"


def fetch_news(queries: Iterable[str] = DEFAULT_QUERIES) -> list[NewsItem]:
    items: list[NewsItem] = []
    seen_ids: set[str] = set()

    for query in queries:
        feed = feedparser.parse(_feed_url(query))
        for entry in feed.entries:
            title = entry.get("title", "").strip()
            link = entry.get("link", "").strip()
            if not title or not link:
                continue

            story_id = _story_id(title, link)
            if story_id in seen_ids:
                continue

            source = ""
            if entry.get("source") and entry.source.get("title"):
                source = str(entry.source.title)

            items.append(
                NewsItem(
                    story_id=story_id,
                    title=title,
                    link=link,
                    source=source or "Unknown source",
                    published=entry.get("published", "Unknown date"),
                    query=query,
                )
            )
            seen_ids.add(story_id)

    items.sort(key=lambda item: (item.published, item.title), reverse=True)
    return items
