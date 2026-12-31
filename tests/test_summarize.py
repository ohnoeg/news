"""Tests for src.summarize: summarize_item (Claude Haiku summarization,
body/raw-summary fallback, graceful API-error handling)."""

from datetime import datetime, timezone

import pytest

from src.models import Item
from src.summarize import summarize_item

MODEL = "claude-haiku-4-5-20251001"


def make_item(body=None, raw_summary="원문 요약입니다."):
    return Item(
        title="테스트 기사",
        url="https://news.example.com/article/1",
        source="테스트소스",
        section="news",
        published=datetime(2026, 12, 31, tzinfo=timezone.utc),
        raw_summary=raw_summary,
        body=body,
    )


class FakeContentBlock:
    def __init__(self, text):
        self.text = text


class FakeMessage:
    def __init__(self, text):
        self.content = [FakeContentBlock(text)]


class FakeMessages:
    """Records the last call's kwargs and returns a fixed-text response."""

    def __init__(self, text="이것은 고정된 요약 텍스트입니다. 두 번째 줄입니다."):
        self.text = text
        self.last_call_kwargs = None

    def create(self, **kwargs):
        self.last_call_kwargs = kwargs
        return FakeMessage(self.text)


class FakeClient:
    def __init__(self, text="이것은 고정된 요약 텍스트입니다. 두 번째 줄입니다."):
        self.messages = FakeMessages(text)


class RaisingMessages:
    def create(self, **kwargs):
        raise RuntimeError("rate limit exceeded")


class RaisingClient:
    def __init__(self):
        self.messages = RaisingMessages()


def _prompt_text(call_kwargs):
    return call_kwargs["messages"][0]["content"]


def test_summarizes_from_body():
    item = make_item(body="본문 전체 내용이 여기에 들어갑니다. 아주 긴 기사 본문입니다.")
    client = FakeClient(text="요약된 첫 줄입니다. 요약된 둘째 줄입니다.")

    result = summarize_item(item, client, MODEL)

    assert result is item
    assert result.summary == "요약된 첫 줄입니다. 요약된 둘째 줄입니다."
    assert result.summary_limited is False
    assert "본문 전체 내용이 여기에 들어갑니다" in _prompt_text(client.messages.last_call_kwargs)
    assert client.messages.last_call_kwargs["model"] == MODEL


def test_falls_back_to_raw_summary_when_no_body():
    item = make_item(body=None, raw_summary="RSS 원문 요약 텍스트입니다.")
    client = FakeClient(text="폴백 기반 요약입니다.")

    result = summarize_item(item, client, MODEL)

    assert result.summary == "폴백 기반 요약입니다."
    assert result.summary_limited is True
    assert "RSS 원문 요약 텍스트입니다" in _prompt_text(client.messages.last_call_kwargs)


def test_api_error_keeps_item():
    item = make_item(body="본문이 있어도", raw_summary="예외 발생 시 쓰일 원문 요약.")
    client = RaisingClient()

    result = summarize_item(item, client, MODEL)

    assert result is item
    assert result.summary == "예외 발생 시 쓰일 원문 요약."
    assert result.summary_limited is True


def test_prompt_requests_korean_2_3_lines():
    item = make_item(body="본문 내용입니다.")
    client = FakeClient()

    summarize_item(item, client, MODEL)

    prompt = _prompt_text(client.messages.last_call_kwargs)
    assert "한국어" in prompt
    assert "2~3줄" in prompt or "2-3줄" in prompt or "2~3" in prompt


def test_prompt_includes_title_as_context():
    item = make_item(body="본문 내용입니다.")
    item.title = "특별한 헤드라인 제목"
    client = FakeClient()

    summarize_item(item, client, MODEL)

    prompt = _prompt_text(client.messages.last_call_kwargs)
    assert "특별한 헤드라인 제목" in prompt


def test_degraded_path_with_empty_raw_summary_still_has_title():
    """Even in the fully-degraded case (no body, no raw_summary), the
    headline must still be present in the prompt so the model has
    something to work from."""
    item = make_item(body=None, raw_summary="")
    item.title = "본문도 요약도 없는 기사 제목"
    client = FakeClient()

    summarize_item(item, client, MODEL)

    prompt = _prompt_text(client.messages.last_call_kwargs)
    assert "본문도 요약도 없는 기사 제목" in prompt
    assert "한국어" in prompt
    assert "2~3줄" in prompt or "2-3줄" in prompt or "2~3" in prompt
