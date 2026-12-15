"""Local provider choices must not promise a balance or require account access."""

from datetime import UTC, datetime
from pathlib import Path

from agent_control_hub.models import DeviceSnapshot
from agent_control_hub.widget_preferences import Preferences, load_preferences, save_preferences
from agent_control_hub.widget_view import make_dashboard

NOW = datetime(2026, 12, 15, 8, tzinfo=UTC)


def test_optional_local_cards_remain_opt_in_and_never_report_fake_balances(tmp_path: Path) -> None:
    path = tmp_path / "widget-ui.json"
    assert not load_preferences(path).optional_providers
    save_preferences(path, Preferences(optional_providers=("cursor", "runway", "other")))
    assert load_preferences(path).optional_providers == ("cursor", "runway")
    snapshot = DeviceSnapshot(generated_at=NOW)
    assert make_dashboard(snapshot, NOW).cards == ()
    view = make_dashboard(
        snapshot,
        NOW,
        frozenset({"cursor.exe"}),
        optional_providers=load_preferences(path).optional_providers,
    )
    cursor, runway = view.cards
    assert cursor.present and cursor.quota_message == "Cuota local no disponible"
    assert runway.present is None and runway.quota_message == "Créditos locales no disponibles"
    assert not cursor.quotas and not runway.quotas and not runway.track_presence
    assert view.title == "1 de 1 abiertas"
    assert view.alert is None
