"""Tests for src.collect: collect_section (RSS parse, 24h filter, dedup, limit, status)."""

from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from src.collect import collect_section
from src.models import Item, SourceStatus

KST = ZoneInfo("Asia/Seoul")
FIXTURES_DIR = Path(__file__).parent / "fixtures"

NOW_KST = datetime(2026, 12, 31, 12, 0, 0, tzinfo=KST)

FEED_OK = (FIXTURES_DIR / "feed_ok.xml").read_text(encoding="utf-8")
FEED_BROKEN = (FIXTURES_DIR / "feed_broken.xml").read_text(encoding="utf-8")

GOOD_URL = "https://feeds.example.com/good"
BROKEN_URL = "https://feeds.example.com/broken"
BOOM_URL = "https://feeds.example.com/boom"


def make_fetch(mapping):
    """Build a fake fetch(url) -> str using a {url: content} mapping.

    If the mapped value is an Exception instance, fetch raises it instead.
    """

    def fetch(url: str) -> str:
        value = mapping[url]
        if isinstance(value, Exception):
            raise value
        return value

    return fetch


def test_parses_items_within_24h():
    sources = [{"name": "Good Source", "url": GOOD_URL}]
    fetch = make_fetch({GOOD_URL: FEED_OK})

    items, statuses = collect_section(sources, "news", NOW_KST, limit=100, fetch=fetch)

    # 9 raw entries - 1 duplicate URL - 1 older-than-24h entry = 7 unique, fresh items.
    assert len(items) == 7
    for item in items:
        assert isinstance(item, Item)
        assert item.section == "news"
        assert item.source == "Good Source"
        assert item.published is not None
        assert item.published.tzinfo is not None
        assert item.published.utcoffset() == timedelta(hours=9)
        assert item.published >= NOW_KST - timedelta(hours=24)

    assert len(statuses) == 1
    assert statuses[0] == SourceStatus(
        name="Good Source", section="news", ok=True, item_count=7, error=None
    )


def test_drops_older_than_24h():
    sources = [{"name": "Good Source", "url": GOOD_URL}]
    fetch = make_fetch({GOOD_URL: FEED_OK})

    items, _ = collect_section(sources, "news", NOW_KST, limit=100, fetch=fetch)

    urls = {item.url for item in items}
    assert "https://example.com/item-old" not in urls


def test_dedup_by_url():
    sources = [{"name": "Good Source", "url": GOOD_URL}]
    fetch = make_fetch({GOOD_URL: FEED_OK})

    items, _ = collect_section(sources, "news", NOW_KST, limit=100, fetch=fetch)

    urls = [item.url for item in items]
    assert urls.count("https://example.com/item1") == 1


def test_respects_limit():
    sources = [{"name": "Good Source", "url": GOOD_URL}]
    fetch = make_fetch({GOOD_URL: FEED_OK})

    items, statuses = collect_section(sources, "news", NOW_KST, limit=6, fetch=fetch)

    assert len(items) == 6
    # Sorted newest-first.
    for earlier, later in zip(items, items[1:]):
        assert earlier.published >= later.published
    # item_count on the status reflects what this source actually contributed
    # pre-slice-or-post-slice is an implementation detail; just ensure it's sane.
    assert statuses[0].ok is True


def test_broken_feed_marks_source_failed():
    sources = [
        {"name": "Good Source", "url": GOOD_URL},
        {"name": "Broken Source", "url": BROKEN_URL},
    ]
    fetch = make_fetch({GOOD_URL: FEED_OK, BROKEN_URL: FEED_BROKEN})

    items, statuses = collect_section(sources, "news", NOW_KST, limit=100, fetch=fetch)

    # Good source items still come through untouched.
    assert len(items) == 7
    assert all(item.source == "Good Source" for item in items)

    by_name = {status.name: status for status in statuses}
    assert by_name["Good Source"].ok is True
    assert by_name["Good Source"].error is None

    assert by_name["Broken Source"].ok is False
    assert by_name["Broken Source"].error is not None
    assert by_name["Broken Source"].item_count == 0


def test_fetch_exception_marks_source_failed():
    sources = [
        {"name": "Boom Source", "url": BOOM_URL},
        {"name": "Good Source", "url": GOOD_URL},
    ]
    fetch = make_fetch({BOOM_URL: ConnectionError("network unreachable"), GOOD_URL: FEED_OK})

    items, statuses = collect_section(sources, "news", NOW_KST, limit=100, fetch=fetch)

    assert len(items) == 7
    assert all(item.source == "Good Source" for item in items)

    by_name = {status.name: status for status in statuses}
    assert by_name["Boom Source"].ok is False
    assert by_name["Boom Source"].error is not None
    assert "network unreachable" in by_name["Boom Source"].error
    assert by_name["Boom Source"].item_count == 0

    assert by_name["Good Source"].ok is True
    assert by_name["Good Source"].item_count == 7


def test_accepts_bytes_from_fetch():
    """Production fetch returns raw bytes (not str) so feedparser can honor
    a feed's own declared encoding; collect_section must handle that."""
    sources = [{"name": "Good Source", "url": GOOD_URL}]
    fetch = make_fetch({GOOD_URL: FEED_OK.encode("utf-8")})

    items, statuses = collect_section(sources, "news", NOW_KST, limit=100, fetch=fetch)

    assert len(items) == 7
    assert statuses[0].ok is True


def test_malformed_source_dict_marks_source_failed():
    # Source entry missing the required "url" key must not raise a KeyError out of
    # the run; it degrades to ok=False and the valid source still comes through.
    sources = [
        {"name": "Missing URL Source"},  # no "url" key
        {"name": "Good Source", "url": GOOD_URL},
    ]
    fetch = make_fetch({GOOD_URL: FEED_OK})

    items, statuses = collect_section(sources, "news", NOW_KST, limit=100, fetch=fetch)

    assert len(items) == 7
    assert all(item.source == "Good Source" for item in items)

    by_name = {status.name: status for status in statuses}
    assert by_name["Missing URL Source"].ok is False
    assert by_name["Missing URL Source"].error is not None
    assert by_name["Missing URL Source"].item_count == 0

    assert by_name["Good Source"].ok is True
    assert by_name["Good Source"].item_count == 7
