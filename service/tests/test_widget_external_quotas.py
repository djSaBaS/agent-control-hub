"""Regresiones de las fuentes de cuota opcionales."""

import asyncio
import json
from datetime import datetime
from pathlib import Path

from pytest import MonkeyPatch

from agent_control_hub.adapters.antigravity import AntigravityAdapter, QuotaRead, parse_usage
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

    def query(_adapter: AntigravityAdapter, command: str) -> QuotaRead:
        calls.append(command)
        return QuotaRead({"weekly_remaining_pct": (100, None)})

    monkeypatch.setattr(AntigravityAdapter, "_query", query)
    missing = asyncio.run(AntigravityAdapter(executable).collect())
    assert missing.status_message == "CLI no encontrada: instala Antigravity CLI (agy)."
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


def test_copilot_monthly_quota_keeps_real_zero_and_rejects_bad_data() -> None:
    from agent_control_hub.adapters.copilot_quota import normalize_chat_quota

    assert normalize_chat_quota(0, 50, False, "2027-01-01T00:00:00Z") == (
        0,
        datetime.fromisoformat("2027-01-01T00:00:00Z"),
    )
    assert normalize_chat_quota(0.1, 50, False, "2027-01-01") == (1, None)
    for remaining in (True, -1, 110, float("nan")):
        assert normalize_chat_quota(remaining, 50, False, None) is None
    assert normalize_chat_quota(90, -1, True, None) is None


def test_copilot_monthly_quota_polls_once_and_stays_separate(
    monkeypatch: MonkeyPatch, tmp_path: Path
) -> None:
    from agent_control_hub.adapters import copilot

    calls: list[str] = []
    executable = str(tmp_path / "copilot.exe")

    async def quota(command: str) -> tuple[int, datetime | None]:
        calls.append(command)
        return 84, None

    monkeypatch.setattr(copilot.shutil, "which", lambda _name: executable)
    monkeypatch.setattr(copilot, "query_chat_quota", quota)
    adapter = copilot.CopilotAdapter()
    for _ in range(2):
        snap = asyncio.run(adapter.collect())
        assert snap.monthly_remaining_pct == 84
        assert snap.rolling_remaining_pct is None
        assert snap.weekly_remaining_pct is None
        assert snap.status_message == "Cuota mensual de Chat"
    assert calls == [executable]


def test_antigravity_reset_is_not_taken_from_the_available_window() -> None:
    from agent_control_hub.adapters.antigravity import _next_reset, _parse_quotas

    weekly = {"id": "gemini-weekly", "remaining_fraction": 0}
    rolling = {
        "id": "gemini-5h",
        "remaining_fraction": 1,
        "reset_time": "2026-12-14T12:18:00Z",
    }
    groups = [{"buckets": [weekly, rolling]}]
    payload = {"status": "SUCCESS", "command": {"name": "usage", "data": {"groups": groups}}}
    assert _next_reset(_parse_quotas(json.dumps(payload).encode())) is None
    weekly["reset_time"] = "2026-12-18T12:18:00Z"
    assert _next_reset(_parse_quotas(json.dumps(payload).encode())) == datetime.fromisoformat(
        "2026-12-18T12:18:00Z"
    )


def test_copilot_sdk_asks_only_for_quota_and_releases_cli(
    monkeypatch: MonkeyPatch, tmp_path: Path
) -> None:
    from types import SimpleNamespace

    from agent_control_hub.adapters import copilot_quota

    path = str(tmp_path / "copilot.exe")
    calls: list[str] = []
    simulated = SimpleNamespace(
        remaining_percentage=72.0,
        entitlement_requests=50,
        is_unlimited_entitlement=False,
        reset_date=None,
    )

    class Client:
        async def start(self) -> None:
            calls.append("start")

        async def force_stop(self) -> None:
            calls.append("stop")

        @property
        def rpc(self) -> SimpleNamespace:
            async def get_quota(request: object) -> SimpleNamespace:
                assert request == {}
                calls.append("quota")
                return SimpleNamespace(quota_snapshots={"chat": simulated})

            return SimpleNamespace(account=SimpleNamespace(get_quota=get_quota))

    def make_runtime(*, path: str, env: dict[str, str]) -> str:
        assert not {"GH_TOKEN", "COPILOT_GITHUB_TOKEN"} & env.keys()
        return path

    def make_client(**options: object) -> Client:
        assert options["runtime"] == path
        assert options["mode"] == "coding-agent"
        assert options["github"] == {"use_logged_in_user": True}
        return Client()

    sdk = SimpleNamespace(
        CopilotClient=make_client,
        RuntimeConnection=SimpleNamespace(for_spawned_stdio=make_runtime),
    )
    rpc = SimpleNamespace(AccountGetQuotaRequest=dict)
    monkeypatch.setattr(
        copilot_quota, "import_module", lambda name: sdk if name == "copilot" else rpc
    )
    monkeypatch.setenv("GH_TOKEN", "prueba")
    monkeypatch.setenv("COPILOT_GITHUB_TOKEN", "prueba")
    assert asyncio.run(copilot_quota.query_chat_quota(path)) == (72, None)
    assert calls == ["start", "quota", "stop"]


def test_antigravity_keeps_last_reading_only_as_stale_then_recovers(
    monkeypatch: MonkeyPatch, tmp_path: Path
) -> None:
    from agent_control_hub.adapters import antigravity

    clock = [0.0]
    executable = tmp_path / "agy.exe"
    executable.touch()
    reads = [
        QuotaRead({"weekly_remaining_pct": (94, None)}),
        QuotaRead({}, "Antigravity no respondió a tiempo."),
        QuotaRead({"weekly_remaining_pct": (88, None)}),
    ]
    monkeypatch.setattr(antigravity, "monotonic", lambda: clock[0])
    monkeypatch.setattr(AntigravityAdapter, "_query", lambda *_args: reads.pop(0))
    adapter = AntigravityAdapter(executable)
    assert asyncio.run(adapter.collect()).weekly_remaining_pct == 94
    clock[0] = 300
    missed = asyncio.run(adapter.collect())
    assert missed.status_reason == "quota_stale"
    assert missed.weekly_remaining_pct is None
    assert "Semana 94%" in (missed.status_message or "")
    clock[0] = 344
    assert asyncio.run(adapter.collect()) == missed
    clock[0] = 345
    recovered = asyncio.run(adapter.collect())
    assert recovered.status_reason is None and recovered.weekly_remaining_pct == 88


def test_antigravity_expired_fallback_is_not_shown_or_queried_twice(
    monkeypatch: MonkeyPatch, tmp_path: Path
) -> None:
    from agent_control_hub.adapters import antigravity

    clock = [0.0]
    executable = tmp_path / "agy.exe"
    executable.touch()
    reads = [QuotaRead({"weekly_remaining_pct": (100, None)})] + [
        QuotaRead({}, "Antigravity no respondió a tiempo.")
    ] * 3
    monkeypatch.setattr(antigravity, "monotonic", lambda: clock[0])
    monkeypatch.setattr(AntigravityAdapter, "_query", lambda *_args: reads.pop(0))
    adapter = AntigravityAdapter(executable)
    for check_time in (0, 300, 345, 465):
        clock[0] = check_time
        asyncio.run(adapter.collect())
    clock[0] = 600
    expired = asyncio.run(adapter.collect())
    assert expired.status_reason is None
    assert expired.weekly_remaining_pct is None
    assert expired.status_message == "Antigravity no respondió a tiempo."


def test_antigravity_ignores_disabled_copy_and_keeps_independent_window() -> None:
    buckets = [
        {"id": "gemini-weekly", "remaining_fraction": 0.8, "disabled": True},
        {"id": "gemini-weekly", "remaining_fraction": 0.6},
        {"id": "gemini-5h", "remaining_fraction": 0},
        {"id": "gemini-5h", "remaining_fraction": 1},
    ]
    payload = {
        "status": "SUCCESS",
        "command": {
            "name": "usage",
            "data": {
                "groups": [{"buckets": buckets}],
            },
        },
    }
    assert parse_usage(json.dumps(payload).encode()) == {"weekly_remaining_pct": 60}
