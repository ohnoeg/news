"""Render the daily dashboard HTML (Task 5).

Builds a single self-contained HTML document (inline CSS, no external
fonts/CDN/JS) from a Digest, via Jinja2 templating.
"""

from __future__ import annotations

import base64
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from src.models import Digest

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = BASE_DIR / "templates"
ASSETS_DIR = BASE_DIR / "assets"

_env = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=True,
)


def _format_date(dt) -> str:
    if dt is None:
        return ""
    return dt.strftime("%Y년 %m월 %d일")


def _format_time(dt) -> str:
    if dt is None:
        return ""
    return dt.strftime("%H:%M")


def _format_item_time(dt) -> str:
    if dt is None:
        return ""
    return dt.strftime("%m월 %d일 %H:%M")


_env.filters["kst_time"] = _format_item_time


def _mascot_data_uri() -> str:
    """Inline the character avatar as a base64 data URI so the published
    page is fully self-contained (public/ is regenerated each run and holds
    only index.html). Returns "" if the asset is missing."""
    path = ASSETS_DIR / "mascot.png"
    try:
        data = path.read_bytes()
    except OSError:
        return ""
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def _greeting(dt) -> str:
    hour = dt.hour if dt is not None else 7
    if hour < 12:
        return "좋은 아침이에요 ☀️"
    if hour < 18:
        return "좋은 오후예요 🌤️"
    return "좋은 저녁이에요 🌙"


def render_dashboard(digest: Digest) -> str:
    """Render a Digest into a complete standalone HTML document.

    - Three sections rendered in digest.sections order (marketing/news/
      entertainment is enforced by whoever builds the Digest).
    - Each item card shows title, summary, source + published time, and
      the original link. Items with summary_limited=True get a small
      "요약 근거 제한" marker.
    - A section with no items still renders, with a
      "오늘 수집된 소식이 없습니다" message instead of cards.
    - A source-status footer lists only sources with ok=False (failed
      sources), so a quietly-dying source doesn't go unnoticed. Healthy
      sources are not listed (item_count is a pre-slice contribution
      count, not a "visible items" count, so it is never surfaced here).
    """
    template = _env.get_template("dashboard.html.j2")

    failed_sources = [status for status in digest.source_statuses if not status.ok]
    total_count = sum(len(section.items) for section in digest.sections)

    return template.render(
        generated_date=_format_date(digest.generated_at),
        generated_time=_format_time(digest.generated_at),
        greeting=_greeting(digest.generated_at),
        sections=digest.sections,
        failed_sources=failed_sources,
        total_count=total_count,
        mascot_data_uri=_mascot_data_uri(),
    )
