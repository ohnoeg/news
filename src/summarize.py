"""Claude Haiku summarization with body/raw-summary fallback.

Summarizes an ``Item`` into 2-3 lines of Korean text via the Anthropic
Messages API. Prefers ``item.body`` (full extracted article text) when
present; otherwise falls back to ``item.raw_summary`` (the RSS/feed snippet)
and flags the result as limited. Never raises: any API failure (rate limit,
network error, etc.) falls back to using ``raw_summary`` verbatim as the
summary, also flagged as limited.
"""

from __future__ import annotations

from src.models import Item

DEFAULT_MODEL = "claude-haiku-4-5-20251001"

MAX_TOKENS = 500


def _build_prompt(text: str, title: str = "") -> str:
    header = f"제목: {title}\n\n" if title else ""
    return (
        "다음 뉴스 내용을 한국어로 2~3줄로 간결하게 요약해줘.\n\n"
        f"{header}{text}"
    )


def summarize_item(item: Item, client, model: str = DEFAULT_MODEL) -> Item:
    """Summarize ``item`` in place and return it.

    Uses ``item.body`` when available, else ``item.raw_summary`` (and sets
    ``summary_limited=True`` in the latter case). If the ``client`` call
    raises, the exception is swallowed, ``item.summary`` is set to
    ``item.raw_summary``, and ``item.summary_limited`` is set to ``True``.
    """
    used_raw_fallback = not item.body
    source_text = item.body if item.body else item.raw_summary

    prompt = _build_prompt(source_text, item.title)

    try:
        response = client.messages.create(
            model=model,
            max_tokens=MAX_TOKENS,
            messages=[{"role": "user", "content": prompt}],
        )
        item.summary = response.content[0].text
        item.summary_limited = used_raw_fallback
    except Exception:
        item.summary = item.raw_summary
        item.summary_limited = True

    return item
