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
