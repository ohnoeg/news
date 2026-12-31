"""Config and source-list loading (YAML-backed)."""

from __future__ import annotations

import yaml

SECTION_KEYS = ("marketing", "news", "entertainment")


def load_sources(path: str) -> dict[str, list[dict]]:
    """Load sources.yaml and return {section_key: [{name, url}, ...]}.

    Guarantees all of SECTION_KEYS are present as keys (empty list if the
    file doesn't define one), so downstream code never needs a membership
    check before indexing by section.
    """
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}

    sources: dict[str, list[dict]] = {}
    for key in SECTION_KEYS:
        entries = data.get(key) or []
        sources[key] = entries
    return sources


def load_config(path: str) -> dict:
    """Load config.yaml and return the config dict with defaults applied.

    Keys: items_per_section, recipient, send_hour_kst, dashboard_url,
    section_titles.
    """
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}

    defaults = {
        "items_per_section": 6,
        "recipient": "oh_noeg@mindrepublic.co.kr",
        "send_hour_kst": 7,
        "dashboard_url": "",
        "section_titles": {
            "marketing": "마케팅·인플루언서",
            "news": "종합 뉴스",
            "entertainment": "연예",
        },
    }

    config = {**defaults, **data}
    return config
