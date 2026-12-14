"""Regresiones de las fuentes de cuota opcionales."""

import json
from datetime import datetime
from pathlib import Path

from agent_control_hub.adapters.antigravity import parse_usage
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
