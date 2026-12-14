"""Regresiones de las fuentes de cuota opcionales."""

import asyncio
import json
from datetime import datetime
from pathlib import Path

from pytest import MonkeyPatch

from agent_control_hub.adapters.antigravity import AntigravityAdapter, parse_usage
from agent_control_hub.adapters.copilot import read_monthly_usage


def test_antigravity_only_reads_supported_gemini_buckets() -> None:
    buckets = [
        {"id": "gemini-weekly", "remaining_fraction": 0.001},
        {"id": "gemini-5h", "remaining_fraction": 1, "disabled": True},
        {"id": "3p-weekly", "remaining_fraction": 0.8},
    ]
    command = {"name": "usage", "data": {"groups": [{"buckets": buckets}]}}
    payload = {"status": "SUCCESS", "command": command}
    assert parse_usage(json.dumps(payload).encode()) == {"weekly_remaining_pct": 1}
    buckets.append(buckets[0])
    assert parse_usage(json.dumps(payload).encode()) == {}
    assert parse_usage(b"not JSON") == {}


def test_copilot_keeps_consumed_credits_separate_from_remaining(tmp_path: Path) -> None:
    path = tmp_path / "usage.json"
    today = datetime.now().astimezone()
    record = {"product": "Copilot AI Credits", "unitType": "ai-credits", "grossQuantity": 12.5}
    report = {"timePeriod": {"year": today.year, "month": today.month}, "usageItems": [record]}
    path.write_text(json.dumps(report), encoding="utf-8")
    assert read_monthly_usage(path) == 12.5
    report["timePeriod"]["year"] -= 1
    path.write_text(json.dumps(report), encoding="utf-8")
    assert read_monthly_usage(path) is None


def test_antigravity_diagnostic_and_explicit_executable(
    monkeypatch: MonkeyPatch, tmp_path: Path
) -> None:
    executable = tmp_path / "agy.exe"
    calls: list[str] = []

    def query(_adapter: AntigravityAdapter, command: str) -> dict[str, int]:
        calls.append(command)
        return {"weekly_remaining_pct": 100}

    monkeypatch.setattr(AntigravityAdapter, "_query", query)
    missing = asyncio.run(AntigravityAdapter(executable).collect())
    assert missing.status_message == "CLI no encontrada: comprueba agy."
    assert not calls

    executable.touch()
    found = asyncio.run(AntigravityAdapter(executable).collect())
    assert found.weekly_remaining_pct == 100
    assert calls == [str(executable)]


def test_windows_preview_keeps_all_four_platforms_in_a_new_zip() -> None:
    from agent_control_hub.adapter_factory import build_adapter_selection
    from agent_control_hub.config import load_settings

    config = Path(__file__).resolve().parents[1] / "config.codex-preview.json"
    selection = build_adapter_selection(load_settings(config))
    assert selection.visible_platform_ids == {"codex", "hermes", "antigravity", "copilot"}
