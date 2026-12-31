"""Article body extraction with graceful fallback.

Fetches raw HTML for a URL via an injected ``fetch`` callable and extracts the
main article text with ``trafilatura.extract``, stripping boilerplate (nav,
ads, footers). Never raises: any failure (fetch exception, empty/blank
extraction result such as a paywall) yields ``None`` so callers can fall back
to e.g. an RSS snippet.
"""

from typing import Callable

import trafilatura


def extract_body(url: str, fetch: Callable[[str], bytes | str]) -> str | None:
    """Fetch ``url`` via ``fetch`` and return its extracted main body text.

    ``fetch`` may return bytes (production: raw response bytes, so
    trafilatura can honor the page's own declared encoding) or str (test
    fixtures) -- trafilatura.extract accepts both.

    Returns ``None`` on any failure: a fetch exception/timeout, or an
    extraction result that is empty/blank (e.g. a paywall page with no
    real article content).
    """
    try:
        html = fetch(url)
    except Exception:
        return None

    try:
        body = trafilatura.extract(html)
    except Exception:
        return None

    if body is None or not body.strip():
        return None

    return body
