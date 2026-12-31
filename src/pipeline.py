"""Pipeline orchestration: collect -> render -> email.

Wires feed collection, dashboard rendering, and the email digest into a
single unattended run. ``run_pipeline`` is the testable core: every I/O
boundary (feed fetch, SMTP, output directory) is injected via ``deps`` so
tests never touch the network or filesystem outside a tmp dir. ``main()``
builds the real collaborators from environment variables and the checked-in
config files and is the entry point for ``python -m src.pipeline``.

Each item's displayed summary is the feed's own preview text (the RSS/Atom
``<description>`` / summary), stripped of HTML -- there is no article fetch
and no AI summarization, so the run needs no API key.
"""

from __future__ import annotations

import html
import logging
import os
import re
import smtplib
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx

from src.collect import collect_section
from src.config import SECTION_KEYS, load_config, load_sources
from src.email_digest import build_email, send_email
from src.models import Digest, Item, Section
from src.render import render_dashboard

logger = logging.getLogger(__name__)

KST = ZoneInfo("Asia/Seoul")

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SOURCES_PATH = BASE_DIR / "sources.yaml"
DEFAULT_CONFIG_PATH = BASE_DIR / "config.yaml"
DEFAULT_OUTPUT_PATH = BASE_DIR / "public"

_USER_AGENT = (
    "news-dashboard-bot/1.0 (+daily unattended news digest; contact via repo)"
)
_FETCH_TIMEOUT_SECONDS = 10.0

_ALLOWED_URL_SCHEMES = {"http", "https"}

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


@dataclass
class Deps:
    """Injected collaborators for a pipeline run.

    ``fetch``: url (str) -> feed body (bytes, or str -- both accepted by
    feedparser.parse). The production fetch (``_http_fetch``) returns raw
    bytes so each feed's own declared encoding (e.g. EUC-KR) is honored
    rather than httpx's charset guess; tests may still pass plain str
    fixtures.
    ``smtp``: an smtplib.SMTP_SSL-shaped callable/class, passed to
    send_email.
    ``output_path``: directory (str or Path) that index.html is written
    into; created if missing.
    """

    fetch: Callable[[str], bytes | str]
    smtp: Callable
    output_path: str | Path


def _sanitize_url(url: str) -> str:
    """Neutralize anything that isn't an http(s) URL (e.g. a javascript: URI).

    A malformed/unparsable url is also neutralized to an empty string rather
    than ever being rendered as a clickable link.
    """
    try:
        scheme = urlsplit(url).scheme.lower()
    except Exception:
        return ""
    return url if scheme in _ALLOWED_URL_SCHEMES else ""


def _clean_snippet(text: str) -> str:
    """Turn a feed's raw summary into plain display text.

    Strips any HTML tags the feed included, unescapes entities, and
    collapses runs of whitespace. Returns "" for empty/None input.
    """
    if not text:
        return ""
    no_tags = _TAG_RE.sub(" ", text)
    unescaped = html.unescape(no_tags)
    return _WS_RE.sub(" ", unescaped).strip()


def _process_item(item: Item) -> Item:
    """Set the item's display summary from the feed's own preview text and
    sanitize its link. No article fetch, no AI summarization.

    Building the snippet from a plain string essentially never raises, but
    the per-item loop must survive even an unanticipated failure without
    taking the rest of the run down with it: on a surprise error the item
    falls back to its raw summary and is flagged summary_limited=True.
    """
    try:
        item.summary = _clean_snippet(item.raw_summary)
    except Exception:
        logger.exception("Unexpected error building summary for %r", item.url)
        item.summary = item.raw_summary
        item.summary_limited = True
    else:
        item.summary_limited = False

    item.url = _sanitize_url(item.url)
    return item


def _build_section(
    sources: dict[str, list[dict]],
    config: dict,
    key: str,
    now_kst: datetime,
    deps: Deps,
) -> tuple[Section, list]:
    """Collect + process one section's items. Fully isolated: a section whose
    sources all fail still returns a Section with empty items (never raises)."""
    limit = config.get("items_per_section", 6)
    title = config.get("section_titles", {}).get(key, key)
    section_sources = sources.get(key, [])

    items, statuses = collect_section(section_sources, key, now_kst, limit, deps.fetch)
    processed_items = [_process_item(item) for item in items]

    return Section(key=key, title=title, items=processed_items), statuses


def run_pipeline(sources: dict, config: dict, now_kst: datetime, deps: Deps) -> Digest:
    """Run one full pipeline pass: collect -> render -> email.

    Sections are assembled in the canonical order marketing -> news ->
    entertainment (src.config.SECTION_KEYS), regardless of the iteration
    order of `sources`/`config["section_titles"]` -- the renderer trusts
    this order, so it is guaranteed here rather than left to dict ordering.
    """
    sections: list[Section] = []
    all_statuses = []

    for key in SECTION_KEYS:
        section, statuses = _build_section(sources, config, key, now_kst, deps)
        sections.append(section)
        all_statuses.extend(statuses)

    digest = Digest(generated_at=now_kst, sections=sections, source_statuses=all_statuses)

    output_dir = Path(deps.output_path)
    output_dir.mkdir(parents=True, exist_ok=True)
    html_out = render_dashboard(digest)
    (output_dir / "index.html").write_text(html_out, encoding="utf-8")

    subject, email_html = build_email(digest, config.get("dashboard_url", ""))
    sender = os.environ.get("GMAIL_ADDRESS", "")
    app_password = os.environ.get("GMAIL_APP_PASSWORD", "")
    recipient = config.get("recipient", "")
    try:
        send_email(subject, email_html, sender, app_password, recipient, smtp=deps.smtp)
    except Exception:
        # The dashboard (index.html, just written above) is the primary
        # channel; the email digest is secondary. A secondary-channel
        # failure (SMTP down, bad credentials, etc.) must never abort the
        # run or make main() exit non-zero -- that would skip the
        # Pages-deploy steps in the workflow and take the primary channel
        # down with it. Log it loudly and keep going.
        logger.warning("Failed to send email digest; dashboard was still written", exc_info=True)
        print("::warning::Failed to send email digest; dashboard was still written and deployed")

    return digest


def _http_fetch(url: str) -> bytes:
    """Production fetch: a plain GET with a sensible timeout and User-Agent.

    Returns the raw response bytes (not ``.text``) so feedparser.parse can
    honor the feed's own declared encoding (e.g. EUC-KR feeds) instead of
    httpx's charset guess, which avoids mojibake on Korean-language sources.
    """
    response = httpx.get(
        url,
        timeout=_FETCH_TIMEOUT_SECONDS,
        headers={"User-Agent": _USER_AGENT},
        follow_redirects=True,
    )
    response.raise_for_status()
    return response.content


def main() -> None:
    """Build real deps from env vars + config files and run the pipeline."""
    logging.basicConfig(level=logging.INFO)

    now_kst = datetime.now(KST)

    sources = load_sources(str(DEFAULT_SOURCES_PATH))
    config = load_config(str(DEFAULT_CONFIG_PATH))

    deps = Deps(
        fetch=_http_fetch,
        smtp=smtplib.SMTP_SSL,
        output_path=str(DEFAULT_OUTPUT_PATH),
    )

    run_pipeline(sources, config, now_kst, deps)


if __name__ == "__main__":
    main()
