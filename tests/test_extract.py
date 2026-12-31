"""Tests for src.extract: extract_body (trafilatura extraction, graceful fallback)."""

from pathlib import Path

import pytest

from src.extract import extract_body

FIXTURES_DIR = Path(__file__).parent / "fixtures"

ARTICLE_URL = "https://news.example.com/article/1"

ARTICLE_HTML = (FIXTURES_DIR / "article.html").read_text(encoding="utf-8")

# HTML with no server-rendered article content (e.g. a JS-only paywall shell:
# the real article text is injected client-side by a script after a login
# check, so the raw HTML our fetch() sees has nothing for trafilatura to find).
EMPTY_BODY_HTML = """
<!DOCTYPE html>
<html lang="ko">
<head><title>구독자 전용 콘텐츠</title></head>
<body>
  <div id="app"></div>
  <script>window.__PAYWALL__ = true; renderArticle();</script>
</body>
</html>
"""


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


def test_extracts_main_text_from_html():
    fetch = make_fetch({ARTICLE_URL: ARTICLE_HTML})

    body = extract_body(ARTICLE_URL, fetch=fetch)

    assert body is not None
    assert "역대 최대치를 기록했다" in body
    # Boilerplate (nav menu items, ad banners, footer links) must be excluded.
    assert "프리미엄 구독 50% 할인" not in body
    assert "배너 광고 영역입니다" not in body
    assert "개인정보처리방침" not in body


def test_accepts_bytes_from_fetch():
    """Production fetch returns raw bytes (not str) so trafilatura can
    honor a page's own declared encoding; extract_body must handle that."""
    fetch = make_fetch({ARTICLE_URL: ARTICLE_HTML.encode("utf-8")})

    body = extract_body(ARTICLE_URL, fetch=fetch)

    assert body is not None
    assert "역대 최대치를 기록했다" in body


def test_returns_none_on_fetch_failure():
    fetch = make_fetch({ARTICLE_URL: TimeoutError("request timed out")})

    body = extract_body(ARTICLE_URL, fetch=fetch)

    assert body is None


def test_returns_none_on_empty_body():
    fetch = make_fetch({ARTICLE_URL: EMPTY_BODY_HTML})

    body = extract_body(ARTICLE_URL, fetch=fetch)

    assert body is None
