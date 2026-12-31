"""Tests for src.pipeline: run_pipeline (collect -> extract -> summarize ->
render -> email), wiring Tasks 2-6 into a single unattended run."""

from __future__ import annotations

import smtplib
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

import src.pipeline as pipeline
from src.pipeline import Deps, run_pipeline

KST = ZoneInfo("Asia/Seoul")
FIXTURES_DIR = Path(__file__).parent / "fixtures"

NOW_KST = datetime(2026, 12, 31, 12, 0, 0, tzinfo=KST)

FEED_OK = (FIXTURES_DIR / "feed_ok.xml").read_text(encoding="utf-8")
FEED_BROKEN = (FIXTURES_DIR / "feed_broken.xml").read_text(encoding="utf-8")
ARTICLE_HTML = (FIXTURES_DIR / "article.html").read_text(encoding="utf-8")

MARKETING_URL = "https://feeds.example.com/marketing"
NEWS_URL = "https://feeds.example.com/news"
ENTERTAINMENT_URL = "https://feeds.example.com/entertainment"
BROKEN_URL = "https://feeds.example.com/broken"

SECTION_TITLES = {
    "marketing": "마케팅·인플루언서",
    "news": "종합 뉴스",
    "entertainment": "연예",
}


def make_config(**overrides):
    config = {
        "items_per_section": 6,
        "recipient": "oh_noeg@mindrepublic.co.kr",
        "send_hour_kst": 7,
        "dashboard_url": "https://example.github.io/news-dashboard/",
        "section_titles": dict(SECTION_TITLES),
    }
    config.update(overrides)
    return config


def make_sources(**overrides):
    sources = {
        "marketing": [{"name": "마케팅소스", "url": MARKETING_URL}],
        "news": [{"name": "뉴스소스", "url": NEWS_URL}],
        "entertainment": [{"name": "연예소스", "url": ENTERTAINMENT_URL}],
    }
    sources.update(overrides)
    return sources


def make_fetch(feed_map):
    """Fake fetch(url) -> str: feed URLs resolve via feed_map (an Exception
    value raises instead of returning), any other URL (i.e. an article link
    harvested from a feed) returns a fixed article HTML body."""

    def fetch(url: str) -> str:
        if url in feed_map:
            value = feed_map[url]
            if isinstance(value, Exception):
                raise value
            return value
        return ARTICLE_HTML

    return fetch


class FakeMessages:
    def __init__(self, text="고정된 요약 텍스트입니다. 두 번째 줄입니다."):
        self.text = text

    def create(self, **kwargs):
        class _Block:
            def __init__(self, text):
                self.text = text

        class _Message:
            def __init__(self, text):
                self.content = [_Block(text)]

        return _Message(self.text)


class FakeClaudeClient:
    def __init__(self, text="고정된 요약 텍스트입니다. 두 번째 줄입니다."):
        self.messages = FakeMessages(text)


class FakeSMTP:
    def __init__(self, host, port):
        self.host = host
        self.port = port
        self.login_calls = []
        self.sendmail_calls = []

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def login(self, sender, app_password):
        self.login_calls.append((sender, app_password))

    def sendmail(self, sender, recipient, message):
        self.sendmail_calls.append((sender, recipient, message))


def make_smtp_factory():
    """Returns (smtp_callable, instances_list) so tests can inspect calls
    without relying on shared class-level state across tests."""
    instances = []

    def factory(host, port):
        instance = FakeSMTP(host, port)
        instances.append(instance)
        return instance

    return factory, instances


def make_deps(tmp_path, fetch=None, claude_client=None, smtp=None):
    smtp_factory, smtp_instances = (smtp or make_smtp_factory())
    return (
        Deps(
            fetch=fetch or make_fetch({MARKETING_URL: FEED_OK, NEWS_URL: FEED_OK, ENTERTAINMENT_URL: FEED_OK}),
            claude_client=claude_client or FakeClaudeClient(),
            smtp=smtp_factory,
            output_path=str(tmp_path),
        ),
        smtp_instances,
    )


def test_writes_index_html(tmp_path):
    deps, _ = make_deps(tmp_path)

    run_pipeline(make_sources(), make_config(), NOW_KST, deps)

    index_path = tmp_path / "index.html"
    assert index_path.exists()
    html = index_path.read_text(encoding="utf-8")
    assert SECTION_TITLES["marketing"] in html
    assert SECTION_TITLES["news"] in html
    assert SECTION_TITLES["entertainment"] in html


def test_sends_email_once(tmp_path):
    deps, smtp_instances = make_deps(tmp_path)

    run_pipeline(make_sources(), make_config(), NOW_KST, deps)

    assert len(smtp_instances) == 1
    assert len(smtp_instances[0].sendmail_calls) == 1


def test_section_with_all_sources_failed_renders_empty_message(tmp_path):
    sources = make_sources(
        entertainment=[{"name": "연예소스", "url": BROKEN_URL}]
    )
    fetch = make_fetch(
        {MARKETING_URL: FEED_OK, NEWS_URL: FEED_OK, BROKEN_URL: FEED_BROKEN}
    )
    deps, smtp_instances = make_deps(tmp_path, fetch=fetch)

    digest = run_pipeline(sources, make_config(), NOW_KST, deps)

    entertainment_section = next(s for s in digest.sections if s.key == "entertainment")
    assert entertainment_section.items == []

    # The run still completed fully: html written, email sent.
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "오늘 수집된 소식이 없습니다" in html
    assert SECTION_TITLES["entertainment"] in html
    assert len(smtp_instances) == 1
    assert len(smtp_instances[0].sendmail_calls) == 1

    by_name = {status.name: status for status in digest.source_statuses}
    assert by_name["연예소스"].ok is False


def test_continues_when_one_item_summary_fails(tmp_path, monkeypatch):
    """Even if summarize_item itself raises unexpectedly for one item (not
    just the Claude client, which summarize_item already handles
    internally), the run must still complete and that item must be left
    with summary_limited=True."""
    call_count = {"n": 0}

    def flaky_summarize(item, client, model="claude-haiku-4-5-20251001"):
        call_count["n"] += 1
        if call_count["n"] == 1:
            raise RuntimeError("unexpected summarizer crash")
        item.summary = "정상 요약입니다."
        item.summary_limited = False
        return item

    monkeypatch.setattr(pipeline, "summarize_item", flaky_summarize)

    deps, smtp_instances = make_deps(tmp_path)

    digest = run_pipeline(make_sources(), make_config(), NOW_KST, deps)

    all_items = [item for section in digest.sections for item in section.items]
    assert len(all_items) > 1  # run completed across all sections, not aborted

    crashed_items = [item for item in all_items if item.summary_limited and item.summary == item.raw_summary]
    assert len(crashed_items) == 1

    # The run still finished end to end.
    assert (tmp_path / "index.html").exists()
    assert len(smtp_instances) == 1
    assert len(smtp_instances[0].sendmail_calls) == 1


def test_canonical_section_order_regardless_of_input_order(tmp_path):
    # Scramble the input dict orders; output must still be marketing -> news -> entertainment.
    scrambled_sources = {
        "entertainment": [{"name": "연예소스", "url": ENTERTAINMENT_URL}],
        "news": [{"name": "뉴스소스", "url": NEWS_URL}],
        "marketing": [{"name": "마케팅소스", "url": MARKETING_URL}],
    }
    scrambled_config = make_config(
        section_titles={
            "entertainment": SECTION_TITLES["entertainment"],
            "news": SECTION_TITLES["news"],
            "marketing": SECTION_TITLES["marketing"],
        }
    )
    deps, _ = make_deps(tmp_path)

    digest = run_pipeline(scrambled_sources, scrambled_config, NOW_KST, deps)

    assert [section.key for section in digest.sections] == ["marketing", "news", "entertainment"]

    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    marketing_idx = html.index(SECTION_TITLES["marketing"])
    news_idx = html.index(SECTION_TITLES["news"])
    entertainment_idx = html.index(SECTION_TITLES["entertainment"])
    assert marketing_idx < news_idx < entertainment_idx


def test_items_are_extracted_and_summarized(tmp_path):
    deps, _ = make_deps(tmp_path)

    digest = run_pipeline(make_sources(), make_config(), NOW_KST, deps)

    all_items = [item for section in digest.sections for item in section.items]
    assert len(all_items) > 0
    for item in all_items:
        assert item.body is not None
        assert "역대 최대치를 기록했다" in item.body
        assert item.summary == "고정된 요약 텍스트입니다. 두 번째 줄입니다."
        assert item.summary_limited is False


def test_email_failure_does_not_abort_run(tmp_path):
    """The dashboard (index.html) is the primary channel; email is
    secondary. If the injected smtp's send raises, run_pipeline must still
    return a Digest and index.html must still be written -- the run must
    not raise, or the workflow's Pages-deploy steps would be skipped."""

    def raising_smtp(host, port):
        raise smtplib.SMTPException("could not connect to smtp.gmail.com")

    deps, _ = make_deps(tmp_path)
    deps.smtp = raising_smtp

    digest = run_pipeline(make_sources(), make_config(), NOW_KST, deps)

    assert digest is not None
    assert isinstance(digest, pipeline.Digest)
    index_path = tmp_path / "index.html"
    assert index_path.exists()
    html = index_path.read_text(encoding="utf-8")
    assert SECTION_TITLES["marketing"] in html


def test_javascript_url_is_neutralized(tmp_path):
    malicious_feed = FEED_OK.replace(
        "https://example.com/item1", "javascript:alert(1)"
    )
    fetch = make_fetch({MARKETING_URL: malicious_feed, NEWS_URL: FEED_OK, ENTERTAINMENT_URL: FEED_OK})
    deps, _ = make_deps(tmp_path, fetch=fetch)

    digest = run_pipeline(make_sources(), make_config(), NOW_KST, deps)

    marketing_section = next(s for s in digest.sections if s.key == "marketing")
    urls = [item.url for item in marketing_section.items]
    assert "javascript:alert(1)" not in urls
    assert "" in urls  # the javascript: url was neutralized, not passed through
