"""Regression cases for opt-in provider metrics and distinct UI alerts."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from agent_control_hub import widget_statusline
from agent_control_hub.models import DeviceSnapshot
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
    assert "Cuota agotada" in dash.alert.warning and "/compact" in dash.alert.warning
    assert ("Diagnóstico", "Coste equivalente de la sesión: 0.0200 USD (no es un cargo)") in (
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
