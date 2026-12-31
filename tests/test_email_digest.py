"""Tests for src.email_digest: build_email (headline-only HTML) and send_email (Gmail SMTP)."""

from datetime import datetime
from zoneinfo import ZoneInfo

from src.email_digest import build_email, send_email
from src.models import Digest, Item, Section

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
    )


def make_digest(sections=None, generated_at=None):
    if sections is None:
        sections = [
            Section(key="marketing", title=SECTION_TITLES["marketing"], items=[make_item(section="marketing")]),
            Section(key="news", title=SECTION_TITLES["news"], items=[make_item(section="news")]),
            Section(key="entertainment", title=SECTION_TITLES["entertainment"], items=[make_item(section="entertainment")]),
        ]
    return Digest(
        generated_at=generated_at or datetime(2026, 12, 31, 7, 2, tzinfo=KST),
        sections=sections,
        source_statuses=[],
    )


def test_subject_has_date():
    digest = make_digest(generated_at=datetime(2026, 12, 31, 7, 2, tzinfo=KST))

    subject, _ = build_email(digest, dashboard_url="https://dashboard.example.com")

    assert "12월 31일" in subject
    assert "오늘의 소식" in subject


def test_body_lists_headlines_grouped():
    item = make_item(
        title="아주 특별한 헤드라인",
        summary="이 요약 문장은 이메일에 나오면 안 됩니다.",
    )
    digest = make_digest(
        sections=[Section(key="news", title=SECTION_TITLES["news"], items=[item])]
    )

    _, html = build_email(digest, dashboard_url="https://dashboard.example.com")

    assert SECTION_TITLES["news"] in html
    assert "아주 특별한 헤드라인" in html
    assert "이 요약 문장은 이메일에 나오면 안 됩니다." not in html


def test_body_has_dashboard_link():
    digest = make_digest()

    _, html = build_email(digest, dashboard_url="https://dashboard.example.com/today")

    assert "https://dashboard.example.com/today" in html


def test_empty_section_noted():
    digest = make_digest(
        sections=[
            Section(key="marketing", title=SECTION_TITLES["marketing"], items=[]),
            Section(key="news", title=SECTION_TITLES["news"], items=[make_item(section="news")]),
            Section(key="entertainment", title=SECTION_TITLES["entertainment"], items=[]),
        ]
    )

    _, html = build_email(digest, dashboard_url="https://dashboard.example.com")

    assert html.count("오늘 소식 없음") == 2
    assert SECTION_TITLES["marketing"] in html
    assert SECTION_TITLES["entertainment"] in html


class FakeSMTP:
    instances = []

    def __init__(self, host, port):
        self.host = host
        self.port = port
        self.login_calls = []
        self.sendmail_calls = []
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def login(self, sender, app_password):
        self.login_calls.append((sender, app_password))

    def sendmail(self, sender, recipient, message):
        self.sendmail_calls.append((sender, recipient, message))


def test_send_uses_smtp_login_and_sendmail():
    FakeSMTP.instances = []

    send_email(
        subject="오늘의 소식 — 12월 31일",
        html="<p>내용</p>",
        sender="goddnsska777@gmail.com",
        app_password="app-password-fake",
        recipient="oh_noeg@mindrepublic.co.kr",
        smtp=FakeSMTP,
    )

    assert len(FakeSMTP.instances) == 1
    instance = FakeSMTP.instances[0]
    assert instance.login_calls == [("goddnsska777@gmail.com", "app-password-fake")]
    assert len(instance.sendmail_calls) == 1
    sender, recipient, message = instance.sendmail_calls[0]
    assert sender == "goddnsska777@gmail.com"
    assert recipient == "oh_noeg@mindrepublic.co.kr"
    assert "오늘의 소식" in message or "=?utf-8?" in message.lower() or "utf-8" in message.lower()
