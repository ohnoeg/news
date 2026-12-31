"""Tests for src.render: render_dashboard (Jinja2 HTML, responsive, source-status footer)."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from src.models import Digest, Item, Section, SourceStatus
from src.render import render_dashboard

KST = ZoneInfo("Asia/Seoul")

SECTION_TITLES = {
    "marketing": "마케팅·인플루언서",
    "news": "종합 뉴스",
    "entertainment": "연예",
}


def make_item(
    title="테스트 헤드라인입니다",
    url="https://news.example.com/article/1",
    source="테스트소스",
    section="news",
    published=None,
    summary="요약된 첫 줄입니다. 요약된 둘째 줄입니다.",
    summary_limited=False,
):
    return Item(
        title=title,
        url=url,
        source=source,
        section=section,
        published=published or datetime(2026, 12, 31, 9, 0, tzinfo=KST),
        raw_summary="원문 요약입니다.",
        body="본문",
        summary=summary,
        summary_limited=summary_limited,
    )


def make_digest(sections=None, source_statuses=None, generated_at=None):
    if sections is None:
        sections = [
            Section(key="marketing", title=SECTION_TITLES["marketing"], items=[make_item(section="marketing")]),
            Section(key="news", title=SECTION_TITLES["news"], items=[make_item(section="news")]),
            Section(key="entertainment", title=SECTION_TITLES["entertainment"], items=[make_item(section="entertainment")]),
        ]
    return Digest(
        generated_at=generated_at or datetime(2026, 12, 31, 7, 2, tzinfo=KST),
        sections=sections,
        source_statuses=source_statuses or [],
    )


def test_has_three_sections_with_titles():
    html = render_dashboard(make_digest())

    assert "마케팅·인플루언서" in html
    assert "종합 뉴스" in html
    assert "연예" in html

    # Order: marketing before news before entertainment.
    marketing_idx = html.index("마케팅·인플루언서")
    news_idx = html.index("종합 뉴스")
    entertainment_idx = html.index("연예")
    assert marketing_idx < news_idx < entertainment_idx


def test_card_has_title_summary_source_link():
    item = make_item(
        title="아주 특별한 헤드라인",
        url="https://news.example.com/special-article",
        source="특별소스",
        summary="요약 첫 줄입니다. 요약 둘째 줄입니다.",
    )
    digest = make_digest(
        sections=[Section(key="news", title=SECTION_TITLES["news"], items=[item])]
    )

    html = render_dashboard(digest)

    assert "아주 특별한 헤드라인" in html
    assert "요약 첫 줄입니다. 요약 둘째 줄입니다." in html
    assert "특별소스" in html
    assert 'href="https://news.example.com/special-article"' in html


def test_limited_summary_marked():
    limited_item = make_item(title="제한된 요약 항목", summary_limited=True)
    normal_item = make_item(
        title="정상 요약 항목",
        url="https://news.example.com/normal",
        summary_limited=False,
    )
    digest = make_digest(
        sections=[
            Section(key="news", title=SECTION_TITLES["news"], items=[limited_item, normal_item])
        ]
    )

    html = render_dashboard(digest)

    assert "요약 근거 제한" in html


def test_unlimited_item_not_marked_individually():
    # The marker text should not appear at all when no item is limited.
    normal_item = make_item(summary_limited=False)
    digest = make_digest(
        sections=[Section(key="news", title=SECTION_TITLES["news"], items=[normal_item])]
    )

    html = render_dashboard(digest)

    assert "요약 근거 제한" not in html


def test_empty_section_shows_message():
    digest = make_digest(
        sections=[
            Section(key="marketing", title=SECTION_TITLES["marketing"], items=[]),
            Section(key="news", title=SECTION_TITLES["news"], items=[make_item(section="news")]),
            Section(key="entertainment", title=SECTION_TITLES["entertainment"], items=[]),
        ]
    )

    html = render_dashboard(digest)

    assert html.count("오늘 수집된 소식이 없습니다") == 2
    # The section titles themselves must still be present (not omitted).
    assert "마케팅·인플루언서" in html
    assert "연예" in html


def test_source_status_footer():
    statuses = [
        SourceStatus(name="캐릿", section="marketing", ok=False, item_count=0, error="응답 없음"),
        SourceStatus(name="연합뉴스", section="news", ok=True, item_count=12, error=None),
    ]
    digest = make_digest(source_statuses=statuses)

    html = render_dashboard(digest)

    assert "캐릿" in html
    assert "응답 없음" in html
    # Healthy sources should not clutter the footer with noisy "visible item" counts.
    assert "연합뉴스" not in html or "12" not in html


def test_source_status_footer_absent_when_all_ok():
    statuses = [
        SourceStatus(name="연합뉴스", section="news", ok=True, item_count=12, error=None),
    ]
    digest = make_digest(source_statuses=statuses)

    html = render_dashboard(digest)

    # No failing sources -> no alarming footer entries.
    assert "응답 없음" not in html


def test_shows_generated_at():
    digest = make_digest(generated_at=datetime(2026, 12, 31, 7, 2, tzinfo=KST))

    html = render_dashboard(digest)

    assert "2026" in html
    assert "07:02" in html or "7:02" in html or "오전 7:02" in html


def test_escapes_html_in_content():
    item = make_item(title="<script>alert(1)</script>", summary="악성 <b>요약</b> 내용")
    digest = make_digest(
        sections=[Section(key="news", title=SECTION_TITLES["news"], items=[item])]
    )

    html = render_dashboard(digest)

    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


def test_is_complete_standalone_html_document():
    html = render_dashboard(make_digest())

    assert "<!DOCTYPE html>" in html or "<!doctype html>" in html
    assert '<html lang="ko">' in html
    assert "<style>" in html
    assert 'charset="UTF-8"' in html or 'charset="utf-8"' in html
    assert "viewport" in html
