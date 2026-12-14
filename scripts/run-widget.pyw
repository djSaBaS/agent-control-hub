"""Run the Windows widget and own its hidden local data process."""

import os
import subprocess
import sys
import tempfile
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from agent_control_hub.widget import Widget


def run() -> None:
    service = Path(__file__).resolve().parents[1] / "service"
    root = tk.Tk()
    root.withdraw()
    try:
        if os.name != "nt":
            raise ValueError("Este lanzador es solo para Windows.")
        # pythonw keeps this process windowless; python.exe lets the worker report
        # normal exit codes, while CREATE_NO_WINDOW suppresses its console.
        python = Path(sys.executable).with_name("python.exe")
        config = service / "config.codex-preview.json"
        # Una configuración personal opcional sobrevive a descargar otro ZIP.
        app_data = os.environ.get("LOCALAPPDATA")
        if app_data:
            local_config = Path(app_data) / "AgentControlHub" / "widget.local.json"
            if local_config.is_file():
                config = local_config
        with tempfile.TemporaryDirectory(prefix="agent-control-widget-") as workdir:
            snapshot = Path(workdir) / "snapshot.json"
            process = subprocess.Popen(
                [
                    str(python),
                    "-m",
                    "agent_control_hub.main",
                    "--config",
                    str(config),
                    "--output",
                    str(snapshot),
                    "--quiet",
                ],
                cwd=service,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            try:
                widget = Widget(root, snapshot)
                widget.refresh()
                root.deiconify()

                def check_worker() -> None:
                    code = process.poll()
                    if code is None:
                        root.after(1000, check_worker)
                        return
                    # No cerrar ni descartar la última captura por un fallo
                    # del servicio. El widget marcará la cuota como antigua.
                    widget.worker_error = f"Servicio detenido (código {code})."
                    widget.draw()

                root.after(1000, check_worker)
                root.mainloop()
            finally:
                # The worker belongs to this instance; don't stop other copies.
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=5)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        messagebox.showerror("Agent Control Hub", str(error))


if __name__ == "__main__":
    run()
