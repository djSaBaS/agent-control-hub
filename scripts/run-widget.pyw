"""Arranque de Windows sin consola; mantiene el acceso directo existente."""

from pathlib import Path

from agent_control_hub.widget_launcher import run

if __name__ == "__main__":
    run(Path(__file__).resolve().parents[1])
