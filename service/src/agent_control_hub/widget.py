"""Widget de escritorio que muestra el último snapshot del servicio.

Mapa del módulo:
    1. Configuración  -> tamaños, colores y límites.
    2. Datos          -> lectura y validación de snapshot.json.
    3. Presentación   -> qué texto se muestra (sin interfaz, fácil de probar).
    4. Ventana        -> Tkinter: dibujo, arrastre, expandir y cerrar.
    5. Arranque       -> argumentos de línea de comandos.

El widget solo lee un archivo local: no abre puertos ni usa credenciales.
"""

import argparse
import os
import tkinter as tk
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path

from agent_control_hub.models import DeviceSnapshot, PlatformSnapshot

# --- 1. Configuración ---------------------------------------------------------
REFRESH_MS = 2000
STALE_SECONDS = 30
MAX_FILE_BYTES = 1_048_576
WIDTH_PX = 320
BACKGROUND = "#111827"
TEXT = "#f9fafb"
MUTED = "#9ca3af"
WARNING = "#fbbf24"
STATUS_COLORS = {"working": "#60a5fa", "completed": "#34d399", "error": "#f87171"}

# Una línea visible: (texto, color).
Line = tuple[str, str]


# --- 2. Datos -----------------------------------------------------------------
def default_snapshot_path() -> Path:
    """Ruta donde los scripts de vista previa publican el snapshot."""

    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "AgentControlHub" / "viewer" / "snapshot.json"


def load_snapshot(path: Path) -> DeviceSnapshot | None:
    """Lee y valida el snapshot; devuelve None si no se puede usar.

    El archivo se trata como entrada no confiable: se limita su tamaño y se
    valida con el mismo modelo que usa el servicio.
    """

    try:
        with path.open("rb") as handle:
            raw = handle.read(MAX_FILE_BYTES + 1)
        if len(raw) > MAX_FILE_BYTES:
            return None
        return DeviceSnapshot.model_validate_json(raw)
    except (OSError, ValueError):
        # Archivo ausente, bloqueado por Windows, a medias o con otro formato.
        return None


# --- 3. Presentación ----------------------------------------------------------
def _quota(platform: PlatformSnapshot) -> str:
    """Cuotas restantes; solo muestra las que la plataforma publica."""

    parts = []
    if platform.rolling_remaining_pct is not None:
        parts.append(f"ventana {platform.rolling_remaining_pct}%")
    if platform.weekly_remaining_pct is not None:
        parts.append(f"semana {platform.weekly_remaining_pct}%")
    return " · ".join(parts)


def _detail(platform: PlatformSnapshot) -> list[Line]:
    """Bloque ampliado de una plataforma. Los campos vacíos se omiten."""

    task = platform.task
    reset = platform.next_reset_at
    fields = [
        ("Proyecto", platform.project.display_name if platform.project else None),
        ("Modelo", platform.session.model_name if platform.session else None),
        ("Objetivo", task.objective if task else None),
        ("Actividad", task.activity if task else None),
        ("Resultado", task.last_result if task else None),
        ("Reinicio", reset.astimezone().strftime("%d/%m %H:%M") if reset else None),
    ]
    lines = [(f"   {name}: {value}", MUTED) for name, value in fields if value]
    lines += [(f"   • {item.label}", MUTED) for item in platform.recent_activity[:3]]
    return lines


def build_lines(snapshot: DeviceSnapshot | None, expanded: bool, now: datetime) -> list[Line]:
    """Convierte el snapshot en las líneas que dibuja la ventana."""

    if snapshot is None:
        return [("Sin datos. Arranca el servicio.", WARNING)]

    lines: list[Line] = []
    age = (now - snapshot.generated_at.astimezone(UTC)).total_seconds()
    if age > STALE_SECONDS:
        lines.append((f"⚠ Datos antiguos ({int(age // 60)} min)", WARNING))

    for platform in snapshot.platforms:
        color = STATUS_COLORS.get(platform.status.value, TEXT)
        lines.append((f"● {platform.display_name}  [{platform.status.value}]", color))
        if platform.platform_id == "copilot" and platform.status_message:
            lines.append((f"   {platform.status_message}", MUTED))
        if quota := _quota(platform):
            lines.append((f"   {quota}", TEXT))
        elif platform.platform_id == "antigravity" and platform.status_message:
            lines.append((f"   {platform.status_message}", MUTED))
        if expanded:
            lines += _detail(platform)

    if expanded:
        lines += [(f"⚠ {a.title}: {a.message}", WARNING) for a in snapshot.alerts[-3:]]
    return lines or [("No hay plataformas visibles.", MUTED)]


# --- 4. Ventana ---------------------------------------------------------------
class Widget:
    """Ventana sin bordes, siempre visible.

    Clic: amplía o contrae. Arrastrar: mueve. Clic derecho: cierra.
    """

    def __init__(self, root: tk.Tk, path: Path) -> None:
        self.root = root
        self.path = path
        self.expanded = False
        self.snapshot: DeviceSnapshot | None = None
        self.shown: list[Line] = []
        self.press = (0, 0)
        self.origin = (0, 0)
        self.dragged = False

        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.configure(bg=BACKGROUND)
        root.geometry(f"+{root.winfo_screenwidth() - WIDTH_PX - 20}+20")
        self.frame = tk.Frame(root, bg=BACKGROUND, padx=10, pady=8)
        self.frame.pack()

        root.bind("<ButtonPress-1>", self.on_press)
        root.bind("<B1-Motion>", self.on_drag)
        root.bind("<ButtonRelease-1>", self.on_release)
        root.bind("<Button-3>", lambda _event: root.destroy())

    def refresh(self) -> None:
        """Relee el archivo y programa la siguiente lectura."""

        # Si una lectura falla se conserva la anterior; el aviso de antigüedad la delata.
        self.snapshot = load_snapshot(self.path) or self.snapshot
        self.draw()
        self.root.after(REFRESH_MS, self.refresh)

    def draw(self) -> None:
        """Redibuja solo cuando cambia el contenido, para evitar parpadeos."""

        lines = build_lines(self.snapshot, self.expanded, datetime.now(UTC))
        if lines == self.shown:
            return
        self.shown = lines
        for child in self.frame.winfo_children():
            child.destroy()
        # Separador invisible que fija el ancho de la ventana.
        tk.Frame(self.frame, width=WIDTH_PX, height=0, bg=BACKGROUND).pack()
        for text, color in lines:
            tk.Label(
                self.frame,
                text=text,
                fg=color,
                bg=BACKGROUND,
                anchor="w",
                justify="left",
                wraplength=WIDTH_PX,
                font=("Segoe UI", 9),
            ).pack(fill="x")

    def on_press(self, event: "tk.Event[tk.Misc]") -> None:
        self.press = (event.x_root, event.y_root)
        self.origin = (self.root.winfo_x(), self.root.winfo_y())
        self.dragged = False

    def on_drag(self, event: "tk.Event[tk.Misc]") -> None:
        dx, dy = event.x_root - self.press[0], event.y_root - self.press[1]
        # Margen de 4 px para que un clic tembloroso no cuente como arrastre.
        if self.dragged or abs(dx) + abs(dy) > 4:
            self.dragged = True
            self.root.geometry(f"+{self.origin[0] + dx}+{self.origin[1] + dy}")

    def on_release(self, _event: "tk.Event[tk.Misc]") -> None:
        if not self.dragged:
            self.expanded = not self.expanded
            self.draw()


# --- 5. Arranque --------------------------------------------------------------
def run() -> None:
    """Punto de entrada del comando agent-control-widget."""

    parser = argparse.ArgumentParser(description="Widget de Agent Control Hub.")
    parser.add_argument("--snapshot", type=Path, default=default_snapshot_path())
    args = parser.parse_args()
    root = tk.Tk()
    Widget(root, args.snapshot).refresh()
    with suppress(KeyboardInterrupt):
        root.mainloop()


if __name__ == "__main__":
    run()
