"""Preferencias locales de geometría, visibilidad y avisos."""

import json
import os
import sys
from contextlib import suppress
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

from agent_control_hub import widget_style as style

# Preserve opt-in choices from previous versions, without using account credentials.
OPTIONAL_PROVIDERS = {"cursor": "Cursor", "runway": "Runway"}


@dataclass
class Preferences:
    x: int | None = None
    y: int | None = None
    width: int = style.DEFAULT_WIDTH
    height: int = style.DEFAULT_HEIGHT
    topmost: bool = True
    hidden_agents: tuple[str, ...] = ()
    pulse_alerts: bool = True
    optional_providers: tuple[str, ...] = ()


def application_data() -> Path:
    """Carpeta privada de preferencias para la plataforma actual."""

    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "AgentControlHub"
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "AgentControlHub"


def preferences_path() -> Path:
    return application_data() / "widget-ui.json"


def _int(value: object, low: int, high: int, fallback: int | None) -> int | None:
    if type(value) is int and low <= value <= high:
        return value
    return fallback


def load_preferences(path: Path) -> Preferences:
    try:
        with path.open("rb") as handle:
            raw = handle.read(4097)
        if len(raw) > 4096:
            return Preferences()
        data = json.loads(raw)
        if not isinstance(data, dict):
            return Preferences()
        width = _int(data.get("width"), style.MIN_WIDTH, style.MAX_WIDTH, style.DEFAULT_WIDTH)
        height = _int(data.get("height"), style.MIN_HEIGHT, style.MAX_HEIGHT, style.DEFAULT_HEIGHT)
        pinned = data.get("topmost")
        hidden = data.get("hidden_agents")
        optional = data.get("optional_providers")
        return Preferences(
            x=_int(data.get("x"), -32768, 32768, None),
            y=_int(data.get("y"), -32768, 32768, None),
            width=width if width is not None else style.DEFAULT_WIDTH,
            height=height if height is not None else style.DEFAULT_HEIGHT,
            topmost=pinned if isinstance(pinned, bool) else True,
            hidden_agents=tuple(
                key for key in hidden[:40] if isinstance(key, str) and 0 < len(key) <= 40
            )
            if isinstance(hidden, list)
            else (),
            pulse_alerts=data.get("pulse_alerts") is not False,
            optional_providers=tuple(
                key for key in OPTIONAL_PROVIDERS if isinstance(optional, list) and key in optional
            ),
        )
    except (OSError, ValueError):
        return Preferences()


def save_preferences(path: Path, preferences: Preferences) -> None:
    """Escritura atómica; un fallo no debe interrumpir el panel."""

    temp = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, prefix=".widget-ui-", delete=False
        ) as handle:
            temp = Path(handle.name)
            json.dump(asdict(preferences), handle)
        os.replace(temp, path)
    except OSError:
        pass
    finally:
        if temp is not None:
            with suppress(OSError):
                temp.unlink(missing_ok=True)
