"""Pruebas de la lectura y presentación del widget (no abren ventanas)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from agent_control_hub import widget

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
SAMPLE = (
    '{"generated_at":"2026-01-01T12:00:00Z","platforms":[{"platform_id":"codex",'
    '"display_name":"Codex","status":"working","weekly_remaining_pct":0,'
    '"project":{"display_name":"demo","cwd_alias":"demo"}}]}'
)


def _text(path: Path, expanded: bool, now: datetime = NOW) -> str:
    lines = widget.build_lines(widget.load_snapshot(path), expanded, now)
    return "\n".join(text for text, _ in lines)


def test_compact_and_expanded_views(tmp_path: Path) -> None:
    path = tmp_path / "snapshot.json"
    path.write_text(SAMPLE, encoding="utf-8")
    compact = _text(path, False)
    # Un 0 % es un dato real y debe mostrarse.
    assert "semana 0%" in compact
    assert "demo" not in compact
    assert "Proyecto: demo" in _text(path, True)
    assert "Datos antiguos (5 min)" in _text(path, False, NOW + timedelta(minutes=5))


def test_unusable_files_are_rejected(tmp_path: Path) -> None:
    path = tmp_path / "snapshot.json"
    assert widget.load_snapshot(path) is None
    for content in ("{", "[]", "x" * (widget.MAX_FILE_BYTES + 1), "[" * 100_000):
        path.write_text(content, encoding="utf-8")
        assert widget.load_snapshot(path) is None
    assert "Sin datos" in _text(path, False)


def test_quota_status_ignores_activity_and_stale_values() -> None:
    snapshot = widget.DeviceSnapshot.model_validate_json(SAMPLE)
    platform = snapshot.platforms[0]
    platform.rolling_remaining_pct = 84
    lines = widget.build_lines(snapshot, False, NOW)
    assert lines[0][1] == widget.MUTED
    assert lines[1] == ("   Agotada · ventana 84% · semana 0%", widget.QUOTA_EXHAUSTED)

    platform.weekly_remaining_pct = 65
    lines = widget.build_lines(snapshot, False, NOW)
    assert lines[1][1] == widget.QUOTA_AVAILABLE
    assert "Disponible" in lines[1][0]

    lines = widget.build_lines(snapshot, False, NOW + timedelta(seconds=42))
    assert lines[0][0] == "⚠ Datos antiguos (42 s)"
    assert lines[1][1] == widget.MUTED
    assert lines[2] == ("   Cuota sin actualizar", widget.MUTED)

    platform.rolling_remaining_pct = platform.weekly_remaining_pct = None
    lines = widget.build_lines(snapshot, False, NOW)
    assert lines[1] == ("   Cuota no disponible", widget.MUTED)


def test_codex_uses_unrounded_quota_and_honors_stale_metadata() -> None:
    from agent_control_hub.models import RateLimitsSnapshot, RateLimitWindowSnapshot

    snapshot = widget.DeviceSnapshot.model_validate_json(SAMPLE)
    platform = snapshot.platforms[0]
    platform.rate_limits = RateLimitsSnapshot(
        limit_id="codex",
        source="test",
        updated_at=NOW,
        primary=RateLimitWindowSnapshot(
            used_percent=99.8,
            remaining_percent=0.2,
            window_minutes=300,
            resets_at=NOW + timedelta(hours=1),
        ),
    )
    lines = widget.build_lines(snapshot, False, NOW)
    assert lines[1] == ("   Disponible · ventana <1%", widget.QUOTA_AVAILABLE)
    platform.rate_limits.is_stale = True
    assert widget.build_lines(snapshot, False, NOW)[1] == (
        "   Cuota sin actualizar",
        widget.MUTED,
    )


def test_process_presence_is_independent_of_quota_and_worker() -> None:
    snapshot = widget.DeviceSnapshot.model_validate_json(SAMPLE)
    running = frozenset({"codex.exe"})
    lines = widget.build_lines(snapshot, True, NOW, running)
    assert lines[0] == ("● Codex  [working]", widget.QUOTA_AVAILABLE)
    assert lines[1][1] == widget.QUOTA_EXHAUSTED
    assert ("   Aplicación: abierta", widget.MUTED) in lines

    lines = widget.build_lines(snapshot, True, NOW, frozenset(), worker_stopped=True)
    assert lines[0] == ("● Codex  [working]", widget.MUTED)
    assert lines[1] == ("   Cuota sin actualizar", widget.MUTED)
    assert ("   Aplicación: no detectada", widget.MUTED) in lines
    assert widget.build_lines(snapshot, False, NOW)[0][0].startswith("○ ")


def test_compact_reset_targets_all_exhausted_windows() -> None:
    from agent_control_hub.models import RateLimitsSnapshot, RateLimitWindowSnapshot

    snapshot = widget.DeviceSnapshot.model_validate_json(SAMPLE)
    platform = snapshot.platforms[0]
    primary_reset, weekly_reset = NOW + timedelta(hours=3), NOW + timedelta(days=4)
    primary = RateLimitWindowSnapshot(
        used_percent=0, remaining_percent=100, window_minutes=300, resets_at=primary_reset
    )
    weekly = RateLimitWindowSnapshot(
        used_percent=100, remaining_percent=0, window_minutes=10080, resets_at=weekly_reset
    )
    platform.next_reset_at = primary_reset
    platform.rate_limits = RateLimitsSnapshot(
        source="test", limit_id="codex", updated_at=NOW, primary=primary, secondary=weekly
    )
    expected = f"   Se reactiva: {weekly_reset.astimezone():%d/%m a las %H:%M}"
    for expanded in (False, True):
        lines = widget.build_lines(snapshot, expanded, NOW)
        assert lines[2] == (expected, widget.WARNING)
        assert all("Reinicio:" not in text for text, _ in lines)
    primary.remaining_percent = 0
    assert widget.build_lines(snapshot, False, NOW)[2] == (expected, widget.WARNING)


def test_no_stale_or_invented_reset_in_compact_view() -> None:
    snapshot = widget.DeviceSnapshot.model_validate_json(SAMPLE)
    snapshot.platforms[0].next_reset_at = NOW - timedelta(seconds=1)
    assert widget.build_lines(snapshot, False, NOW)[2] == (
        "   Hora de reinicio no disponible",
        widget.WARNING,
    )
    stale = widget.build_lines(snapshot, False, NOW + timedelta(minutes=5))
    assert not any("reinicio" in text for text, _ in stale)


def test_copilot_displays_month_not_rolling_window() -> None:
    snapshot = widget.DeviceSnapshot.model_validate_json(SAMPLE)
    platform = snapshot.platforms[0]
    platform.platform_id = "copilot"
    platform.rolling_remaining_pct = 1
    platform.monthly_remaining_pct = 80
    assert widget.build_lines(snapshot, False, NOW)[1] == (
        "   Disponible · mes 80%",
        widget.QUOTA_AVAILABLE,
    )
