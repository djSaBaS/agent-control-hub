"""Panel Tk: conserva su interfaz pública y solo consume el snapshot local."""

from __future__ import annotations

import argparse
import os
import tkinter as tk
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import suppress
from datetime import UTC, datetime
from functools import partial
from itertools import pairwise
from pathlib import Path
from time import monotonic
from tkinter import font, ttk
from typing import Any, Literal

from agent_control_hub import __version__
from agent_control_hub import widget_style as s
from agent_control_hub.models import DeviceSnapshot, PlatformSnapshot
from agent_control_hub.widget_capture import WidgetCapture
from agent_control_hub.widget_desktop import WorkArea, absolute_geometry, work_area
from agent_control_hub.widget_preferences import (
    OPTIONAL_PROVIDERS,
    Preferences,
    application_data,
    load_preferences,
    preferences_path,
    save_preferences,
)
from agent_control_hub.widget_presence import EXECUTABLES, read_windows_processes
from agent_control_hub.widget_statusline import NAMES, read_statuslines
from agent_control_hub.widget_style import Metrics
from agent_control_hub.widget_view import Dashboard, make_dashboard
from agent_control_hub.widget_widgets import AgentCard, Tooltip, button, label

REFRESH_MS = 2000
MAX_FILE_BYTES = 1_048_576


def default_snapshot_path() -> Path:
    return application_data() / "viewer" / "snapshot.json"


def load_capture(path: Path) -> WidgetCapture | None:
    """Limita el archivo y valida su esquema; conserva el anterior si es inválido."""

    try:
        with path.open("rb") as handle:
            raw = handle.read(MAX_FILE_BYTES + 1)
        if len(raw) > MAX_FILE_BYTES:
            return None
        try:
            return WidgetCapture.model_validate_json(raw)
        except ValueError:
            # Existing external snapshots are still supported, without private detail.
            return WidgetCapture(snapshot=DeviceSnapshot.model_validate_json(raw))
    except (OSError, ValueError):
        return None


def load_snapshot(path: Path) -> DeviceSnapshot | None:
    capture = load_capture(path)
    return capture.snapshot if capture else None


class Widget:
    """Una línea en reposo, tarjetas breves y detalles por agente."""

    def __init__(
        self,
        root: tk.Tk,
        path: Path,
        preference_file: Path | None = None,
        *,
        demo: bool = False,
    ) -> None:
        self.root, self.path = root, path
        families = {family.casefold() for family in font.families(root)}
        if "segoe ui" not in families:
            s.FONT = str(font.nametofont("TkDefaultFont", root=root).actual("family"))
        self.preference_file = preference_file or preferences_path()
        self.preferences = Preferences() if demo else load_preferences(self.preference_file)
        self.metrics = Metrics(min(2.5, max(0.75, root.winfo_fpixels("1i") / 96)))
        self.snapshot: DeviceSnapshot | None = None
        self.worker_error: str | None = None
        self.processes: frozenset[str] | None = None
        self.pool = ThreadPoolExecutor(max_workers=2)
        self._demo = demo
        self._presence_result: Future[frozenset[str] | None] | None = None
        self._snapshot_result: Future[WidgetCapture | None] | None = None
        self._capture: WidgetCapture | None = None
        self._metrics_result: Future[tuple[PlatformSnapshot, ...]] | None = None
        self._metrics: tuple[PlatformSnapshot, ...] = ()
        self._next_presence = 0.0
        self.model: Dashboard | None = None
        self.cards: dict[str, AgentCard] = {}
        self.expanded: set[str] = set()
        self.quiet_expanded: set[str] = set()
        self.list_override: bool | None = None
        self.list_visible = True
        self._layout_pending = False
        self._inner_width = 0
        self._card_order: tuple[str, ...] = ()
        self._scroll_region: tuple[int, int, int, int] | None = None
        self._placement: tuple[int, int, int, int] | None = None
        self.drag_origin = (0, 0)
        self.drag_pointer = (0, 0)
        self.resize_origin = (0, 0)
        self.dragging = False
        self._alert_key: tuple[tuple[str, int], ...] = ()
        self._pulse_job: str | None = None
        self._settings_window: tk.Toplevel | None = None

        root.title("Agentes IA")
        root.overrideredirect(True)
        root.attributes("-topmost", self.preferences.topmost)
        root.configure(bg=s.BG)
        self._build_header()
        self._build_content()
        root.bind("<Button-3>", lambda _event: root.destroy())
        if root.tk.call("tk", "windowingsystem") == "aqua":
            root.bind("<Command-w>", lambda _event: root.destroy())
            root.bind("<Button-2>", lambda _event: root.destroy())
            root.bind("<Control-Button-1>", lambda _event: root.destroy())
        root.bind("<Escape>", lambda _event: self.toggle_list())
        root.bind("<Destroy>", self._stop)
        root.bind("<MouseWheel>", self._wheel)
        root.bind("<Button-4>", lambda _event: self._scroll(-1))
        root.bind("<Button-5>", lambda _event: self._scroll(1))
        root.bind("<Prior>", lambda _event: self._scroll(-1, "pages"))
        root.bind("<Next>", lambda _event: self._scroll(1, "pages"))
        self.draw()

    def _build_header(self) -> None:
        m = self.metrics
        head = tk.Frame(self.root, bg=s.BG, padx=m.px(10), pady=m.px(7))
        self.header = head
        head.pack(fill="x")
        icon = tk.Canvas(
            head, width=m.px(25), height=m.px(24), bg=s.CONTROL, bd=0, highlightthickness=0
        )
        self.icon = icon
        self.icon_line = icon.create_line(
            *(m.px(x) for x in (4, 13, 8, 13, 11, 7, 15, 18, 19, 11, 22, 11)),
            fill=s.BLUE,
            width=m.px(2),
        )
        icon.pack(side="left", padx=(0, m.px(7)))
        self.icon_help = Tooltip(icon, "Agentes IA")
        title = label(head, text="Agentes IA", bg=s.BG, size=11, bold=True)
        title.pack(side="left", padx=(0, m.px(9)))
        self.fold = button(
            head, "+", self.toggle_list, "Mostrar u ocultar el resumen de agentes", size=11
        )
        self.fold.pack(side="right")
        self.pin = button(head, "Fijado", self.toggle_pin, "Activar o quitar Siempre visible")
        self.pin.pack(side="right", padx=(0, m.px(4)))
        settings = button(
            head, "Ajustes", self.open_settings, "Configurar aplicaciones y avisos", size=8
        )
        settings.pack(side="right", padx=(0, m.px(4)))
        self.count = label(head, bg=s.BG, fg=s.MUTED, size=8)
        self.count.pack(side="left")
        for control in (head, icon, title, self.count):
            control.bind("<ButtonPress-1>", self._drag_start)
            control.bind("<B1-Motion>", self._drag)
            control.bind("<ButtonRelease-1>", self._drag_end)
        self._sync_pin()

    def _build_content(self) -> None:
        m = self.metrics
        self.body = tk.Frame(self.root, bg=s.BG, padx=m.px(9))
        self.notice = label(self.body, bg=s.BG, fg=s.YELLOW, bold=True)
        self.canvas_box = tk.Frame(self.body, bg=s.BG)
        self.canvas_box.grid_columnconfigure(0, weight=1)
        self.canvas_box.grid_columnconfigure(1, minsize=m.px(16))
        self.viewport = tk.Canvas(
            self.canvas_box, bg=s.BG, bd=0, highlightthickness=0, height=1, width=1
        )
        self.viewport.grid(row=0, column=0, sticky="ew")
        ttk_style = ttk.Style(self.root)
        ttk_style.theme_use("clam")
        ttk_style.configure(
            "Widget.Vertical.TScrollbar",
            background=s.CONTROL,
            troughcolor=s.BG,
            bordercolor=s.BORDER,
            arrowcolor=s.MUTED,
            lightcolor=s.CONTROL,
            darkcolor=s.CONTROL,
            arrowsize=m.px(8),
        )
        self.scroll = ttk.Scrollbar(
            self.canvas_box,
            orient="vertical",
            command=self.viewport.yview,
            style="Widget.Vertical.TScrollbar",
        )
        self.viewport.configure(yscrollcommand=self.scroll.set)
        self.inner = tk.Frame(self.viewport, bg=s.BG)
        self.inner_id = self.viewport.create_window(0, 0, window=self.inner, anchor="nw")
        self.viewport.bind("<Configure>", self._fit_width)
        self.inner.bind("<Configure>", lambda _event: self._queue_layout())
        self.toolbar = tk.Frame(self.root, bg=s.BG, padx=m.px(10), pady=m.px(5))
        self.global_details = button(
            self.toolbar,
            "Ver detalles",
            self.toggle_all,
            "Expandir o contraer los detalles de todos los agentes",
        )
        self.global_details.pack(side="left")
        grip = tk.Canvas(
            self.toolbar, width=m.px(18), height=m.px(18), bg=s.BG, highlightthickness=0, bd=0
        )
        for offset in (5, 9, 13):
            grip.create_line(m.px(offset), m.px(15), m.px(15), m.px(offset), fill=s.MUTED)
        with suppress(tk.TclError):
            grip.configure(cursor="size_nw_se" if os.name == "nt" else "bottom_right_corner")
        grip.pack(side="right")
        grip.bind("<ButtonPress-1>", self._resize_start)
        grip.bind("<B1-Motion>", self._resize)
        grip.bind("<ButtonRelease-1>", lambda _event: self._save())

    def _stop(self, event: tk.Event[Any]) -> None:
        if event.widget is self.root:
            self.pool.shutdown(wait=False, cancel_futures=True)

    def refresh(self) -> None:
        """Las lecturas se ejecutan fuera del hilo de Tk, con una en vuelo por fuente."""

        if self._snapshot_result is not None and self._snapshot_result.done():
            capture = self._snapshot_result.result()
            if capture:
                self._capture = capture
                self.snapshot = capture.snapshot
            self._snapshot_result = None
        if self._snapshot_result is None and self.worker_error is None:
            self._snapshot_result = self.pool.submit(load_capture, self.path)
        if self._presence_result is not None and self._presence_result.done():
            self.processes = self._presence_result.result()
            self._presence_result = None
        if (
            not self._demo
            and os.name == "nt"
            and self._presence_result is None
            and monotonic() >= self._next_presence
        ):
            self._presence_result = self.pool.submit(read_windows_processes)
            self._next_presence = monotonic() + 10
        if self._metrics_result is not None and self._metrics_result.done():
            self._metrics = self._metrics_result.result()
            self._metrics_result = None
        if self._metrics_result is None and not self._demo:
            self._metrics_result = self.pool.submit(read_statuslines, datetime.now(UTC))
        self.draw()
        self.root.after(REFRESH_MS, self.refresh)

    def draw(self) -> None:
        """Reconcilia por plataforma; no destruye las tarjetas si cambia una cuota."""

        snapshot = self.snapshot
        if self._metrics:
            platforms = {p.platform_id: p for p in snapshot.platforms} if snapshot else {}
            for row in self._metrics:
                old = platforms.get(row.platform_id)
                platforms[row.platform_id] = (
                    old.model_copy(update={"usage": row.usage})
                    if old and row.platform_id == "hermes"
                    else row
                )
            if snapshot:
                snapshot = snapshot.model_copy(update={"platforms": list(platforms.values())})
            else:
                snapshot = DeviceSnapshot(
                    generated_at=datetime.now(UTC),
                    platforms=list(platforms.values()),
                )
        extras = () if self._demo else self.preferences.optional_providers
        if extras and snapshot is None:
            snapshot = DeviceSnapshot(generated_at=datetime.now(UTC))
        model = make_dashboard(
            snapshot,
            datetime.now(UTC),
            self.processes,
            self.worker_error,
            self.preferences.hidden_agents,
            frozenset(row.platform_id for row in self._metrics),
            extras,
            show_statusline_cards=not self._demo,
            codex_detail=self._capture.codex if self._capture else None,
        )
        if self.model is not None and self.model.all_closed != model.all_closed:
            self.list_override = None
            self.quiet_expanded.clear()
        if self.model == model:
            return
        self.model = model
        self._apply_model()

    def _active_details(self) -> set[str]:
        return self.quiet_expanded if self.model and self.model.all_closed else self.expanded

    def _apply_model(self) -> None:
        if self.model is None:
            return
        model, m = self.model, self.metrics
        self.list_visible = (
            not model.all_closed if self.list_override is None else self.list_override
        )
        self._sync_alert(model)
        alert = model.alert
        self.count.configure(
            text=("Cuota agotada" if alert.severity == 2 else "Contexto alto")
            if alert and not self.list_visible
            else model.warning
            if not self.list_visible and model.warning
            else model.title,
            fg=(s.RED if alert.severity == 2 else s.YELLOW) if alert else s.MUTED,
        )
        self.fold.configure(text="-" if self.list_visible else "+")
        if not self.list_visible:
            if self.body.winfo_manager():
                self.body.pack_forget()
                self.toolbar.pack_forget()
            self._queue_layout()
            return
        if not self.body.winfo_manager():
            self.body.pack(fill="x")
            self.toolbar.pack(fill="x")
        if model.warning:
            self.notice.configure(text=model.warning)
            if not self.notice.winfo_manager():
                if self.canvas_box.winfo_manager():
                    self.notice.pack(fill="x", pady=(1, m.px(6)), before=self.canvas_box)
                else:
                    self.notice.pack(fill="x", pady=(1, m.px(6)))
        elif self.notice.winfo_manager():
            self.notice.pack_forget()
        if not self.canvas_box.winfo_manager():
            self.canvas_box.pack(fill="x")
        keys = [card.key for card in model.cards]
        for key in list(self.cards):
            if key not in keys:
                self.cards.pop(key).destroy()
        expanded = self._active_details()
        for item in model.cards:
            card = self.cards.get(item.key)
            if card is None:
                card = AgentCard(self.inner, m, partial(self.toggle_card, item.key))
                card.pack(fill="x", pady=(0, m.px(6)))
                self.cards[item.key] = card
            card.apply(item, item.key in expanded, show_status=not model.all_closed)
        if tuple(keys) != self._card_order:
            self._card_order = tuple(keys)
            for current, following in pairwise(keys):
                self.cards[following].pack_configure(after=self.cards[current])
        self.global_details.configure(
            text="Contraer detalles" if keys and set(keys) <= expanded else "Ver detalles",
            state="normal" if keys else "disabled",
        )
        self._queue_layout()

    def _sync_alert(self, model: Dashboard) -> None:
        alert = model.alert
        self.icon_help.text = f"{alert.name}: {alert.warning}" if alert else "Agentes IA"
        key = tuple(sorted((card.key, card.severity) for card in model.cards if card.severity))
        if key == self._alert_key:
            return
        previous = dict(self._alert_key)
        new_alert = any(severity > previous.get(agent, 0) for agent, severity in key)
        self._alert_key = key
        if self._pulse_job is not None:
            self.root.after_cancel(self._pulse_job)
            self._pulse_job = None
        color = (s.RED if alert.severity == 2 else s.YELLOW) if alert else s.BLUE

        def pulse(step: int) -> None:
            self.icon.itemconfigure(self.icon_line, fill=color if step % 2 == 0 else s.BLUE)
            self._pulse_job = self.root.after(500, pulse, step + 1) if step < 4 else None

        # Two slow pulses on a new alert; keep the semantic color steady afterwards.
        if alert and new_alert and self.preferences.pulse_alerts:
            pulse(0)
        else:
            self.icon.itemconfigure(self.icon_line, fill=color)

    def open_settings(self) -> None:
        if self._settings_window is not None and self._settings_window.winfo_exists():
            self._settings_window.lift()
            return
        panel = tk.Toplevel(self.root)
        self._settings_window = panel
        panel.title("Aplicaciones y avisos")
        panel.attributes("-topmost", self.preferences.topmost)
        group = ttk.Frame(panel, padding=14)
        group.pack(fill="both", expand=True)
        choices = dict.fromkeys(key for key in EXECUTABLES if key not in OPTIONAL_PROVIDERS)
        names = {
            "codex": "OpenAI Codex",
            "hermes": "Hermes Agent",
            "antigravity": "Gemini · Antigravity",
            "copilot": "GitHub Copilot",
            **NAMES,
        }
        if self.snapshot:
            names.update({item.platform_id: item.display_name for item in self.snapshot.platforms})
            choices.update(dict.fromkeys(names))
        ttk.Label(group, text=f"Widget {__version__}").pack(anchor="w", pady=(0, 7))
        ttk.Label(group, text="Aplicaciones visibles").pack(anchor="w", pady=(0, 5))
        values = {}
        for key in choices:
            option = tk.BooleanVar(panel, value=key not in self.preferences.hidden_agents)
            values[key] = option
            ttk.Checkbutton(group, text=names.get(key, key), variable=option).pack(anchor="w")
        ttk.Label(group, text="Proveedores opcionales").pack(anchor="w", pady=(8, 4))
        optional = {}
        for key, name in OPTIONAL_PROVIDERS.items():
            option = tk.BooleanVar(panel, value=key in self.preferences.optional_providers)
            optional[key] = option
            control = ttk.Checkbutton(group, text=name, variable=option)
            if self._demo:
                control.state(["disabled"])
            control.pack(anchor="w")

        motion = tk.BooleanVar(panel, value=self.preferences.pulse_alerts)
        ttk.Checkbutton(group, text="Animar el icono al avisar", variable=motion).pack(
            anchor="w", pady=6
        )

        def save() -> None:
            old = set(self.preferences.hidden_agents).difference(values)
            old.update(key for key, option in values.items() if not option.get())
            self.preferences.hidden_agents = tuple(sorted(old))
            self.preferences.pulse_alerts = motion.get()
            self.preferences.optional_providers = tuple(
                key for key, option in optional.items() if option.get()
            )
            self._save()
            self.draw()
            if self.model and not motion.get() and self._pulse_job is not None:
                self._alert_key = ()
                self._sync_alert(self.model)
            panel.destroy()

        ttk.Button(group, text="Guardar", command=save).pack(anchor="e", pady=(6, 0))

    def _fit_width(self, event: tk.Event[Any]) -> None:
        if self._inner_width != event.width:
            self._inner_width = event.width
            self.viewport.itemconfigure(self.inner_id, width=event.width)
        self._queue_layout()

    def _queue_layout(self) -> None:
        if not self._layout_pending:
            self._layout_pending = True
            self.root.after_idle(self._layout)

    def _layout(self) -> None:
        self._layout_pending = False
        m = self.metrics
        fallback = WorkArea(0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight())
        primary = work_area(0, 0, fallback)
        x = self.preferences.x
        y = self.preferences.y
        if x is None:
            x = primary.right - m.px(s.DEFAULT_WIDTH + 20)
        if y is None:
            y = primary.top + m.px(20)
        area = work_area(x + m.px(12), y + m.px(12), fallback)
        width = min(area.width, m.px(self.preferences.width if self.list_visible else s.MIN_WIDTH))
        rows = max(1, self.inner.winfo_reqheight())
        limit = min(m.px(self.preferences.height), max(m.px(60), int(area.height * 0.78)))
        view_height = min(rows, limit)
        if self.list_visible:
            if int(self.viewport.cget("height")) != view_height:
                self.viewport.configure(height=view_height)
            region = (0, 0, self._inner_width, rows)
            if self._scroll_region != region:
                # The old offset can be below the new content after rows shrink.
                previous_rows = self._scroll_region[3] if self._scroll_region else 0
                top = self.viewport.yview()[0] * previous_rows
                self._scroll_region = region
                self.viewport.configure(scrollregion=region)
                self.viewport.yview_moveto(min(top, max(0, rows - view_height)) / rows)
            if rows > limit and not self.scroll.winfo_manager():
                self.scroll.grid(row=0, column=1, sticky="ns")
            elif rows <= limit and self.scroll.winfo_manager():
                self.scroll.grid_remove()
                self.viewport.yview_moveto(0)
        height = self.header.winfo_reqheight()
        if self.list_visible:
            height += view_height + self.toolbar.winfo_reqheight()
            if self.notice.winfo_manager():
                height += self.notice.winfo_reqheight() + m.px(7)
        height = min(height, area.height)
        # Mientras se arrastra no se encajona al tocar un borde. Al soltar,
        # se ajusta al área útil del monitor de destino, no a la principal.
        if not self.dragging:
            x, y = area.fit(x, y, width, height)
        geometry = (width, height, x, y)
        if self._placement != geometry:
            self._placement = geometry
            self.root.geometry(absolute_geometry(*geometry))

    def _scroll(self, amount: int, units: Literal["units", "pages"] = "units") -> None:
        if self.list_visible and self.scroll.winfo_manager():
            self.viewport.yview_scroll(amount, units)

    def _wheel(self, event: tk.Event[Any]) -> None:
        self._scroll(-1 if event.delta > 0 else 1)

    def toggle_list(self) -> None:
        self.list_override = not self.list_visible
        self._apply_model()

    def toggle_card(self, key: str) -> None:
        expanded = self._active_details()
        expanded.symmetric_difference_update({key})
        self._apply_model()

    def toggle_all(self) -> None:
        keys, expanded = set(self.cards), self._active_details()
        if keys <= expanded:
            # Return to the top immediately, not at the next snapshot refresh.
            self.viewport.yview_moveto(0)
            expanded.difference_update(keys)
        else:
            expanded.update(keys)
        self._apply_model()

    def _sync_pin(self) -> None:
        self.pin.configure(
            text="Fijado" if self.preferences.topmost else "Fijar",
            fg=s.BLUE if self.preferences.topmost else s.MUTED,
        )

    def toggle_pin(self) -> None:
        self.preferences.topmost = not self.preferences.topmost
        self.root.attributes("-topmost", self.preferences.topmost)
        self._sync_pin()
        self._save()

    def _drag_start(self, event: tk.Event[Any]) -> None:
        self.drag_pointer = event.x_root, event.y_root
        self.drag_origin = self.root.winfo_x(), self.root.winfo_y()
        self.dragging = False

    def _drag(self, event: tk.Event[Any]) -> None:
        dx = event.x_root - self.drag_pointer[0]
        dy = event.y_root - self.drag_pointer[1]
        if self.dragging or abs(dx) + abs(dy) > 4:
            self.dragging = True
            self.preferences.x = self.drag_origin[0] + dx
            self.preferences.y = self.drag_origin[1] + dy
            self._queue_layout()

    def _drag_end(self, _event: tk.Event[Any]) -> None:
        if self.dragging:
            self.dragging = False
            self._queue_layout()
            self._save()
        else:
            self.toggle_list()

    def _resize_start(self, event: tk.Event[Any]) -> None:
        self.drag_pointer = event.x_root, event.y_root
        self.resize_origin = self.preferences.width, self.preferences.height

    def _resize(self, event: tk.Event[Any]) -> None:
        dx = round((event.x_root - self.drag_pointer[0]) / self.metrics.scale)
        dy = round((event.y_root - self.drag_pointer[1]) / self.metrics.scale)
        self.preferences.width = min(s.MAX_WIDTH, max(s.MIN_WIDTH, self.resize_origin[0] + dx))
        self.preferences.height = min(s.MAX_HEIGHT, max(s.MIN_HEIGHT, self.resize_origin[1] + dy))
        self._queue_layout()

    def _save(self) -> None:
        if not self._demo:
            save_preferences(self.preference_file, self.preferences)


def run() -> None:
    """Abre el panel desde el lanzador o cualquier snapshot compatible."""

    parser = argparse.ArgumentParser(description="Widget de Agent Control Hub.")
    parser.add_argument("--snapshot", type=Path, default=default_snapshot_path())
    args = parser.parse_args()
    root = tk.Tk()
    Widget(root, args.snapshot).refresh()
    with suppress(KeyboardInterrupt):
        root.mainloop()


if __name__ == "__main__":
    run()
