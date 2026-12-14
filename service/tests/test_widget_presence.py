"""Prueba las señales locales sin iniciar ningún agente."""

import os

import pytest

from agent_control_hub.widget_presence import (
    _external_names,
    application_is_open,
    read_windows_processes,
)


def test_does_not_count_cli_helpers_or_generic_editors() -> None:
    entries = [
        (10, 5, "pythonw.exe"),
        (11, 10, "python.exe"),
        (12, 11, "codex.exe"),
        (13, 11, "agy.exe"),
        (20, 5, "Antigravity.exe"),
        (21, 5, "Code.exe"),
    ]
    detected = _external_names(entries, own_pid=10)
    assert detected == {"antigravity.exe"}
    assert application_is_open("codex", detected) is False
    assert application_is_open("antigravity", detected) is True
    assert application_is_open("copilot", detected) is False
    assert application_is_open("codex", None) is None


@pytest.mark.skipif(os.name != "nt", reason="Requiere la API nativa de Windows")
def test_windows_native_process_probe() -> None:
    assert read_windows_processes() is not None


def test_github_desktop_agent_app_process_is_recognized() -> None:
    processes = _external_names([(20, 5, "GitHub.exe"), (21, 5, "GitHubDesktop.exe")], 10)
    assert processes == {"github.exe"}
    assert application_is_open("copilot", processes) is True
