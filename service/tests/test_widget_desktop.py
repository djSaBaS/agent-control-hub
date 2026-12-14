"""Prueba coordenadas virtuales y arranque sin depender de un monitor físico."""

import os
from pathlib import Path

import pytest

from agent_control_hub.widget_desktop import (
    WorkArea,
    _windows_work_area,
    absolute_geometry,
)
from agent_control_hub.widget_launcher import config_for, worker_args


@pytest.mark.parametrize(
    ("monitor", "target", "expected"),
    [
        (WorkArea(1920, 0, 3520, 900), (2040, 100), (2040, 100)),
        (WorkArea(-1600, 0, 0, 900), (-1430, 80), (-1430, 80)),
        (WorkArea(0, -900, 1600, 0), (100, -500), (100, -500)),
        (WorkArea(-1600, -900, 0, 0), (-225, -99), (-390, -400)),
    ],
)
def test_fit_keeps_coordinates_in_selected_monitor(
    monitor: WorkArea, target: tuple[int, int], expected: tuple[int, int]
) -> None:
    assert monitor.fit(*target, 390, 400) == expected


def test_tk_absolute_offsets_keep_negative_coordinates() -> None:
    assert absolute_geometry(390, 400, -1600, -900) == "390x400+-1600+-900"


@pytest.mark.skipif(os.name != "nt", reason="Requiere Win32")
def test_windows_native_monitor_probe() -> None:
    area = _windows_work_area(0, 0)
    assert area is not None and area.width > 0 and area.height > 0


def test_demo_never_passes_personal_configuration(tmp_path: Path) -> None:
    executable = tmp_path / "python"
    path = tmp_path / "capture.json"
    cfg = tmp_path / "widget.local.json"
    cfg.touch()
    assert config_for(tmp_path, tmp_path) == cfg
    demo = worker_args(executable, path, config=cfg, demo=True)
    live = worker_args(executable, path, config=cfg, demo=False)
    assert demo[-1] == "--mock" and "--config" not in demo
    assert live[-2:] == ["--config", str(cfg)] and "--mock" not in live
    assert all("--quiet" in command for command in (demo, live))
    assert "--port" not in live
