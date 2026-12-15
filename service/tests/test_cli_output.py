"""Pruebas de exportación de instantáneas para el visor del PC."""

import json
from pathlib import Path

import pytest

from agent_control_hub.main import build_parser, main


def test_cli_writes_valid_snapshot_file(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Genera un JSON completo mediante la misma CLI que usará WAMP."""

    output_path = tmp_path / "web" / "snapshot.json"
    arguments = build_parser().parse_args(
        ["--once", "--mock", "--output", str(output_path)],
    )

    exit_code = main(arguments)

    assert exit_code == 0
    assert output_path.is_file()
    payload = json.loads(output_path.read_text(encoding="utf-8"))
    assert payload["type"] == "snapshot"
    assert payload["platforms"]
    assert not (output_path.parent / ".snapshot.json.tmp").exists()
    assert json.loads(capsys.readouterr().out)["type"] == "snapshot"


def test_widget_quiet_mode_never_prints_snapshot(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    output_path = tmp_path / "snapshot.json"
    args = build_parser().parse_args(["--once", "--mock", "--quiet", "--output", str(output_path)])
    assert main(args) == 0
    assert json.loads(output_path.read_text(encoding="utf-8"))["type"] == "snapshot"
    assert capsys.readouterr().out == ""


def test_widget_output_is_private_and_cannot_be_combined_with_public_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "private.json"
    call = ["--once", "--mock", "--quiet", "--widget-output", str(path)]
    assert main(build_parser().parse_args(call)) == 0
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["snapshot"]["type"] == "snapshot"
    assert payload["codex"] is None and capsys.readouterr().out == ""
    with pytest.raises(ValueError, match="privada"):
        main(build_parser().parse_args([*call, "--output", str(tmp_path / "public.json")]))
