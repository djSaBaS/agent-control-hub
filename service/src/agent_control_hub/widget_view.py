"""Presentación pura: no lee ni modifica sesiones, cuotas ni archivos."""

import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime

from agent_control_hub import widget_style as style
from agent_control_hub.models import (
    AgentState,
    DesktopTaskDetails,
    DeviceSnapshot,
    PlatformSnapshot,
)
from agent_control_hub.widget_preferences import OPTIONAL_PROVIDERS
from agent_control_hub.widget_presence import application_is_open
from agent_control_hub.widget_statusline import NAMES

STALE_SECONDS = 30
STATUS = {
    AgentState.IDLE: ("Sin actividad", style.MUTED),
    AgentState.WORKING: ("Trabajando", style.GREEN),
    AgentState.WAITING: ("En espera", style.YELLOW),
    AgentState.COMPLETED: ("Finalizado", style.BLUE),
    AgentState.ERROR: ("Error", style.RED),
    AgentState.OFFLINE: ("Sin conexión", style.MUTED),
}
PRESENCE = {True: "Aplicación abierta", False: "Aplicación no detectada", None: "Sin comprobar"}
CAPACITY_COLORS = ((50, style.GREEN), (20, style.YELLOW), (0, style.ORANGE))
_INTERNAL = re.compile(
    r"^\s*(?:\[(?:system|developer)\s*[:\]]|<(?:system|developer|codex_internal_context)\b)",
    re.IGNORECASE,
)
_INLINE = re.compile(r"(\*\*[^*\n]+\*\*|`[^`\n]+`|\*[^*\n]+\*)")
_LINK = re.compile(r"!?\[([^\]\n]+)\]\([^ )\n]+\)")
_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


def clean_text(value: str | None) -> str:
    """Descarta envoltorios internos y controles invisibles, no interpreta órdenes."""

    if value is None:
        return ""
    text = _ANSI.sub("", value.replace("\r\n", "\n").replace("\r", "\n"))
    visible = "".join(
        char for char in text if char in "\n\t" or unicodedata.category(char) not in {"Cc", "Cf"}
    ).strip()
    if _INTERNAL.match(visible):
        return ""
    return "\n".join(line for line in visible.splitlines() if not _INTERNAL.match(line)).strip()


def markdown_spans(value: str) -> tuple[tuple[str, str], ...]:
    """Solo tipografía básica. Enlaces son texto; HTML y código nunca se ejecutan."""

    spans: list[tuple[str, str]] = []
    in_code = False
    for line in clean_text(value).splitlines(keepends=True):
        if line.lstrip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            spans.append((line, "code"))
            continue
        line = _LINK.sub(r"\1", line)
        if line.startswith("#") and re.match(r"^#{1,6}\s", line):
            spans.append(
                (line.lstrip("# ").rstrip("\n") + ("\n" if line.endswith("\n") else ""), "bold")
            )
            continue
        bullet = re.sub(r"^\s*[-*+]\s+", "• ", line)
        for part in _INLINE.split(bullet):
            if not part:
                continue
            if part.startswith("**") and part.endswith("**") and len(part) > 4:
                spans.append((part[2:-2], "bold"))
            elif part.startswith("`") and part.endswith("`") and len(part) > 2:
                spans.append((part[1:-1], "code"))
            elif part.startswith("*") and part.endswith("*") and len(part) > 2:
                spans.append((part[1:-1], "italics"))
            else:
                spans.append((part, "normal"))
    return tuple(spans)


def preview(value: str | None, limit: int = 92) -> str:
    """Extrae una línea corta y legible del mismo texto que el lector."""

    text = " ".join("".join(part for part, _ in markdown_spans(value or "")).split())
    # La vista breve no necesita viñetas incrustadas al unir renglones.
    text = text.replace("• ", "· ")
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def local_time(value: datetime | None) -> str:
    if value is None or value.tzinfo is None:
        return ""
    return value.astimezone().strftime("%d/%m a las %H:%M")


@dataclass(frozen=True)
class Quota:
    label: str
    percent: float
    reset: str = ""
    updated: str = ""
    is_context: bool = False

    @property
    def amount(self) -> str:
        value = "<1" if 0 < self.percent < 1 else str(round(self.percent))
        return f"{value} %"

    @property
    def color(self) -> str:
        if self.is_context:
            return style.YELLOW if self.percent >= 80 else style.BLUE
        return next((color for floor, color in CAPACITY_COLORS if self.percent > floor), style.RED)


@dataclass(frozen=True)
class CardView:
    key: str
    name: str
    present: bool | None
    status: str
    status_color: str
    quotas: tuple[Quota, ...]
    quota_message: str
    warning: str
    details: tuple[tuple[str, str], ...]
    result: str
    severity: int = 0
    track_presence: bool = True
    context: Quota | None = None
    log: str = ""
    result_note: str = ""
    warning_color: str = style.YELLOW


@dataclass(frozen=True)
class Dashboard:
    cards: tuple[CardView, ...]
    title: str
    warning: str = ""

    @property
    def alert(self) -> CardView | None:
        return max(
            (card for card in self.cards if card.severity),
            key=lambda card: card.severity,
            default=None,
        )

    @property
    def all_closed(self) -> bool:
        desktop = tuple(c for c in self.cards if c.track_presence)
        return bool(desktop) and not self.warning and all(c.present is False for c in desktop)


def short_time(value: datetime | None, now: datetime) -> str:
    if value is None or value.tzinfo is None:
        return ""
    local = value.astimezone()
    return local.strftime("%H:%M" if local.date() == now.astimezone().date() else "%d/%m %H:%M")


def _quotas(platform: PlatformSnapshot, now: datetime) -> tuple[Quota, ...]:
    def reset(value: datetime | None) -> str:
        return short_time(value, now) if value and value.tzinfo and value > now else ""

    if platform.platform_id == "copilot":
        percent = platform.monthly_remaining_pct
        return () if percent is None else (Quota("Mes", percent, reset(platform.next_reset_at)),)
    limits = platform.rate_limits
    if limits is None:
        weekly_reset = platform.next_reset_at if platform.platform_id == "antigravity" else None
        return tuple(
            Quota(label, value, reset(when))
            for label, value, when in (
                ("Ventana", platform.rolling_remaining_pct, None),
                ("Semana", platform.weekly_remaining_pct, weekly_reset),
            )
            if value is not None
        )
    primary, secondary = limits.primary, limits.secondary
    duration = primary.window_minutes if primary else None
    label = f"{duration // 60} h" if duration and duration % 60 == 0 else "Ventana"
    return tuple(
        Quota(
            name, window.remaining_percent, reset(window.resets_at), local_time(limits.updated_at)
        )
        for name, window in ((label, primary), ("Semana", secondary))
        if window is not None
    )


def _reset_warning(platform: PlatformSnapshot, now: datetime) -> str:
    limits = platform.rate_limits
    if limits is not None:
        dates = [
            window.resets_at
            for window in (limits.primary, limits.secondary)
            if window is not None and window.remaining_percent == 0
        ]
    elif platform.platform_id in {"antigravity", "copilot"} and platform.next_reset_at is not None:
        dates = [platform.next_reset_at]
    else:
        dates = []
    if dates and all(date.tzinfo is not None and date > now for date in dates):
        return f"Cuota agotada\nReinicio {local_time(max(dates))}"
    return "Cuota agotada\nReinicio no disponible"


# Command traces and machine receipts are not editorial summaries.
_TECHNICAL_ACTIVITY = re.compile(
    r"^(?:SABAS_SECURITY_(?:VERDICT|FINGERPRINT)\s*:|"
    r"(?:const |await tools\.|tools\.)|"
    r"ejecutando (?:herramienta|comando|exec(?:_command)?|mcp__\w*)\b)",
    re.IGNORECASE,
)


def narrative_excerpt(value: str | None) -> str:
    """Use the first substantive paragraph, not a header, code fence or receipt."""

    lines: list[str] = []
    fenced = False
    for line in clean_text(value).splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            fenced = not fenced
            continue
        if fenced or stripped.startswith("#") or _TECHNICAL_ACTIVITY.match(stripped):
            continue
        if not stripped:
            if lines:
                break
            continue
        lines.append(stripped)
    return preview(" ".join(lines), 118)


def _details(
    platform: PlatformSnapshot,
    now: datetime,
    final: str | None = None,
    private: DesktopTaskDetails | None = None,
) -> tuple[tuple[str, str], ...]:
    task = platform.task
    state = task.status if task else platform.status
    warning = (
        state in {AgentState.ERROR, AgentState.OFFLINE, AgentState.WAITING}
        or platform.status_reason == "quota_stale"
    )
    fields: list[tuple[str, str | None]] = [
        ("Proyecto", platform.project.display_name if platform.project else None),
    ]
    if warning:
        fields.append(("Aviso", platform.status_message))
    if task:
        if state is AgentState.WORKING:
            # Technical events never replace the latest update addressed to the user.
            progress = private.progress if private is not None else task.activity
            fields.append(("Actividad", narrative_excerpt(progress) or "En curso"))
        else:
            fields.append(("Último resultado", narrative_excerpt(final or task.last_result)))
            if task.pending and task.pending != platform.status_message:
                fields.append(("Pendiente", task.pending))
    if platform.platform_id in {"claude", "qwen-code"} and not warning and platform.status_message:
        fields.append(("Uso de sesión", platform.status_message))
    last = (task.last_activity_at if task else None) or (
        platform.session.last_activity_at if platform.session else None
    )
    fields.append(("Última actividad", short_time(last, now)))
    return tuple((name, text) for name, value in fields if (text := preview(value, 118)))


def _log(platform: PlatformSnapshot, desktop: DesktopTaskDetails | None) -> str:
    # Private reader: no raw command arguments, output, or model reasoning.
    lines: list[str] = []
    if platform.session and platform.session.model_name:
        lines.append(f"Modelo: {preview(platform.session.model_name, 160)}")
    if platform.platform_id == "hermes" and platform.session and platform.session.model_provider:
        lines.append(f"Proveedor: {preview(platform.session.model_provider)}")
    if desktop and desktop.workdir:
        lines.append(f"Directorio: {clean_text(desktop.workdir)}")
    elif platform.project:
        lines.append(f"Proyecto: {preview(platform.project.cwd_alias, 160)}")
    if platform.rate_limits and (when := local_time(platform.rate_limits.updated_at)):
        lines.append(f"Cuota actualizada: {when}")
    request = platform.usage.last_request if platform.usage else None
    if request:
        lines.append(
            f"Última petición: {request.input_tokens:,} entrada · {request.output_tokens:,} salida"
            f" · {request.cached_input_tokens:,} caché"
        )
    events = [
        event
        for event in platform.recent_activity
        if event.activity_type in {"tool", "tool_result", "patch", "task"}
    ]
    if events:
        if lines:
            lines.append("")
        lines.append("Actividad reciente (sin argumentos ni salida en bruto)")
    for event in sorted(events, key=lambda event: event.timestamp):
        stamp = (
            event.timestamp.astimezone().strftime("%d/%m %H:%M:%S")
            if event.timestamp.tzinfo
            else "Hora no disponible"
        )
        label = preview(event.label, 85)
        if event.activity_type == "tool_result":
            exit_code = re.match(r"^Código de salida (\d{1,8})\b", event.summary or "")
            if exit_code:
                label += f" · salida {exit_code.group(1)}"
            elif event.status == AgentState.ERROR:
                label += " · error registrado"
        if label:
            lines.append(f"[{stamp}] {label}")
    return "\n".join(lines)


def _quota_message(platform: PlatformSnapshot, available: bool) -> str:
    if not available:
        return "Cuota sin actualizar"
    if platform.platform_id == "antigravity" and platform.status_reason == "quota_stale":
        return preview((platform.status_message or "").partition("\n")[0])
    if platform.platform_id == "hermes" and platform.session:
        provider = platform.session.model_provider
        if provider and provider.casefold() == "nous":
            return "Cuota de Nous · consulta /usage en Hermes"
        if provider:
            return "Cuota del proveedor · consulta /usage en Hermes"
    return "Cuota no disponible"


# This advice belongs to Hermes context, never to another app or a quota reading.
HERMES_CONTEXT_ACTION = "Usa /compress para seguir o /new para otra tarea."


def _statusline_placeholder(key: str, processes: frozenset[str] | None) -> CardView:
    present = application_is_open(key, processes)
    return CardView(
        key,
        NAMES[key],
        present,
        "Sin lectura local",
        style.MUTED,
        (),
        "Sin lectura reciente de la línea de estado",
        "",
        (("Fuente", "Activa la línea de estado del CLI y abre una sesión"),),
        "",
        track_presence=present is not None,
    )


def make_dashboard(
    snapshot: DeviceSnapshot | None,
    now: datetime,
    processes: frozenset[str] | None = None,
    worker_error: str | None = None,
    hidden_agents: tuple[str, ...] = (),
    live_metric_ids: frozenset[str] = frozenset(),
    optional_providers: tuple[str, ...] = (),
    *,
    show_statusline_cards: bool = False,
    codex_detail: DesktopTaskDetails | None = None,
) -> Dashboard:
    if snapshot is None:
        placeholders = tuple(
            _statusline_placeholder(key, processes)
            for key in ("claude", "qwen-code")
            if show_statusline_cards and key not in hidden_agents
        )
        return Dashboard(
            placeholders,
            "No disponible" if worker_error else "Iniciando",
            worker_error or "Esperando datos del servicio…",
        )
    generated = snapshot.generated_at
    age = (now - generated.astimezone(UTC)).total_seconds()
    stale = age > STALE_SECONDS or age < -STALE_SECONDS
    warning = worker_error or ("Datos sin actualizar" if stale else "")
    if not warning and snapshot.alerts:
        warning = preview(snapshot.alerts[-1].title, 100)
    cards: list[CardView] = []
    for platform in snapshot.platforms:
        if platform.platform_id in hidden_agents:
            continue
        present = application_is_open(platform.platform_id, processes)
        available = not (
            ((stale or worker_error) and platform.platform_id not in live_metric_ids)
            or (platform.rate_limits and platform.rate_limits.is_stale)
        )
        quotas = _quotas(platform, now) if available else ()
        exhausted = any(quota.percent == 0 for quota in quotas)
        context = platform.usage.context_used_percent_estimated if platform.usage else None
        context_meter = None
        context_warning = ""
        # Never turn historical token totals or a closed session into a context alert.
        if (
            available
            and context is not None
            and (present is not False or platform.platform_id in live_metric_ids)
        ):
            prefix = (
                "Contexto"
                if platform.usage and platform.usage.context_estimation_method == "reported"
                else "Contexto estimado"
            )
            context_meter = Quota("Contexto", context, updated=prefix, is_context=True)
            if context >= 80 and platform.platform_id == "hermes" and not quotas:
                context_warning = f"{prefix}: {round(context)}% · {HERMES_CONTEXT_ACTION}"
        warning_text = "\n".join(
            value
            for value in (_reset_warning(platform, now) if exhausted else "", context_warning)
            if value
        )
        if (
            show_statusline_cards
            and platform.platform_id in {"claude", "qwen-code"}
            and not (quotas or context_meter or (available and platform.status_message))
        ):
            cards.append(_statusline_placeholder(platform.platform_id, processes))
            continue
        private = codex_detail if platform.platform_id == "codex" else None
        has_final = bool(private and private.result)
        result = clean_text(
            private.result
            if has_final and private
            else platform.task.last_result
            if platform.task
            else None
        )
        note = (
            "La respuesta supera el límite local de 16.000 caracteres."
            if has_final and private and private.result_truncated
            else ""
            if has_final
            else "Resumen disponible. La fuente no entregó la respuesta íntegra."
        )
        details = _details(platform, now, result if has_final else None, private)
        error = platform.status == AgentState.ERROR
        if error and not warning_text:
            warning_text = preview(platform.status_message, 118) or "El agente informó de un error."
            details = tuple(row for row in details if row[0] != "Aviso")
        if available and platform.cost_today is not None:
            details += (("Coste observado hoy", f"{platform.cost_today:.4f} USD"),)
        status, color = STATUS.get(platform.status, ("Desconocido", style.MUTED))
        if platform.platform_id in {"claude", "qwen-code"} and available:
            status, color = "Lectura local", style.BLUE
        elif stale or worker_error:
            status, color = "Sin datos recientes", style.MUTED
        cards.append(
            CardView(
                platform.platform_id,
                preview(platform.display_name, 34),
                present,
                status,
                color,
                quotas,
                _quota_message(platform, bool(available)),
                warning_text,
                details,
                result,
                2 if exhausted else 1 if context_warning else 0,
                context=context_meter,
                log=_log(platform, private),
                result_note=note,
                warning_color=style.RED if error else style.YELLOW,
            )
        )
    if show_statusline_cards:
        seen = {card.key for card in cards}
        for key in ("claude", "qwen-code"):
            if key not in seen and key not in hidden_agents:
                cards.append(_statusline_placeholder(key, processes))
    if "cursor" in optional_providers:
        present = application_is_open("cursor", processes)
        cards.append(
            CardView(
                "cursor",
                OPTIONAL_PROVIDERS["cursor"],
                present,
                PRESENCE[present],
                style.GREEN if present else style.MUTED,
                (),
                "Cuota local no disponible",
                "",
                (("Cuota", "Sin fuente local de cuota verificada"),),
                "",
            )
        )
    desktop = [card for card in cards if card.track_presence]
    known = sum(c.present is not None for c in desktop)
    opened = sum(c.present is True for c in desktop)
    count_text = (
        "Presencia sin comprobar"
        if not known
        else f"{opened} de {len(desktop)} abiertas"
        if known == len(desktop)
        else f"{opened} detectadas · {len(desktop) - known} sin comprobar"
    )
    if not cards:
        count_text = "No hay agentes visibles"
    return Dashboard(tuple(cards), count_text, warning)
