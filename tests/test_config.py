"""Tests for src.config: load_sources / load_config."""

from src.config import load_config, load_sources

SECTION_KEYS = {"marketing", "news", "entertainment"}


def test_load_sources_groups_by_section():
    sources = load_sources("sources.yaml")

    assert set(sources.keys()) == SECTION_KEYS

    for section_key in SECTION_KEYS:
        entries = sources[section_key]
        assert isinstance(entries, list)
        for entry in entries:
            assert "name" in entry
            assert "url" in entry


def test_load_config_has_defaults():
    config = load_config("config.yaml")

    assert config["items_per_section"] == 6
    assert config["recipient"] == "oh_noeg@mindrepublic.co.kr"
    assert config["send_hour_kst"] == 7
