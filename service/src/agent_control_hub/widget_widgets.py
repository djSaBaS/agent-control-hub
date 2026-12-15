"""Controles Tk reutilizables; el contenido recibido siempre se dibuja como texto."""

from __future__ import annotations

import re
import tkinter as tk
from collections.abc import Callable
from typing import Any

from agent_control_hub import widget_style as s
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
        self.title = label(self, fg=s.MUTED, size=8)
        self.title.grid(row=0, column=0, sticky="w")
        self.grid_columnconfigure(0, minsize=metrics.px(62))
        self.grid_columnconfigure(1, weight=1)
        height = metrics.px(5)
        self.track = tk.Canvas(self, height=height, width=1, bd=0, bg=s.CARD, highlightthickness=0)
        self.track.grid(row=0, column=1, sticky="ew", padx=metrics.px(8))
        self.amount = label(self, bold=True)
        self.amount.configure(anchor="e", width=6)
        self.amount.grid(row=0, column=3, sticky="e")
        self.reset = label(self, fg=s.YELLOW, size=8)
        self.grid_columnconfigure(2, minsize=metrics.px(106))
        self.reset.grid(row=0, column=2, sticky="e")
        self.help = Tooltip(self, "")
        self.track_help = Tooltip(self.track, "")
        self.reset_help = Tooltip(self.amount, "")
        self.rail = self.track.create_rectangle(0, 0, 1, height, fill=s.TRACK, width=0)
        self.fill = self.track.create_rectangle(0, 0, 0, height, width=0, state="hidden")
        self.track.bind("<Configure>", lambda _event: self._paint())

    def update_value(self, value: Quota) -> None:
        if self.value != value:
            self.value = value
            self.title.configure(text=value.label)
            self.amount.configure(text=value.amount, fg=value.color)
            self.reset.configure(text=f"Reinicia {value.reset}" if value.reset else "")
            hint = (
                f"{value.updated}. Es contexto, no cuota."
                if value.is_context
                else f"Cuota actualizada: {value.updated}"
                if value.updated
                else value.label
            )
            self.help.text = self.track_help.text = self.reset_help.text = hint
            self._paint()

    def _paint(self) -> None:
        if self.value is None:
            return
        w = self.track.winfo_width()
        h = self.metrics.px(3 if self.value.is_context else 5)
        self.track.coords(self.rail, 0, 0, w, h)
        fill = max(1, round(w * self.value.percent / 100))
        self.track.coords(self.fill, 0, 0, fill, h)
        self.track.itemconfigure(
            self.fill, fill=self.value.color, state="normal" if self.value.percent else "hidden"
        )


def show_result(
    parent: tk.Misc,
    value: str,
    metrics: Metrics,
    *,
    title: str = "Último resultado",
    note: str = "",
    formatted: bool = True,
) -> None:
    """Muestra el resultado conservado por el snapshot, no el historial privado."""

    popup = tk.Toplevel(parent)
    popup.title(title)
    popup.configure(bg=s.BG)
    popup.geometry(f"{min(metrics.px(500), popup.winfo_screenwidth())}x{metrics.px(290)}")
    popup.bind("<Escape>", lambda _event: popup.destroy())
    actions = tk.Frame(popup, bg=s.BG, padx=metrics.px(12), pady=metrics.px(6))
    actions.pack(side="bottom", fill="x")

    def copy(text: str) -> None:
        popup.clipboard_clear()
        popup.clipboard_append(text)

    button(actions, "Copiar texto", lambda: copy(value), "Copiar el contenido disponible").pack(
        side="left"
    )
    if formatted and (block := re.search(r"```[^\n]*\n([\s\S]*?)\n```", value)):
        button(
            actions, "Copiar código", lambda: copy(block.group(1)), "Copiar el primer bloque"
        ).pack(side="left", padx=metrics.px(5))
    button(actions, "Cerrar", popup.destroy, "Cerrar la lectura").pack(side="right")
    if note:
        message = label(popup, text=note, bg=s.BG, fg=s.MUTED, size=8)
        message.configure(wraplength=metrics.px(410))
        message.pack(anchor="w", padx=metrics.px(12), pady=(metrics.px(8), 0))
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
    for text, role in markdown_spans(value) if formatted else ((value, "code"),):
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
        self._background_size = (0, 0)
        self.margin = metrics.px(11)
        self.inner = tk.Frame(self, bg=s.CARD)
        self.window = self.create_window(self.margin, self.margin, window=self.inner, anchor="nw")
        self.bind("<Configure>", self._size)
        self.inner.bind("<Configure>", self._size)

        head = tk.Frame(self.inner, bg=s.CARD)
        self.head = head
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
        self.bars = [QuotaBar(self.quota_area, metrics) for _ in range(3)]
        self.warning = label(self.inner, fg=s.YELLOW, bold=True)
        self.details = tk.Frame(self.inner, bg=s.CARD)
        tk.Frame(self.details, height=1, bg=s.BORDER).pack(fill="x", pady=(0, self.metrics.px(7)))
        self.detail_rows = tk.Frame(self.details, bg=s.CARD)
        self.detail_rows.pack(fill="x")
        self.detail_fields: list[tuple[tk.Frame, tk.Label, tk.Label]] = []
        self.actions = tk.Frame(self.details, bg=s.CARD)
        self.actions.pack(fill="x", pady=(metrics.px(5), 0))
        self.result_button = button(
            self.actions, "Ver resultado", self._show_result, "Abrir la última respuesta disponible"
        )
        self.log_button = button(
            self.actions, "Último log", self._show_log, "Abrir la actividad técnica reciente"
        )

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
        # Tk sends configure events for both the canvas and its embedded frame.
        # Do not repaint the card outline when those events report the same size.
        if self._background_size != (width, height):
            self._background_size = (width, height)
            self.delete("card")
            rounded(
                self,
                1,
                1,
                width - 2,
                height - 2,
                self.metrics.px(10),
                s.CARD,
                s.BORDER,
                tag="card",
            )
            self.tag_lower("card")

    def _wrap_details(self) -> None:
        for _, _, field in self.detail_fields:
            field.configure(wraplength=max(80, self.width - self.metrics.px(131)))

    def _render_details(self, model: CardView) -> None:
        # Keep visible labels and buttons in place when activity/result text changes.
        # Retain spare rows when a field disappears so a later reading can reuse them.
        for index, (key, value) in enumerate(model.details):
            if index == len(self.detail_fields):
                row = tk.Frame(self.detail_rows, bg=s.CARD)
                row.grid_columnconfigure(0, minsize=self.metrics.px(99))
                row.grid_columnconfigure(1, weight=1)
                key_label = label(row, fg=s.MUTED, size=8)
                key_label.configure(wraplength=self.metrics.px(92))
                key_label.grid(row=0, column=0, sticky="nw", padx=(0, self.metrics.px(6)))
                field = label(row)
                field.configure(wraplength=max(80, self.width - self.metrics.px(131)))
                field.grid(row=0, column=1, sticky="ew")
                self.detail_fields.append((row, key_label, field))
            row, key_label, field = self.detail_fields[index]
            if key_label.cget("text") != key:
                key_label.configure(text=key)
            if field.cget("text") != value:
                field.configure(text=value)
            # Bound the summary to two rendered lines across sizes.
            height = 2 if key in {"Actividad", "Último resultado", "Pendiente"} else 0
            fg = s.YELLOW if key in {"Aviso", "Pendiente"} else s.TEXT
            if int(field.cget("height")) != height or field.cget("fg") != fg:
                field.configure(height=height, fg=fg)
            if not row.winfo_manager():
                row.pack(fill="x", pady=(0, self.metrics.px(4)))
        for row, _, _ in self.detail_fields[len(model.details) :]:
            if row.winfo_manager():
                row.pack_forget()
        for control, content in ((self.result_button, model.result), (self.log_button, model.log)):
            if content and not control.winfo_manager():
                control.pack(side="left", padx=(0, self.metrics.px(6)))
            elif not content and control.winfo_manager():
                control.pack_forget()

    def _show_result(self) -> None:
        if self.model and self.model.result:
            show_result(self, self.model.result, self.metrics, note=self.model.result_note)

    def _show_log(self) -> None:
        if self.model and self.model.log:
            show_result(self, self.model.log, self.metrics, title="Último log", formatted=False)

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
        visible = (
            model.quotas + ((model.context,) if model.context else ())
            if model.present is not False
            else ()
        )
        if model.present is not False:
            if not self.quota_area.winfo_manager():
                self.quota_area.pack(fill="x", pady=(self.metrics.px(5), 0), after=self.head)
        elif self.quota_area.winfo_manager():
            self.quota_area.pack_forget()
        if not visible and model.present is not False:
            if self.quota_message.cget("text") != model.quota_message:
                self.quota_message.configure(text=model.quota_message)
            if not self.quota_message.winfo_manager():
                self.quota_message.pack(fill="x")
        elif self.quota_message.winfo_manager():
            self.quota_message.pack_forget()
        for index, bar in enumerate(self.bars):
            if index < len(visible):
                bar.update_value(visible[index])
                if not bar.winfo_manager():
                    bar.pack(fill="x", pady=(0, self.metrics.px(2)))
            elif bar.winfo_manager():
                bar.pack_forget()
        if model.warning:
            warning = model.warning
            if model.severity == 2 and any(quota.reset for quota in visible):
                warning = warning.split("\n", 1)[0]
            if (
                self.warning.cget("text") != warning
                or self.warning.cget("fg") != model.warning_color
            ):
                self.warning.configure(text=warning, fg=model.warning_color)
            if not self.warning.winfo_manager():
                if self.details.winfo_manager():
                    self.warning.pack(fill="x", pady=(self.metrics.px(7), 0), before=self.details)
                else:
                    self.warning.pack(fill="x", pady=(self.metrics.px(7), 0))
        elif self.warning.winfo_manager():
            self.warning.pack_forget()
        if expanded:
            if old != model or not self.details.winfo_manager():
                self._render_details(model)
            if not self.details.winfo_manager():
                self.details.pack(fill="x", pady=(self.metrics.px(8), 0))
        elif self.details.winfo_manager():
            self.details.pack_forget()
        chevron = "-" if expanded else "+"
        if self.chevron.cget("text") != chevron:
            self.chevron.configure(text=chevron, fg=s.BLUE if expanded else s.TEXT)
