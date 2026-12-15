"""Pruebas de presentación y accesibilidad del contrato visual del widget."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from agent_control_hub import widget
from agent_control_hub import widget_style as style
from agent_control_hub.models import (
    AgentState,
    DeviceSnapshot,
    RateLimitsSnapshot,
    RateLimitWindowSnapshot,
    SessionInfo,
    TaskInfo,
)
from agent_control_hub.widget_preferences import Preferences, load_preferences, save_preferences
from agent_control_hub.widget_view import STATUS, Quota, make_dashboard, markdown_spans, preview

NOW = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
SAMPLE = (
    '{"generated_at":"2026-12-14T12:00:00Z","platforms":[{"platform_id":"codex",'
    '"display_name":"Codex","status":"working","weekly_remaining_pct":0,'
    '"project":{"display_name":"demo","cwd_alias":"demo"}}]}'
)


def sample() -> DeviceSnapshot:
    return DeviceSnapshot.model_validate_json(SAMPLE)


def test_load_snapshot_rejects_bad_input_without_rewriting(tmp_path: Path) -> None:
    path = tmp_path / "snapshot.json"
    assert widget.load_snapshot(path) is None
    for value in ("{", "[]", "x" * (widget.MAX_FILE_BYTES + 1), "[" * 100_000):
        path.write_text(value, encoding="utf-8")
        assert widget.load_snapshot(path) is None
    path.write_text(SAMPLE, encoding="utf-8")
    assert widget.load_snapshot(path) == sample()
    assert path.read_text(encoding="utf-8") == SAMPLE


def test_only_confirmed_closed_apps_allow_single_line() -> None:
    snapshot = sample()
    assert not make_dashboard(snapshot, NOW).all_closed
    assert not make_dashboard(snapshot, NOW, frozenset({"codex.exe"})).all_closed
    asleep = make_dashboard(snapshot, NOW, frozenset())
    assert asleep.all_closed
    assert asleep.title == "0 de 1 abiertas"
    assert not make_dashboard(snapshot, NOW, frozenset(), "Servicio detenido").all_closed


@pytest.mark.parametrize(
    ("pct", "color"),
    [
        (100, style.GREEN),
        (51, style.GREEN),
        (50, style.YELLOW),
        (21, style.YELLOW),
        (20, style.ORANGE),
        (0.25, style.ORANGE),
        (0, style.RED),
    ],
)
def test_quota_thresholds(pct: float, color: str) -> None:
    quota = Quota("Ventana", pct)
    assert quota.color == color
    if 0 < pct < 1:
        assert quota.amount == "<1 %"


@pytest.mark.parametrize("state", list(AgentState))
def test_visible_state_is_translated_independently_of_process(state: AgentState) -> None:
    snapshot = sample()
    snapshot.platforms[0].status = state
    active = make_dashboard(snapshot, NOW, frozenset({"codex.exe"})).cards[0]
    assert active.present is True
    assert (active.status, active.status_color) == STATUS[state]
    assert "[" not in active.status
    assert active.quotas[0].percent == 0


def test_overdue_or_unknown_quotas_have_no_false_bar() -> None:
    snapshot = sample()
    stale = make_dashboard(snapshot, NOW + timedelta(minutes=5)).cards[0]
    assert stale.quotas == () and stale.quota_message == "Cuota sin actualizar"
    assert stale.warning == ""
    snapshot.platforms[0].weekly_remaining_pct = None
    assert make_dashboard(snapshot, NOW).cards[0].quota_message == "Cuota no disponible"


def test_exhausted_message_uses_last_affected_window() -> None:
    snapshot = sample()
    platform = snapshot.platforms[0]
    soon, later = NOW + timedelta(hours=2), NOW + timedelta(days=4)
    platform.rate_limits = RateLimitsSnapshot(
        source="test",
        limit_id="codex",
        updated_at=NOW,
        primary=RateLimitWindowSnapshot(
            used_percent=100, remaining_percent=0, window_minutes=300, resets_at=soon
        ),
        secondary=RateLimitWindowSnapshot(
            used_percent=100, remaining_percent=0, window_minutes=10080, resets_at=later
        ),
    )
    card = make_dashboard(snapshot, NOW).cards[0]
    assert tuple(quota.label for quota in card.quotas) == ("5 h", "Semana")
    assert card.warning == f"Cuota agotada\nReinicio {later.astimezone():%d/%m a las %H:%M}"
    platform.rate_limits.secondary.remaining_percent = 50
    assert (
        make_dashboard(snapshot, NOW).cards[0].warning.endswith(soon.astimezone().strftime("%H:%M"))
    )
    platform.rate_limits.is_stale = True
    assert make_dashboard(snapshot, NOW).cards[0].quotas == ()


def test_copilot_keeps_month_separate_and_disconnection_in_details() -> None:
    snapshot = sample()
    platform = snapshot.platforms[0]
    platform.platform_id = "copilot"
    platform.monthly_remaining_pct = 84
    platform.status_message = "Comprueba SDK y sesión"
    platform.status = AgentState.ERROR
    card = make_dashboard(snapshot, NOW).cards[0]
    assert card.quotas == (Quota("Mes", 84),)
    assert card.warning == "Comprueba SDK y sesión" and card.warning_color == style.RED


def test_markdown_and_system_notification_are_not_rendered_as_objectives() -> None:
    snapshot = sample()
    snapshot.platforms[0].task = TaskInfo(
        status=AgentState.WORKING,
        objective="[System: The active model has changed]",
        activity="**Revisión** de nóminas · " + "x" * 140,
        last_result="## Resultado\n- **Correcto**, `abc`. <script>alert(1)</script>",
    )
    card = make_dashboard(snapshot, NOW).cards[0]
    details = dict(card.details)
    assert "Objetivo" not in details
    assert details["Actividad"].startswith("Revisión") and details["Actividad"].endswith("…")
    spans = markdown_spans(card.result)
    assert ("Correcto", "bold") in spans
    assert ("abc", "code") in spans
    assert "<script>" in preview(card.result)


def test_preferences_roundtrip_and_bounds(tmp_path: Path) -> None:
    path = tmp_path / "ui.json"
    prefs = Preferences(x=100, y=250, width=425, height=610, topmost=False)
    save_preferences(path, prefs)
    assert load_preferences(path) == prefs
    path.write_text('{"width": 90000, "topmost": "false"}', encoding="utf-8")
    assert load_preferences(path) == Preferences()
    path.write_text("x" * 4097, encoding="utf-8")
    assert load_preferences(path) == Preferences()


def test_gemini_stale_value_has_no_bar_or_reset_warning() -> None:
    snapshot = sample()
    p = snapshot.platforms[0]
    p.platform_id = "antigravity"
    p.weekly_remaining_pct = None
    p.status_reason = "quota_stale"
    p.status_message = "Última lectura (antigua): Semana 94%\nAntigravity no respondió a tiempo."
    card = make_dashboard(snapshot, NOW).cards[0]
    assert card.quotas == () and card.warning == ""
    assert card.quota_message == "Última lectura (antigua): Semana 94%"
    assert "Antigravity no respondió a tiempo." in dict(card.details)["Aviso"]


def test_hermes_indicates_provider_instead_of_inventing_quota() -> None:
    snapshot = sample()
    p = snapshot.platforms[0]
    p.platform_id = "hermes"
    p.weekly_remaining_pct = None
    p.session = SessionInfo(session_id="test", started_at=NOW, model_provider="nous")
    card = make_dashboard(snapshot, NOW).cards[0]
    assert card.quotas == ()
    assert "Nous" in card.quota_message and "/usage" in card.quota_message
    assert "Proveedor: nous" in card.log


def test_work_summary_and_technical_log_stay_separate() -> None:
    from agent_control_hub.models import ActivityItem, DesktopTaskDetails, UsageBreakdown

    snapshot = sample()
    p = snapshot.platforms[0]
    p.task = TaskInfo(
        status=AgentState.WORKING,
        activity="No debe salir el argumento",
        last_result="Resultado anterior",
        pending="Pendiente anterior",
    )
    p.recent_activity = [
        ActivityItem(
            activity_type="tool",
            label="Ejecutando comando",
            summary="No debe salir el argumento",
            status=AgentState.WORKING,
            timestamp=NOW,
        ),
        ActivityItem(
            activity_type="tool_result",
            label="Herramienta completada: exec_command",
            summary="Código de salida 0",
            status=AgentState.COMPLETED,
            timestamp=NOW - timedelta(seconds=10),
        ),
    ]
    p.usage = UsageBreakdown(context_used_percent_estimated=37)
    d = make_dashboard(
        snapshot,
        NOW,
        codex_detail=DesktopTaskDetails(
            result="# Respuesta\nFinal",
            progress="Los datos de ejemplo están listos. Queda validar la descarga.\n\n"
            "Después revisamos el formato.\nSABAS_SECURITY_VERDICT: PASS",
            workdir="/test",
        ),
    ).cards[0]
    assert dict(d.details) == {
        "Proyecto": "demo",
        "Actividad": "Los datos de ejemplo están listos. Queda validar la descarga.",
    }
    assert d.result == "# Respuesta\nFinal" and d.result_note == ""
    assert "exec_command" in d.log and "salida 0" in d.log and "/test" in d.log
    assert "No debe salir" not in d.log
    assert d.context is not None and d.context.percent == 37 and d.context.is_context
    p.task.status = AgentState.COMPLETED
    d = make_dashboard(snapshot, NOW).cards[0]
    assert dict(d.details).get("Último resultado") == "Resultado anterior"
    assert dict(d.details).get("Pendiente") == "Pendiente anterior"
    assert "Actividad" not in dict(d.details)
    assert "Resumen disponible" in d.result_note


def test_startup_is_not_a_failure_and_a_tool_trace_is_not_a_progress_update() -> None:
    assert make_dashboard(None, NOW).title == "Iniciando"
    assert make_dashboard(None, NOW, worker_error="Servicio detenido").title == "No disponible"
    snapshot = sample()
    p = snapshot.platforms[0]
    p.task = TaskInfo(status=AgentState.WORKING, activity="Ejecutando herramienta: exec_command")
    assert dict(make_dashboard(snapshot, NOW).cards[0].details)["Actividad"] == "En curso"


def test_summary_hides_machine_receipts_and_keeps_first_readable_paragraph() -> None:
    from agent_control_hub.widget_view import narrative_excerpt

    assert narrative_excerpt("SABAS_SECURITY_VERDICT: PASS\nSABAS_SECURITY_FINGERPRINT: demo") == ""
    assert narrative_excerpt("# Estado\n\nFalta revisar la descarga.\n\nOtro párrafo.") == (
        "Falta revisar la descarga."
    )
    short = narrative_excerpt("dato " * 90)
    assert len(short) <= 118 and short.endswith("…")
