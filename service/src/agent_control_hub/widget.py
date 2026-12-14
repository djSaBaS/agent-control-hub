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
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic

from agent_control_hub.models import DeviceSnapshot, PlatformSnapshot
from agent_control_hub.widget_presence import application_is_open, read_windows_processes

# --- 1. Configuración ---------------------------------------------------------
REFRESH_MS = 2000
STALE_SECONDS = 30
MAX_FILE_BYTES = 1_048_576
WIDTH_PX = 320
BACKGROUND = "#111827"
TEXT = "#f9fafb"
MUTED = "#9ca3af"
WARNING = "#fbbf24"
QUOTA_AVAILABLE = "#34d399"
QUOTA_EXHAUSTED = "#f87171"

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
def _quota(platform: PlatformSnapshot, snapshot_stale: bool) -> Line:
    """Distingue capacidad confirmada, agotamiento y ausencia de evidencia."""

    limits = platform.rate_limits
    if snapshot_stale or (limits is not None and limits.is_stale):
        return "Cuota sin actualizar", MUTED

    # Codex conserva la precisión original en rate_limits. El entero visible
    # puede redondear a cero sin que la ventana esté realmente agotada.
    values: tuple[float | None, float | None] = (
        platform.rolling_remaining_pct,
        platform.weekly_remaining_pct,
    )
    labels = ("ventana", "semana")
    if platform.platform_id == "copilot":
        values = (platform.monthly_remaining_pct, None)
        labels = ("mes", "semana")
    if limits is not None:
        values = (
            limits.primary.remaining_percent if limits.primary else None,
            limits.secondary.remaining_percent if limits.secondary else None,
        )
    parts = []
    remaining = [value for value in values if value is not None]
    for label, value in zip(labels, values, strict=True):
        if value is not None:
            amount = "<1%" if 0 < value < 1 else f"{round(value)}%"
            parts.append(f"{label} {amount}")
    if not remaining:
        detail = (
            platform.status_message if platform.platform_id in {"antigravity", "copilot"} else None
        )
        return detail or "Cuota no disponible", MUTED
    if 0 in remaining:
        return f"Agotada · {' · '.join(parts)}", QUOTA_EXHAUSTED
    return f"Disponible · {' · '.join(parts)}", QUOTA_AVAILABLE


def _exhausted_reset(platform: PlatformSnapshot, now: datetime) -> Line:
    """Muestra el desbloqueo efectivo de las ventanas agotadas, no el primer reinicio."""

    limits = platform.rate_limits
    if limits is not None:
        due = [
            window.resets_at
            for window in (limits.primary, limits.secondary)
            if window is not None and window.remaining_percent == 0
        ]
    elif platform.platform_id in {"antigravity", "copilot"} and platform.next_reset_at is not None:
        due = [platform.next_reset_at]
    else:
        # La fecha genérica de un snapshot antiguo de Codex puede pertenecer
        # a la ventana que aún está disponible; no usarla para desbloqueo.
        due = []
    # Con varias ventanas bloqueadas solo sirve la última hora confirmada.
    if due and all(reset.tzinfo is not None and reset > now for reset in due):
        local = max(due).astimezone()
        return f"   Se reactiva: {local:%d/%m a las %H:%M}", WARNING
    return "   Hora de reinicio no disponible", WARNING


def _detail(platform: PlatformSnapshot, show_reset: bool) -> list[Line]:
    """Bloque ampliado de una plataforma. Los campos vacíos se omiten."""

    task = platform.task
    reset = platform.next_reset_at if show_reset else None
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


def build_lines(
    snapshot: DeviceSnapshot | None,
    expanded: bool,
    now: datetime,
    processes: frozenset[str] | None = None,
    worker_stopped: bool = False,
) -> list[Line]:
    """Convierte el snapshot en las líneas que dibuja la ventana."""

    if snapshot is None:
        return [("Sin datos. Arranca el servicio.", WARNING)]

    lines: list[Line] = []
    age = (now - snapshot.generated_at.astimezone(UTC)).total_seconds()
    stale = age > STALE_SECONDS
    if stale:
        duration = f"{int(age)} s" if age < 60 else f"{int(age // 60)} min"
        lines.append((f"⚠ Datos antiguos ({duration})", WARNING))

    for platform in snapshot.platforms:
        quota, color = _quota(platform, stale or worker_stopped)
        opened = application_is_open(platform.platform_id, processes)
        dot = "○" if opened is None else "●"
        status = (
            "app abierta"
            if opened and platform.status.value == "offline"
            else platform.status.value
        )
        lines.append(
            (
                f"{dot} {platform.display_name}  [{status}]",
                QUOTA_AVAILABLE if opened else MUTED,
            )
        )
        lines.append((f"   {quota}", color))
        exhausted = color == QUOTA_EXHAUSTED
        if exhausted:
            lines.append(_exhausted_reset(platform, now))
        if expanded:
            presence = {True: "abierta", False: "no detectada", None: "sin comprobar"}
            lines.append((f"   Aplicación: {presence[opened]}", MUTED))
            lines += _detail(
                platform, show_reset=not exhausted and not stale and not worker_stopped
            )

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
        self.worker_error: str | None = None
        self.processes: frozenset[str] | None = None
        self._presence_pool = ThreadPoolExecutor(max_workers=1) if os.name == "nt" else None
        self._presence_result: Future[frozenset[str] | None] | None = None
        self._next_presence = 0.0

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
        root.bind("<Destroy>", self._stop_presence)

    def _stop_presence(self, event: "tk.Event[tk.Misc]") -> None:
        """Cierra el monitor únicamente al destruir la ventana raíz."""

        if event.widget is self.root and self._presence_pool is not None:
            self._presence_pool.shutdown(wait=False, cancel_futures=True)

    def _refresh_presence(self) -> None:
        """Actualiza nombres en segundo plano, sin bloquear Tkinter."""

        if self._presence_pool is None:
            return
        if self._presence_result is not None and self._presence_result.done():
            self.processes = self._presence_result.result()
            self._presence_result = None
        if self._presence_result is None and monotonic() >= self._next_presence:
            self._presence_result = self._presence_pool.submit(read_windows_processes)
            self._next_presence = monotonic() + 10

    def refresh(self) -> None:
        """Relee el archivo y programa la siguiente lectura."""

        # Si una lectura falla se conserva la anterior; el aviso de antigüedad la delata.
        self.snapshot = load_snapshot(self.path) or self.snapshot
        self._refresh_presence()
        self.draw()
        self.root.after(REFRESH_MS, self.refresh)

    def draw(self) -> None:
        """Redibuja solo cuando cambia el contenido, para evitar parpadeos."""

        lines = build_lines(
            self.snapshot,
            self.expanded,
            datetime.now(UTC),
            self.processes,
            worker_stopped=self.worker_error is not None,
        )
        if self.worker_error is not None:
            lines.insert(0, (self.worker_error, WARNING))
        if lines == self.shown:
            return
        self.shown = lines
        for child in self.frame.winfo_children():
            child.destroy()
        # Separador invisible que fija el ancho de la ventana.
        tk.Frame(self.frame, width=WIDTH_PX, height=0, bg=BACKGROUND).pack()
        for text, color in lines:
            parent = self.frame
            if text.startswith(("● ", "○ ")):
                parent = tk.Frame(self.frame, bg=BACKGROUND)
                parent.pack(fill="x")
                tk.Label(parent, text=text[0], fg=color, bg=BACKGROUND).pack(side="left")
                text, color = text[2:], TEXT
            tk.Label(
                parent,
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
