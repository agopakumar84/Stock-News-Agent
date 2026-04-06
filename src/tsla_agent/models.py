from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class NewsItem:
    story_id: str
    title: str
    link: str
    source: str
    published: str
    query: str
