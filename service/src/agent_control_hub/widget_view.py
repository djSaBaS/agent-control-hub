"""Presentación pura: no lee ni modifica sesiones, cuotas ni archivos."""

import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime

from agent_control_hub import widget_style as style
from agent_control_hub.models import AgentState, DeviceSnapshot, PlatformSnapshot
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

    text = _LINK.sub(r"\1", clean_text(value))
    spans: list[tuple[str, str]] = []
    for line in text.splitlines(keepends=True):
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

    @property
    def amount(self) -> str:
        value = "<1" if 0 < self.percent < 1 else str(round(self.percent))
        return f"{value} %"

    @property
    def color(self) -> str:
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


def _quotas(platform: PlatformSnapshot) -> tuple[Quota, ...]:
    if platform.platform_id == "copilot":
        return (
            ()
            if platform.monthly_remaining_pct is None
            else (Quota("Mes", platform.monthly_remaining_pct),)
        )
    rolling: float | None
    weekly: float | None
    limits = platform.rate_limits
    if limits is None:
        rolling = platform.rolling_remaining_pct
        weekly = platform.weekly_remaining_pct
    else:
        rolling = limits.primary.remaining_percent if limits.primary else None
        weekly = limits.secondary.remaining_percent if limits.secondary else None
    # Name the window from explicit metadata, not from assumptions about a provider.
    duration = limits.primary.window_minutes if limits and limits.primary else None
    primary = f"{duration // 60} h" if duration and duration % 60 == 0 else "Ventana"
    return tuple(
        Quota(label, value)
        for label, value in ((primary, rolling), ("Semana", weekly))
        if value is not None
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


def _details(
    platform: PlatformSnapshot, present: bool | None, stale: bool, exhausted: bool
) -> tuple[tuple[str, str], ...]:
    task = platform.task
    runtime = platform.runtime
    limits = platform.rate_limits
    result = clean_text(task.last_result if task else "")
    fields = [
        ("Aplicación", PRESENCE[present]),
        ("Proyecto", platform.project.display_name if platform.project else None),
        ("Modelo", platform.session.model_name if platform.session else None),
        ("Proveedor", platform.session.model_provider if platform.session else None),
        ("Objetivo", task.objective if task else None),
        ("Actividad", task.activity if task else None),
        ("Último resultado", result),
        ("Pendiente", task.pending if task else None),
        ("Conexión", runtime.gateway_status if runtime else None),
        ("Diagnóstico", platform.status_message),
        ("Reinicio", local_time(platform.next_reset_at) if not stale and not exhausted else ""),
        ("Cuota actualizada", local_time(limits.updated_at) if limits else ""),
        ("Última actividad", local_time(task.last_activity_at) if task else ""),
    ]
    clean = [(name, text) for name, value in fields if (text := preview(value))]
    # El evento más reciente de cada texto se muestra solo una vez.
    seen: set[str] = set()
    for event in platform.recent_activity:
        label = preview(event.summary or event.label, 85)
        if label and label.casefold() not in seen:
            clean.append(("Evento", label))
            seen.add(label.casefold())
        if len(seen) == 3:
            break
    return tuple(clean)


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
) -> Dashboard:
    if snapshot is None:
        return Dashboard((), "Sin captura", worker_error or "Esperando datos del servicio…")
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
        quotas = _quotas(platform) if available else ()
        exhausted = any(quota.percent == 0 for quota in quotas)
        context = platform.usage.context_used_percent_estimated if platform.usage else None
        context_text = ""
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
            context_text = f"{prefix}: {round(context)}%"
            if context >= 80 and platform.platform_id == "hermes" and not quotas:
                context_warning = f"{context_text} · {HERMES_CONTEXT_ACTION}"
        warning_text = "\n".join(
            value
            for value in (_reset_warning(platform, now) if exhausted else "", context_warning)
            if value
        )
        if (
            show_statusline_cards
            and platform.platform_id in {"claude", "qwen-code"}
            and not (quotas or context_text or (available and platform.status_message))
        ):
            cards.append(_statusline_placeholder(platform.platform_id, processes))
            continue
        details = _details(platform, present, not available, exhausted)
        if context_text:
            details += (("Contexto", context_text),)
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
                clean_text(platform.task.last_result if platform.task else None),
                2 if exhausted else 1 if context_warning else 0,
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
    if "runway" in optional_providers:
        cards.append(
            CardView(
                "runway",
                OPTIONAL_PROVIDERS["runway"],
                None,
                "Sin fuente local",
                style.MUTED,
                (),
                "Créditos locales no disponibles",
                "",
                (("Fuente", "No hay una lectura local verificada para Runway"),),
                "",
                track_presence=False,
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
