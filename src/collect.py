"""Feed collection: RSS parsing, 24h filter, dedup by URL, per-source status.

All "now"/"published" timestamps are handled in KST (Asia/Seoul), never UTC.
"""

from __future__ import annotations

import calendar
import logging
from datetime import datetime, timedelta, timezone
from typing import Callable
from zoneinfo import ZoneInfo

import feedparser

from src.models import Item, SourceStatus

KST = ZoneInfo("Asia/Seoul")

logger = logging.getLogger(__name__)


def _struct_time_to_kst(struct_time) -> datetime | None:
    """feedparser normalizes parsed dates to a UTC time.struct_time; convert to KST."""

    if struct_time is None:
        return None
    timestamp = calendar.timegm(struct_time)
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).astimezone(KST)


def _entry_published(entry) -> datetime | None:
    struct_time = entry.get("published_parsed") or entry.get("updated_parsed")
    return _struct_time_to_kst(struct_time)


def _entry_summary(entry) -> str:
    return entry.get("summary") or entry.get("description") or ""


def _parse_source(
    source: dict, section: str, now_kst: datetime, fetch: Callable[[str], bytes | str]
) -> tuple[list[Item], SourceStatus]:
    """Fetch + parse a single source. Never raises: failures become SourceStatus(ok=False)."""

    # Read the source name up front only for error-labelling; a missing key is
    # tolerated here (falls back) and surfaces as a failed status below, never as
    # a KeyError escaping the run.
    name = source.get("name", "<unknown>")

    try:
        # Key access lives inside the try so a malformed source entry (missing
        # "name"/"url") degrades to SourceStatus(ok=False) like any other failure.
        name = source["name"]
        url = source["url"]

        raw = fetch(url)  # bytes (production) or str (tests) -- feedparser accepts both
        feed = feedparser.parse(raw)

        if feed.bozo and not feed.entries:
            raise feed.get("bozo_exception") or ValueError("unparseable feed")

        cutoff = now_kst - timedelta(hours=24)
        items: list[Item] = []
        skipped_no_date = 0
        for entry in feed.entries:
            published = _entry_published(entry)
            if published is None:
                skipped_no_date += 1
                continue
            if published < cutoff:
                continue
            items.append(
                Item(
                    title=entry.get("title", ""),
                    url=entry.get("link", ""),
                    source=name,
                    section=section,
                    published=published,
                    raw_summary=_entry_summary(entry),
                )
            )

        if skipped_no_date:
            logger.warning(
                "Source %r: skipped %d entr%s with missing/unparseable publish dates",
                name,
                skipped_no_date,
                "y" if skipped_no_date == 1 else "ies",
            )

        return items, SourceStatus(
            name=name, section=section, ok=True, item_count=len(items), error=None
        )
    except Exception as exc:  # noqa: BLE001 - one bad source must never break the rest
        return [], SourceStatus(
            name=name, section=section, ok=False, item_count=0, error=str(exc)
        )


def collect_section(
    sources: list[dict],
    section: str,
    now_kst: datetime,
    limit: int,
    fetch: Callable[[str], bytes | str],
) -> tuple[list[Item], list[SourceStatus]]:
    """Collect items for one section across its sources.

    - Fetches and parses each source independently (a broken feed or a fetch
      exception only fails that source's SourceStatus; others still proceed).
    - Keeps only items published within the last 24h of now_kst (KST).
    - Dedups by URL, sorts newest-first, and slices to `limit`.
    """

    all_items: list[Item] = []
    statuses: list[SourceStatus] = []

    for source in sources:
        items, status = _parse_source(source, section, now_kst, fetch)
        all_items.extend(items)
        statuses.append(status)

    deduped: dict[str, Item] = {}
    for item in all_items:
        deduped.setdefault(item.url, item)  # first occurrence wins

    sorted_items = sorted(deduped.values(), key=lambda item: item.published, reverse=True)

    # Per-source item_count should reflect what actually survived cross-source
    # dedup, not the raw pre-dedup count from that source alone.
    counts_by_source: dict[str, int] = {}
    for item in deduped.values():
        counts_by_source[item.source] = counts_by_source.get(item.source, 0) + 1

    statuses = [
        SourceStatus(
            name=status.name,
            section=status.section,
            ok=status.ok,
            item_count=counts_by_source.get(status.name, 0) if status.ok else 0,
            error=status.error,
        )
        for status in statuses
    ]

    return sorted_items[:limit], statuses
