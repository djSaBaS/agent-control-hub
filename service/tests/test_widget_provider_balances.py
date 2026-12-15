"""Verify opt-in providers, fixed routing and the difference between zero and missing."""

from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from agent_control_hub.models import DeviceSnapshot
from agent_control_hub.widget_preferences import Preferences, load_preferences, save_preferences
from agent_control_hub.widget_provider_balances import (
    MAX_BODY,
    RUNWAY_HOST,
    RunwayBalance,
    fetch_runway_balance,
)
from agent_control_hub.widget_view import make_dashboard

NOW = datetime(2026, 12, 14, tzinfo=UTC)


@pytest.mark.parametrize(
    ("code", "body", "credits"),
    [
        (200, b'{"creditBalance":0}', 0),
        (200, b'{"creditBalance":123.5}', 123.5),
        (200, b'{"creditBalance":true}', None),
        (200, b'{"creditBalance":-5}', None),
        (200, b'{"creditBalance":NaN}', None),
        (200, b"{}", None),
        (200, b"x" * (MAX_BODY + 1), None),
        (302, b"", None),
        (403, b"secret in body", None),
        (429, b"", None),
    ],
)
def test_runway_read_is_bounded_and_never_redirects(
    code: int, body: bytes, credits: float | None
) -> None:
    with patch("agent_control_hub.widget_provider_balances.http.client.HTTPSConnection") as ctor:
        conn = ctor.return_value
        response = Mock(status=code)
        response.read.return_value = body
        conn.getresponse.return_value = response
        result = fetch_runway_balance("test-token")
        assert result.credits == credits
        assert "test-token" not in repr(result)
        assert "secret in body" not in repr(result)
        ctor.assert_called_once_with(RUNWAY_HOST, timeout=5)
        conn.request.assert_called_once()
        assert conn.request.call_args.args == ("GET", "/v1/organization")
        assert conn.request.call_args.kwargs["headers"]["X-Runway-Version"] == "2024-11-06"
        if code == 200:
            response.read.assert_called_once_with(MAX_BODY + 1)
        else:
            response.read.assert_not_called()
        conn.close.assert_called_once()


def test_missing_or_invalid_key_does_not_connect() -> None:
    with patch("agent_control_hub.widget_provider_balances.http.client.HTTPSConnection") as ctor:
        assert fetch_runway_balance("").credits is None
        assert fetch_runway_balance("bad\nheader").credits is None
        ctor.assert_not_called()


def test_timeout_or_exception_does_not_leak_details() -> None:
    with patch("agent_control_hub.widget_provider_balances.http.client.HTTPSConnection") as ctor:
        ctor.return_value.request.side_effect = TimeoutError("do not display")
        assert fetch_runway_balance("test-token") == RunwayBalance(
            status="No se pudo consultar Runway"
        )
        ctor.return_value.close.assert_called_once()


def test_provider_prefs_and_scope_are_explicit(tmp_path: Path) -> None:
    path = tmp_path / "prefs.json"
    assert load_preferences(path).optional_providers == ()
    save_preferences(path, Preferences(optional_providers=("cursor", "runway", "other")))
    assert load_preferences(path).optional_providers == ("cursor", "runway")
    snapshot = DeviceSnapshot(generated_at=NOW)
    assert make_dashboard(snapshot, NOW).cards == ()
    view = make_dashboard(
        snapshot,
        NOW,
        frozenset({"cursor.exe"}),
        optional_providers=("cursor", "runway"),
        runway=RunwayBalance(5.5, "ok"),
    )
    cursor, runway = view.cards
    assert cursor.present and not cursor.quotas
    assert runway.web_only and not runway.quotas
    assert runway.quota_message == "Créditos API: 5.5"
    assert view.title == "1 de 1 abiertas"
    assert view.alert is None
    empty = make_dashboard(snapshot, NOW, optional_providers=("runway",), runway=RunwayBalance(0))
    assert empty.alert is not None and empty.alert.warning == "Créditos API agotados"


def test_widget_network_only_after_opt_in_and_at_bounded_rate() -> None:
    from concurrent.futures import Future

    from agent_control_hub.widget import Widget

    event: Future[RunwayBalance] = Future()
    event.set_result(RunwayBalance(12, "ok"))
    widget = Widget.__new__(Widget)
    widget._online = True
    widget._runway_secret = "fake-api-key"
    widget._runway = RunwayBalance()
    widget._runway_result = None
    widget._runway_next = 0
    widget._runway_checked = 0
    widget.preferences = Preferences()
    widget.pool = Mock()
    widget.pool.submit.return_value = event

    with patch("agent_control_hub.widget.monotonic", return_value=100) as clock:
        widget._refresh_runway()
        widget.pool.submit.assert_not_called()
        widget.preferences.optional_providers = ("runway",)
        widget._refresh_runway()
        widget._refresh_runway()
        widget._refresh_runway()
        assert widget._runway.credits == 12
        widget.pool.submit.assert_called_once()
        clock.return_value = 401
        widget._refresh_runway()
        assert widget.pool.submit.call_count == 2
        widget._online = False
        widget._refresh_runway()
        assert widget._runway.credits is None
        clock.return_value = 800
        widget._refresh_runway()
        assert widget.pool.submit.call_count == 2
