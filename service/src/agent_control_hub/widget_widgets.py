"""Controles Tk reutilizables; el contenido recibido siempre se dibuja como texto."""

from __future__ import annotations

import tkinter as tk
import webbrowser
from collections.abc import Callable
from typing import Any

from agent_control_hub import widget_style as s
from agent_control_hub.widget_provider_balances import PROVIDER_PANELS
from agent_control_hub.widget_style import Metrics
from agent_control_hub.widget_view import PRESENCE, CardView, Quota, markdown_spans


def label(
    parent: tk.Misc,
    *,
    text: str = "",
    bg: str = s.CARD,
    fg: str = s.TEXT,
    size: int = 9,
    bold: bool = False,
) -> tk.Label:
    return tk.Label(
        parent,
        text=text,
        bg=bg,
        fg=fg,
        anchor="w",
        justify="left",
        font=(s.FONT, size, "bold" if bold else "normal"),
        bd=0,
        padx=0,
        pady=0,
    )


class Tooltip:
    """Ayuda breve en ratón o teclado sin apropiarse del foco."""

    def __init__(self, target: tk.Widget, text: str) -> None:
        self.target, self.text = target, text
        self.popup: tk.Toplevel | None = None
        self.pending: str | None = None
        for event in ("<Enter>", "<FocusIn>"):
            target.bind(event, self._schedule, add="+")
        for event in ("<Leave>", "<FocusOut>", "<Destroy>", "<ButtonPress>"):
            target.bind(event, self._hide, add="+")

    def _schedule(self, _event: tk.Event[Any]) -> None:
        if self.pending is None and self.popup is None:
            self.pending = self.target.after(550, self._show)

    def _show(self) -> None:
        self.pending = None
        popup = tk.Toplevel(self.target)
        popup.withdraw()
        popup.overrideredirect(True)
        popup.attributes("-topmost", True)
        label(popup, text=self.text, bg=s.CONTROL).pack(ipadx=8, ipady=5)
        popup.update_idletasks()
        x = self.target.winfo_rootx()
        y = self.target.winfo_rooty() + self.target.winfo_height() + 4
        x = max(0, min(x, popup.winfo_screenwidth() - popup.winfo_reqwidth()))
        if y + popup.winfo_reqheight() > popup.winfo_screenheight():
            y = self.target.winfo_rooty() - popup.winfo_reqheight() - 4
        popup.geometry(f"+{x}+{max(0, y)}")
        popup.deiconify()
        self.popup = popup

    def _hide(self, _event: tk.Event[Any]) -> None:
        if self.pending is not None:
            self.target.after_cancel(self.pending)
            self.pending = None
        if self.popup is not None:
            self.popup.destroy()
            self.popup = None


def button(
    parent: tk.Misc, text: str, action: Callable[[], None], help_text: str, *, size: int = 9
) -> tk.Button:
    control = tk.Button(
        parent,
        text=text,
        command=action,
        bg=s.CONTROL,
        fg=s.TEXT,
        activebackground=s.BORDER,
        activeforeground=s.BLUE,
        highlightcolor=s.BLUE,
        highlightbackground=s.BORDER,
        highlightthickness=1,
        bd=0,
        padx=6,
        pady=2,
        font=(s.FONT, size),
        takefocus=True,
        cursor="hand2",
    )
    control.bind("<Return>", lambda _event: control.invoke())
    Tooltip(control, help_text)
    return control


def rounded(
    canvas: tk.Canvas,
    x: int,
    y: int,
    width: int,
    height: int,
    radius: int,
    fill: str,
    outline: str = "",
    tag: str = "rounded",
) -> None:
    r = min(radius, width // 2, height // 2)
    a, b = x + width, y + height
    points = (
        x + r,
        y,
        a - r,
        y,
        a,
        y,
        a,
        y + r,
        a,
        b - r,
        a,
        b,
        a - r,
        b,
        x + r,
        b,
        x,
        b,
        x,
        b - r,
        x,
        y + r,
        x,
        y,
    )
    canvas.create_polygon(points, smooth=True, fill=fill, outline=outline, tags=tag)


class QuotaBar(tk.Frame):
    """Etiqueta editable y un carril dibujado según el porcentaje restante."""

    def __init__(self, parent: tk.Misc, metrics: Metrics) -> None:
        super().__init__(parent, bg=s.CARD)
        self.metrics = metrics
        self.value: Quota | None = None
        self.title = label(self, bold=True)
        self.title.pack(fill="x", pady=(0, metrics.px(3)))
        height = metrics.px(6)
        self.track = tk.Canvas(self, height=height, width=1, bd=0, bg=s.CARD, highlightthickness=0)
        self.track.pack(fill="x")
        self.track.bind("<Configure>", lambda _event: self._paint())

    def update_value(self, value: Quota) -> None:
        if self.value != value:
            self.value = value
            self.title.configure(text=value.text, fg=value.color)
            self._paint()

    def _paint(self) -> None:
        if self.value is None:
            return
        self.track.delete("bar")
        w, h = self.track.winfo_width(), self.metrics.px(6)
        rounded(self.track, 0, 0, w, h, h // 2, s.TRACK, tag="bar")
        if self.value.percent > 0:
            fill = max(1, round(w * self.value.percent / 100))
            rounded(self.track, 0, 0, fill, h, h // 2, self.value.color, tag="bar")


def show_result(parent: tk.Misc, value: str, metrics: Metrics) -> None:
    """Muestra el resultado conservado por el snapshot, no el historial privado."""

    popup = tk.Toplevel(parent)
    popup.title("Último resultado disponible")
    popup.configure(bg=s.BG)
    popup.geometry(f"{min(metrics.px(500), popup.winfo_screenwidth())}x{metrics.px(290)}")
    popup.bind("<Escape>", lambda _event: popup.destroy())
    box = tk.Frame(popup, bg=s.BG, padx=metrics.px(12), pady=metrics.px(12))
    box.pack(fill="both", expand=True)
    view = tk.Text(
        box,
        wrap="word",
        bg=s.CARD,
        fg=s.TEXT,
        bd=0,
        padx=10,
        pady=10,
        selectbackground=s.CONTROL,
        selectforeground=s.TEXT,
        font=(s.FONT, 10),
    )
    scroll = tk.Scrollbar(box, command=view.yview)
    view.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    view.pack(side="left", fill="both", expand=True)
    view.tag_configure("bold", font=(s.FONT, 10, "bold"))
    view.tag_configure("italics", font=(s.FONT, 10, "italic"))
    view.tag_configure("code", font=("Consolas", 10), foreground=s.BLUE)
    for text, role in markdown_spans(value):
        view.insert("end", text, role)
    view.configure(state="disabled")
    view.focus_set()


class AgentCard(tk.Canvas):
    """Tarjeta estable; las nuevas capturas actualizan solo las secciones cambiadas."""

    def __init__(self, parent: tk.Misc, metrics: Metrics, toggle: Callable[[], None]) -> None:
        super().__init__(parent, bd=0, highlightthickness=0, bg=s.BG, width=1, height=1)
        self.metrics = metrics
        self.model: CardView | None = None
        self.expanded = False
        self.show_status = True
        self.width = 0
        self.margin = metrics.px(11)
        self.inner = tk.Frame(self, bg=s.CARD)
        self.window = self.create_window(self.margin, self.margin, window=self.inner, anchor="nw")
        self.bind("<Configure>", self._size)
        self.inner.bind("<Configure>", self._size)

        head = tk.Frame(self.inner, bg=s.CARD)
        head.pack(fill="x")
        diameter = metrics.px(10)
        self.dot = tk.Canvas(
            head, width=diameter, height=diameter, bd=0, bg=s.CARD, highlightthickness=0
        )
        self.dot.pack(side="left", padx=(0, metrics.px(7)))
        self.dot_item = self.dot.create_oval(1, 1, diameter - 1, diameter - 1, outline=s.MUTED)
        self.dot_help = Tooltip(self.dot, PRESENCE[None])
        self.name = label(head, size=11, bold=True)
        self.normal_name_font = self.name.cget("font")
        self.small_name_font = (s.FONT, 9)
        self.name.pack(side="left", fill="x", expand=True)
        self.chevron = button(head, "+", toggle, "Mostrar u ocultar detalles del agente")
        self.chevron.pack(side="right")
        self.state = label(head, bold=True)
        self.state.pack(side="right", padx=(metrics.px(5), metrics.px(8)))

        self.quota_area = tk.Frame(self.inner, bg=s.CARD)
        self.quota_area.pack(fill="x", pady=(metrics.px(5), 0))
        self.quota_message = label(self.quota_area, fg=s.MUTED)
        self.bars = [QuotaBar(self.quota_area, metrics) for _ in range(2)]
        self.warning = label(self.inner, fg=s.YELLOW, bold=True)
        self.details = tk.Frame(self.inner, bg=s.CARD)
        self.details_signature: tuple[tuple[str, str], ...] | None = None
        self.detail_labels: list[tk.Label] = []

    def _size(self, _event: tk.Event[Any] | None = None) -> None:
        width = self.winfo_width()
        if width <= 2 * self.margin:
            return
        if self.width != width:
            self.width = width
            inner_width = max(1, width - 2 * self.margin)
            self.itemconfigure(self.window, width=inner_width)
            self.warning.configure(wraplength=inner_width)
            self._wrap_details()
        height = self.inner.winfo_reqheight() + 2 * self.margin
        if int(self.cget("height")) != height:
            self.configure(height=height)
        self.delete("card")
        rounded(
            self, 1, 1, width - 2, height - 2, self.metrics.px(10), s.CARD, s.BORDER, tag="card"
        )
        self.tag_lower("card")

    def _wrap_details(self) -> None:
        for field in self.detail_labels:
            field.configure(wraplength=max(80, self.width - self.metrics.px(143)))

    def _render_details(self, model: CardView) -> None:
        if self.details_signature == model.details:
            return
        self.details_signature = model.details
        for child in self.details.winfo_children():
            child.destroy()
        self.detail_labels.clear()
        tk.Frame(self.details, height=1, bg=s.BORDER).pack(fill="x", pady=(0, self.metrics.px(6)))
        for key, value in model.details:
            row = tk.Frame(self.details, bg=s.CARD)
            row.pack(fill="x", pady=(0, self.metrics.px(3)))
            key_width = self.metrics.px(110)
            row.grid_columnconfigure(0, minsize=key_width)
            row.grid_columnconfigure(1, weight=1)
            key_label = label(row, text=key, fg=s.MUTED, size=8)
            key_label.configure(wraplength=key_width - self.metrics.px(5))
            key_label.grid(row=0, column=0, sticky="nw", padx=(0, self.metrics.px(5)))
            field = label(row, text=value)
            field.grid(row=0, column=1, sticky="ew")
            self.detail_labels.append(field)
        if model.result:
            button(
                self.details,
                "Ver resultado",
                self._show_result,
                "Abrir el último resultado disponible",
            ).pack(anchor="w", pady=(5, 0))
        if model.key in PROVIDER_PANELS:
            url = PROVIDER_PANELS[model.key]

            def open_panel() -> None:
                webbrowser.open_new_tab(url)

            button(
                self.details,
                "Abrir panel",
                open_panel,
                "Abrir la página oficial del proveedor",
            ).pack(anchor="w", pady=(5, 0))
        self._wrap_details()

    def _show_result(self) -> None:
        if self.model and self.model.result:
            show_result(self, self.model.result, self.metrics)

    def apply(self, model: CardView, expanded: bool, show_status: bool) -> None:
        old = self.model
        if old == model and self.expanded == expanded and self.show_status == show_status:
            return
        self.model, self.expanded, self.show_status = model, expanded, show_status
        if old is None or old.present != model.present:
            dot_color = s.GREEN if model.present else s.MUTED
            self.dot.itemconfigure(
                self.dot_item,
                fill=dot_color if model.present is not None else "",
                outline=dot_color,
            )
            self.dot_help.text = PRESENCE[model.present]
        if old is None or old.name != model.name or old.present != model.present:
            self.name.configure(
                text=model.name,
                font=self.small_name_font if model.present is False else self.normal_name_font,
            )
        status_text = model.status if show_status else ""
        if self.state.cget("text") != status_text or self.state.cget("fg") != model.status_color:
            self.state.configure(text=status_text, fg=model.status_color)
        previous = old.quotas if old and old.present is not False else ()
        visible = model.quotas if model.present is not False else ()
        if old is None or old.present != model.present or len(previous) != len(visible):
            self.quota_message.pack_forget()
            if not visible and model.present is not False:
                self.quota_message.pack(fill="x")
            for index, bar in enumerate(self.bars):
                bar.pack_forget()
                if index < len(visible):
                    gap = self.metrics.px(10) if index == 0 and len(model.quotas) > 1 else 0
                    bar.pack(side="left", fill="x", expand=True, padx=(0, gap))
        if not model.quotas:
            self.quota_message.configure(text=model.quota_message)
        for bar, quota in zip(self.bars, model.quotas, strict=False):
            bar.update_value(quota)
        if model.warning:
            self.warning.configure(text=model.warning)
            if not self.warning.winfo_manager():
                if self.details.winfo_manager():
                    self.warning.pack(fill="x", pady=(self.metrics.px(7), 0), before=self.details)
                else:
                    self.warning.pack(fill="x", pady=(self.metrics.px(7), 0))
        elif self.warning.winfo_manager():
            self.warning.pack_forget()
        if expanded:
            self._render_details(model)
            if not self.details.winfo_manager():
                self.details.pack(fill="x", pady=(self.metrics.px(8), 0))
        elif self.details.winfo_manager():
            self.details.pack_forget()
        self.chevron.configure(text="-" if expanded else "+", fg=s.BLUE if expanded else s.TEXT)
        self._size()
