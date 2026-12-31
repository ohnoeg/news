"""Core data models for the news dashboard pipeline.

All timestamps are timezone-aware and expressed in KST (Asia/Seoul).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Item:
    """A single collected news/content item, pre- and post-summarization."""

    title: str
    url: str
    source: str
    section: str
    published: datetime | None
    raw_summary: str
    body: str | None = None
    summary: str | None = None
    summary_limited: bool = False


@dataclass
class SourceStatus:
    """Health status of a single source for a given run (for the footer)."""

    name: str
    section: str
    ok: bool
    item_count: int
    error: str | None = None


@dataclass
class Section:
    """A named group of items (e.g. marketing/news/entertainment)."""

    key: str
    title: str
    items: list[Item] = field(default_factory=list)


@dataclass
class Digest:
    """The full output of a single pipeline run."""

    generated_at: datetime
    sections: list[Section] = field(default_factory=list)
    source_statuses: list[SourceStatus] = field(default_factory=list)
