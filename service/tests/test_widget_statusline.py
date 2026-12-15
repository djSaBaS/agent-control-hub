"""Regression cases for opt-in provider metrics and distinct UI alerts."""

import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from agent_control_hub import widget_statusline
from agent_control_hub.models import AgentState, DeviceSnapshot, PlatformSnapshot, UsageBreakdown
from agent_control_hub.widget_view import make_dashboard

NOW = datetime(2026, 12, 14, 23, tzinfo=UTC)


def test_claude_redacts_payload_and_expires_limits(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(widget_statusline, "application_data", lambda: tmp_path)
    reset = NOW + timedelta(minutes=1)
    raw = json.dumps(
        {
            "context_window": {"used_percentage": 84},
            "rate_limits": {"five_hour": {"used_percentage": 100, "resets_at": reset.timestamp()}},
            "cost": {"total_cost_usd": 0.02},
            "workspace": {"current_dir": "DO_NOT_PERSIST"},
            "token": "DO_NOT_PERSIST",
        }
    ).encode()
    assert widget_statusline.publish("claude", raw, NOW)
    assert "DO_NOT_PERSIST" not in next(tmp_path.rglob("*.json")).read_text()
    (platform,) = widget_statusline.read_statuslines(NOW)
    dash = make_dashboard(DeviceSnapshot(generated_at=NOW, platforms=[platform]), NOW)
    assert dash.alert is not None and dash.alert.severity == 2
    assert "Cuota agotada" in dash.alert.warning and "/compact" not in dash.alert.warning
    assert ("Uso de sesión", "Coste equivalente de la sesión: 0.0200 USD (no es un cargo)") in (
        dash.alert.details
    )
    hidden = make_dashboard(
        DeviceSnapshot(generated_at=NOW, platforms=[platform]), NOW, hidden_agents=("claude",)
    )
    assert hidden.cards == () and hidden.alert is None
    (expired,) = widget_statusline.read_statuslines(reset)
    assert expired.rate_limits is not None and expired.rate_limits.primary is None
    assert not widget_statusline.read_statuslines(NOW + timedelta(minutes=4))


def test_hermes_only_exact_context_never_usage_or_message_count() -> None:
    for raw in (b"Total tokens: 325,907\nMessages: 95", b"Current context: 1 / 0 (0%)"):
        row = widget_statusline.parse("hermes", raw, NOW)
        assert row and row.usage is None and row.rate_limits is None
    raw = b"Total tokens: 900,000\nCurrent context: 84,000 / 100,000 (84%)"
    row = widget_statusline.parse("hermes", raw, NOW)
    assert row and row.usage and row.usage.context_used_percent_estimated == 84
    enabled = make_dashboard(DeviceSnapshot(generated_at=NOW, platforms=[row]), NOW)
    assert enabled.alert and enabled.alert.severity == 1
    assert "/compress" in enabled.alert.warning and "/new" in enabled.alert.warning
    assert not enabled.alert.quotas
    old = make_dashboard(
        DeviceSnapshot(generated_at=NOW, platforms=[row]), NOW + timedelta(minutes=1)
    )
    assert old.alert is None


def test_qwen_context_and_invalid_payloads() -> None:
    qwen = widget_statusline.parse(
        "qwen-code",
        b'{"context_window":{"used_percentage":86,"total_input_tokens":250,'
        b'"total_output_tokens":30},"rate_limits":{"bogus":0}}',
        NOW,
    )
    assert qwen and qwen.usage and qwen.usage.context_used_percent_estimated == 86
    assert qwen.status_message == "Tokens de la sesión: 280"
    assert qwen.rate_limits is None
    for value in (
        b'{"context_window":{"used_percentage":true}}',
        b'{"context_window":{"used_percentage":101}}',
        b'{"context_window":{"used_percentage":NaN}}',
    ):
        row = widget_statusline.parse("claude", value, NOW)
        assert row and row.usage is None
    assert widget_statusline.parse("claude", b"x" * (widget_statusline.MAX_INPUT + 1), NOW) is None
    assert widget_statusline.parse("claude", b"{a", NOW) is None
    assert widget_statusline.parse("qwen-web", b"{}", NOW) is None


@pytest.mark.parametrize("provider", ["codex", "antigravity", "copilot", "claude", "qwen-code"])
def test_context_details_never_trigger_hermes_advice_on_other_apps(provider: str) -> None:
    platform = PlatformSnapshot(
        platform_id=provider,
        display_name=provider,
        status=AgentState.WORKING,
        usage=UsageBreakdown(
            context_used_percent_estimated=99,
            context_estimation_method="reported",
        ),
    )
    view = make_dashboard(DeviceSnapshot(generated_at=NOW, platforms=[platform]), NOW)
    assert view.cards[0].warning == "" and view.alert is None
    assert view.cards[0].context is not None and view.cards[0].context.percent == 99


@pytest.mark.parametrize("remaining", [0, 50])
def test_hermes_quota_takes_precedence_over_context_advice(remaining: int) -> None:
    row = widget_statusline.parse("hermes", b"Current context: 90 / 100 (90%)", NOW)
    assert row is not None
    row.weekly_remaining_pct = remaining
    view = make_dashboard(DeviceSnapshot(generated_at=NOW, platforms=[row]), NOW)
    assert "/compress" not in view.cards[0].warning
    assert bool(view.alert) == (remaining == 0)


def test_statusline_selection_stays_visible_without_claiming_activity_or_quota() -> None:
    snap = DeviceSnapshot(generated_at=NOW)
    cards = make_dashboard(snap, NOW, show_statusline_cards=True).cards
    assert [card.key for card in cards] == ["claude", "qwen-code"]
    assert all(card.status == "Sin lectura local" and not card.quotas for card in cards)
    view = make_dashboard(snap, NOW, hidden_agents=("qwen-code",), show_statusline_cards=True)
    (card,) = view.cards
    assert card.key == "claude"


@pytest.mark.parametrize("provider", ["claude", "qwen-code"])
def test_statusline_cli_to_widget_with_local_input(
    provider: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cache = tmp_path / "AgentControlHub"
    if sys.platform == "darwin":
        cache = tmp_path / "Library" / "Application Support" / "AgentControlHub"
    monkeypatch.setattr(widget_statusline, "application_data", lambda: cache)
    result = subprocess.run(
        [sys.executable, "-m", "agent_control_hub.widget_statusline", provider],
        input=b'{"context_window":{"used_percentage":36},"token":"discard-me"}',
        env={
            "LOCALAPPDATA": str(tmp_path),
            "HOME": str(tmp_path),
            "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
        },
        capture_output=True,
        check=True,
        timeout=10,
    )
    assert result.stdout.strip() == b"Agent Control Hub"
    assert "discard-me" not in (cache / "widget-metrics" / f"{provider}.json").read_text()
    now = datetime.now(UTC)
    rows = widget_statusline.read_statuslines(now)
    snap = DeviceSnapshot(generated_at=now, platforms=list(rows))
    view = make_dashboard(snap, now, show_statusline_cards=True)
    card = next(c for c in view.cards if c.key == provider)
    assert card.context is not None and card.context.percent == 36
