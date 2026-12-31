"""Pipeline orchestration (Task 7): collect -> extract -> summarize -> render -> email.

Wires Tasks 2-6 (collect/extract/summarize/render/email_digest) into a single
unattended run. ``run_pipeline`` is the testable core: every I/O boundary
(feed/article fetch, Claude client, SMTP, output directory) is injected via
``deps`` so tests never touch the network or filesystem outside a tmp dir.
``main()`` builds the real collaborators from environment variables and the
checked-in config files and is the entry point for ``python -m src.pipeline``.
"""

from __future__ import annotations

import logging
import os
import smtplib
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import anthropic
import httpx

from src.collect import collect_section
from src.config import SECTION_KEYS, load_config, load_sources
from src.email_digest import build_email, send_email
from src.extract import extract_body
from src.models import Digest, Item, Section
from src.render import render_dashboard
from src.summarize import summarize_item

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


@dataclass
class Deps:
    """Injected collaborators for a pipeline run.

    ``fetch``: url (str) -> response body (bytes, or str -- both are
    accepted by feedparser.parse and trafilatura.extract). The production
    fetch (``_http_fetch``) returns raw bytes so each document's own
    declared encoding (e.g. EUC-KR) is honored rather than httpx's charset
    guess; tests may still pass plain str fixtures. Shared by collect
    (feeds) and extract (article HTML).
    ``claude_client``: an Anthropic-SDK-shaped client, passed to
    summarize_item.
    ``smtp``: an smtplib.SMTP_SSL-shaped callable/class, passed to
    send_email.
    ``output_path``: directory (str or Path) that index.html is written
    into; created if missing.
    """

    fetch: Callable[[str], bytes | str]
    claude_client: object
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


def _process_item(item: Item, deps: Deps) -> Item:
    """Run extract + summarize for one item.

    extract_body/summarize_item are documented to never raise on their own
    (API/fetch failures degrade gracefully inside them), but this loop must
    survive even an unanticipated exception from either call without taking
    the rest of the run down with it. On a surprise failure the item simply
    keeps whatever summary it has (falling back to raw_summary) and is
    flagged summary_limited=True, same as the documented fallback paths.
    """
    try:
        item.body = extract_body(item.url, deps.fetch)
    except Exception:
        logger.exception("Unexpected error extracting body for %r", item.url)
        item.body = None

    try:
        summarize_item(item, deps.claude_client)
    except Exception:
        logger.exception("Unexpected error summarizing %r", item.url)
        item.summary = item.summary or item.raw_summary
        item.summary_limited = True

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
    processed_items = [_process_item(item, deps) for item in items]

    return Section(key=key, title=title, items=processed_items), statuses


def run_pipeline(sources: dict, config: dict, now_kst: datetime, deps: Deps) -> Digest:
    """Run one full pipeline pass: collect -> extract -> summarize -> render -> email.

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
    html = render_dashboard(digest)
    (output_dir / "index.html").write_text(html, encoding="utf-8")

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

    Returns the raw response bytes (not ``.text``) so downstream parsers
    (feedparser.parse, trafilatura.extract) can honor the document's own
    declared encoding (e.g. EUC-KR feeds/pages) instead of httpx's charset
    guess, which avoids mojibake on Korean-language sources.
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
        claude_client=anthropic.Anthropic(),
        smtp=smtplib.SMTP_SSL,
        output_path=str(DEFAULT_OUTPUT_PATH),
    )

    run_pipeline(sources, config, now_kst, deps)


if __name__ == "__main__":
    main()
