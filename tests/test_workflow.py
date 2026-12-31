"""Tests for the GitHub Actions daily workflow (Task 8).

These tests parse ``.github/workflows/daily.yml`` as YAML and assert on its
structure: it must parse cleanly, run on the right cron schedule, support a
manual ``workflow_dispatch`` trigger, and reference the three secrets the
pipeline needs (``ANTHROPIC_API_KEY``, ``GMAIL_ADDRESS``,
``GMAIL_APP_PASSWORD``).

Note: YAML parses the bare key ``on:`` as the Python boolean ``True`` (YAML
1.1 treats ``on``/``off``/``yes``/``no`` as booleans). PyYAML's
``safe_load`` reflects this, so lookups below check both ``"on"`` and
``True``.
"""

from __future__ import annotations

from pathlib import Path

import yaml

WORKFLOW_PATH = (
    Path(__file__).resolve().parent.parent / ".github" / "workflows" / "daily.yml"
)


def _load_workflow() -> dict:
    with WORKFLOW_PATH.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _get_on(workflow: dict) -> dict:
    """Return the ``on:`` mapping, accounting for YAML 1.1 boolean parsing."""
    if "on" in workflow:
        return workflow["on"]
    return workflow[True]


def test_workflow_yaml_parses() -> None:
    workflow = _load_workflow()
    assert isinstance(workflow, dict)
    assert workflow  # non-empty


def test_cron_is_2200_utc() -> None:
    workflow = _load_workflow()
    on = _get_on(workflow)
    schedules = on["schedule"]
    crons = [entry["cron"] for entry in schedules]
    assert "0 22 * * *" in crons


def test_has_manual_dispatch() -> None:
    workflow = _load_workflow()
    on = _get_on(workflow)
    assert "workflow_dispatch" in on


def test_workflow_references_secrets() -> None:
    text = WORKFLOW_PATH.read_text(encoding="utf-8")
    for secret in ("ANTHROPIC_API_KEY", "GMAIL_ADDRESS", "GMAIL_APP_PASSWORD"):
        assert f"secrets.{secret}" in text, f"missing reference to secrets.{secret}"
