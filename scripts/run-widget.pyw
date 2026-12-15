"""Arranque de Windows sin consola; mantiene el acceso directo existente."""

import sys
from pathlib import Path

if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    # The venv may still have an editable install pointing to a previous ZIP.
    sys.path.insert(0, str(root / "service" / "src"))
    from agent_control_hub.widget_launcher import run

    run(root)
