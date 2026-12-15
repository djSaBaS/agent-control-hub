"""Prueba gráfica real cuando existe un escritorio (o servidor X de pruebas)."""

import os
import tkinter as tk
from datetime import UTC, datetime
from pathlib import Path

import pytest

from agent_control_hub.models import (
    AgentState,
    DeviceSnapshot,
    PlatformSnapshot,
    TaskInfo,
    UsageBreakdown,
)
from agent_control_hub.widget import Widget


@pytest.mark.parametrize("scale", [1.0, 1.25, 1.5, 2.0])
def test_three_views_and_incremental_updates(tmp_path: Path, scale: float) -> None:
    try:
        root = tk.Tk()
    except tk.TclError:
        if os.environ.get("WIDGET_REQUIRE_DISPLAY") == "1":
            pytest.fail("No se pudo abrir la pantalla virtual del CI")
        pytest.skip("Tk no dispone de un escritorio para la prueba gráfica")
    try:
        root.tk.call("tk", "scaling", scale * 96 / 72)
        prefs = tmp_path / "layout.json"
        widget = Widget(root, tmp_path / "snapshot.json", prefs)
        widget.snapshot = DeviceSnapshot(
            generated_at=datetime.now(UTC),
            platforms=[
                PlatformSnapshot(
                    platform_id="codex",
                    display_name="OpenAI Codex",
                    status=AgentState.COMPLETED,
                    weekly_remaining_pct=84,
                    task=TaskInfo(
                        status=AgentState.WORKING, activity="Leyendo", last_result="Informe inicial"
                    ),
                    usage=UsageBreakdown(context_used_percent_estimated=83),
                ),
                PlatformSnapshot(
                    platform_id="copilot",
                    display_name="GitHub Copilot",
                    status=AgentState.IDLE,
                    monthly_remaining_pct=30,
                ),
                PlatformSnapshot(
                    platform_id="hermes",
                    display_name="Hermes Agent",
                    status=AgentState.WORKING,
                    usage=UsageBreakdown(
                        context_used_percent_estimated=83,
                        context_estimation_method="reported",
                    ),
                ),
            ],
        )
        widget.processes = frozenset({"github.exe", "codex.exe", "hermes.exe"})
        widget.draw()
        root.update()
        compact_height = root.winfo_height()
        card = widget.cards["codex"]
        assert card.model is not None
        assert widget.model and widget.model.alert and widget.model.alert.severity == 1
        assert card.model.warning == ""
        assert widget.model.alert.key == "hermes"
        assert "/compress" in widget.model.alert.warning
        widget.toggle_card("codex")
        root.update()
        assert widget.cards["codex"].expanded
        assert root.winfo_height() > compact_height or widget.scroll.winfo_manager()
        fields = tuple(card.detail_fields)
        outline = card.find_withtag("card")
        geometry = root.winfo_geometry()
        pulse = widget._pulse_job
        copilot = widget.cards["copilot"]
        meter = copilot.bars[0].track.find_all()
        refresh_events: list[str] = []
        for element in (card, card.details, card.result_button):
            element.bind("<Unmap>", lambda _event: refresh_events.append("unmap"), add="+")
        for activity, quota in (("Empezando", 31), ("Revisando", 32)):
            widget.snapshot.platforms[0].task = TaskInfo(
                status=AgentState.WORKING, activity=activity, last_result="Informe actual"
            )
            widget.snapshot.platforms[1].monthly_remaining_pct = quota
            widget.draw()
            root.update()
            assert tuple(card.detail_fields) == fields
            assert card.find_withtag("card") == outline
            assert copilot.bars[0].track.find_all() == meter
            assert root.winfo_geometry() == geometry
            assert widget._pulse_job == pulse
        assert not refresh_events
        assert any(field.cget("text") == "Revisando" for _, _, field in fields)
        assert widget.cards["codex"] is card and card.expanded
        assert widget.cards["copilot"].bars[0].value is not None
        assert widget.cards["copilot"].bars[0].value.percent == 32

        widget.snapshot.platforms[1].monthly_remaining_pct = 0
        widget.draw()
        root.update()
        assert widget.model and widget.model.alert and widget.model.alert.severity == 2

        # Clearing that alert does not pulse again for the remaining context warning.
        widget.snapshot.platforms[1].monthly_remaining_pct = 20
        widget.draw()
        root.update()
        assert widget._pulse_job is None
        widget.snapshot.platforms[1].monthly_remaining_pct = 0

        widget.toggle_all()
        root.update()
        assert all(item.expanded for item in widget.cards.values())
        widget.processes = frozenset()
        widget.draw()
        root.update()
        assert not widget.list_visible
        assert root.winfo_height() < compact_height
        widget.toggle_list()
        root.update()
        assert widget.list_visible and not widget.quiet_expanded
        assert widget.cards["codex"].state.cget("text") == ""
        assert not widget.cards["codex"].bars[0].winfo_manager()
        assert not widget.cards["copilot"].bars[0].winfo_manager()
        assert "Cuota agotada" in widget.cards["copilot"].warning.cget("text")
        widget.open_settings()
        assert widget._settings_window is not None
        assert widget._settings_window.winfo_exists()

        widget.toggle_pin()
        assert prefs.exists()
        assert not widget.preferences.topmost
    finally:
        root.destroy()


def test_selected_apps_are_visible_without_a_statusline_and_demo_is_isolated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    try:
        root = tk.Tk()
    except tk.TclError:
        if os.environ.get("WIDGET_REQUIRE_DISPLAY") == "1":
            pytest.fail("No se pudo abrir la pantalla virtual del CI")
        pytest.skip("Tk no dispone de un escritorio para la prueba gráfica")

    from agent_control_hub import widget as module
    from agent_control_hub.widget_preferences import Preferences, save_preferences

    def unexpected_metrics(_now: datetime) -> tuple[PlatformSnapshot, ...]:
        pytest.fail("La demo no debe consultar métricas del equipo")

    monkeypatch.setattr(module, "read_statuslines", unexpected_metrics)
    path, prefs = tmp_path / "snapshot.json", tmp_path / "layout.json"
    save_preferences(prefs, Preferences(optional_providers=("cursor", "runway")))
    original = prefs.read_bytes()
    snapshot = DeviceSnapshot(generated_at=datetime.now(UTC))
    try:
        widget = Widget(root, path, prefs)
        widget.snapshot = snapshot
        widget.draw()
        root.update_idletasks()
        assert set(widget.cards) == {"claude", "qwen-code", "cursor"}
        for key in ("claude", "qwen-code"):
            assert widget.cards[key].state.cget("text") == "Sin lectura local"
        widget.toggle_card("cursor")
        buttons = widget.cards["cursor"].details.winfo_children()
        assert not any(
            isinstance(b, tk.Button) and b.cget("text") == "Abrir panel" for b in buttons
        )
    finally:
        root.destroy()

    root = tk.Tk()
    try:
        demo = Widget(root, path, prefs, demo=True)
        demo.snapshot = snapshot
        demo.refresh()
        demo.toggle_pin()
        root.update_idletasks()
        assert demo._metrics_result is None
        assert demo.model and not demo.model.cards
        assert prefs.read_bytes() == original
    finally:
        root.destroy()


def test_contracting_details_at_bottom_resets_canvas_before_next_refresh(tmp_path: Path) -> None:
    try:
        root = tk.Tk()
    except tk.TclError:
        if os.environ.get("WIDGET_REQUIRE_DISPLAY") == "1":
            pytest.fail("No se pudo abrir la pantalla virtual del CI")
        pytest.skip("Tk no dispone de un escritorio para la prueba gráfica")
    try:
        widget = Widget(root, tmp_path / "snapshot.json", tmp_path / "settings.json")
        widget.preferences.height = 160
        widget.snapshot = DeviceSnapshot(
            generated_at=datetime.now(UTC),
            platforms=[
                PlatformSnapshot(
                    platform_id=f"test-{index}",
                    display_name=f"Agente {index}",
                    status=AgentState.COMPLETED,
                    task=TaskInfo(
                        status=AgentState.COMPLETED,
                        last_result="El resultado tiene información adicional.",
                        pending="Confirmar el resultado.",
                        last_activity_at=datetime.now(UTC),
                    ),
                )
                for index in range(6)
            ],
        )
        widget.draw()
        root.update()
        compact_width = widget.viewport.winfo_width()
        widget.global_details.invoke()
        root.update()
        widget.viewport.yview_moveto(1)
        assert widget.viewport.yview()[0] > 0
        widget.global_details.invoke()
        assert widget.viewport.yview()[0] == 0
        root.update_idletasks()
        assert widget.viewport.yview()[0] == 0
        assert widget.viewport.winfo_width() == compact_width
        assert not any(card.expanded for card in widget.cards.values())
    finally:
        root.destroy()


def test_long_details_grow_and_shrink_with_card_width(tmp_path: Path) -> None:
    try:
        root = tk.Tk()
    except tk.TclError:
        if os.environ.get("WIDGET_REQUIRE_DISPLAY") == "1":
            pytest.fail("No se pudo abrir la pantalla virtual del CI")
        pytest.skip("Tk no dispone de un escritorio para la prueba gráfica")
    try:
        root.tk.call("tk", "scaling", 96 / 72)
        widget = Widget(root, tmp_path / "snapshot.json", tmp_path / "settings.json")
        widget.preferences.width = 340
        result = "Resultado de la comprobación: " + ("certificación extensa de prueba " * 3)
        widget.snapshot = DeviceSnapshot(
            generated_at=datetime.now(UTC),
            platforms=[
                PlatformSnapshot(
                    platform_id="codex",
                    display_name="OpenAI Codex",
                    status=AgentState.COMPLETED,
                    task=TaskInfo(status=AgentState.COMPLETED, last_result=result, pending=result),
                )
            ],
        )
        widget.draw()
        widget.toggle_card("codex")
        root.update()
        fields = {key.cget("text"): value for _, key, value in widget.cards["codex"].detail_fields}
        narrow = {
            name: fields[name].winfo_reqheight() for name in ("Último resultado", "Pendiente")
        }
        # A forced line count crops the rendered text rather than giving it more height.
        assert all(int(fields[name].cget("height")) == 0 for name in narrow)
        assert all(fields[name].winfo_height() >= height for name, height in narrow.items())

        widget.preferences.width = 540
        widget._queue_layout()
        root.update()
        assert all(fields[name].winfo_reqheight() < height for name, height in narrow.items())
        widget.preferences.width = 340
        widget._queue_layout()
        root.update()
        assert all(fields[name].winfo_reqheight() == height for name, height in narrow.items())
    finally:
        root.destroy()
