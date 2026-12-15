"""Lanzador local: liga el servicio privado a la vida de la ventana."""

import argparse
import os
import subprocess
import sys
import tkinter as tk
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import messagebox

from agent_control_hub.widget import Widget
from agent_control_hub.widget_preferences import application_data


def config_for(service: Path, personal_dir: Path) -> Path:
    personal = personal_dir / "widget.local.json"
    return personal if personal.is_file() else service / "config.codex-preview.json"


def worker_args(python: Path, snapshot: Path, *, config: Path | None, demo: bool) -> list[str]:
    """La demo no toca configuración ni sesiones reales."""

    args = [
        str(python),
        "-m",
        "agent_control_hub.main",
        "--widget-output",
        str(snapshot),
        "--quiet",
    ]
    if demo:
        args.append("--mock")
    elif config is not None:
        args.extend(("--config", str(config)))
    return args


def _stop(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        # Solo el hijo creado por esta ventana, nunca otras sesiones.
        process.kill()
        process.wait(timeout=5)


def run(repo_root: Path) -> None:
    """Abre el panel desde .pyw en Windows o Terminal en macOS."""

    parser = argparse.ArgumentParser(description="Inicia el widget de Agent Control Hub.")
    from agent_control_hub import __version__

    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--demo", action="store_true", help="Solo datos simulados.")
    demo = parser.parse_args().demo
    root = tk.Tk()
    root.withdraw()
    service = repo_root / "service"
    try:
        python = Path(sys.executable)
        # pythonw oculta la consola; su hijo python.exe también arranca oculto.
        if os.name == "nt" and python.name.casefold() == "pythonw.exe":
            python = python.with_name("python.exe")
        config = None if demo else config_for(service, application_data())
        with TemporaryDirectory(prefix="agent-control-widget-") as workdir:
            snapshot = Path(workdir) / "snapshot.json"
            process = subprocess.Popen(
                worker_args(python, snapshot, config=config, demo=demo),
                cwd=service,
                # Old configurations may still export this key. Do not pass it on.
                env={
                    **{
                        key: value
                        for key, value in os.environ.items()
                        if key.upper() not in {"RUNWAYML_API_SECRET", "PYTHONPATH"}
                    },
                    "PYTHONPATH": str(service / "src"),
                },
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            try:
                widget = Widget(root, snapshot, demo=demo)
                widget.refresh()
                root.deiconify()

                def check_worker() -> None:
                    code = process.poll()
                    if code is None:
                        root.after(1000, check_worker)
                    else:
                        # Se conserva la ventana pero deja de mostrar cuotas como vigentes.
                        widget.worker_error = f"Servicio detenido (código {code})."
                        widget.draw()

                root.after(1000, check_worker)
                with suppress(KeyboardInterrupt):
                    root.mainloop()
            finally:
                _stop(process)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        # Un diagnóstico no debe volcar rutas privadas ni el stdout de los agentes.
        messagebox.showerror("Agent Control Hub", f"No se pudo iniciar: {type(error).__name__}.")
    finally:
        with suppress(tk.TclError):
            root.destroy()
