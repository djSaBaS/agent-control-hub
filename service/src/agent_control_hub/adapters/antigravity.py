"""Cuotas de Gemini obtenidas con la CLI oficial de Antigravity."""

import asyncio
import json
import os
import shutil
import subprocess
from contextlib import suppress
from datetime import datetime
from pathlib import Path
from time import monotonic

from agent_control_hub.adapters.base import PlatformAdapter
from agent_control_hub.models import AgentState, PlatformSnapshot

WINDOWS = {"gemini-5h": "rolling_remaining_pct", "gemini-weekly": "weekly_remaining_pct"}


def _parse_quotas(raw: bytes) -> dict[str, tuple[int, datetime | None]]:
    """Lee solo ventanas Gemini confirmadas; no interpreta texto libre ni otros grupos."""
    try:
        envelope = json.loads(raw)
        if envelope["status"] != "SUCCESS" or envelope["command"]["name"] != "usage":
            return {}
        groups = envelope["command"]["data"]["groups"]
        result: dict[str, tuple[int, datetime | None]] = {}
        seen: set[str] = set()
        for group in groups:
            for bucket in group["buckets"]:
                name = WINDOWS.get(bucket.get("id"))
                fraction = bucket.get("remaining_fraction")
                if name is None:
                    continue
                if name in seen:
                    return {}
                seen.add(name)
                if bucket.get("disabled", False) is not False:
                    continue
                # Nunca redondear una fracción positiva a cero.
                if type(fraction) in (float, int) and 0 <= fraction <= 1:
                    pct = max(1, int(fraction * 100)) if fraction else 0
                    reset = None
                    value = bucket.get("reset_time")
                    if isinstance(value, str):
                        with suppress(ValueError):
                            timestamp = datetime.fromisoformat(value)
                            if timestamp.tzinfo is not None:
                                reset = timestamp
                    result[name] = pct, reset
        return result
    except (ValueError, KeyError, TypeError, AttributeError):
        return {}


def parse_usage(raw: bytes) -> dict[str, int]:
    """Expone los porcentajes sin mezclar la hora del otro grupo de cuotas."""

    return {name: pct for name, (pct, _) in _parse_quotas(raw).items()}


def _next_reset(quotas: dict[str, tuple[int, datetime | None]]) -> datetime | None:
    """Solo anuncia recuperación si se conoce el reinicio de todas las ventanas agotadas."""

    exhausted = [reset for pct, reset in quotas.values() if pct == 0]
    if exhausted:
        if None in exhausted:
            return None
        return max(reset for reset in exhausted if reset is not None)
    upcoming = [reset for _, reset in quotas.values() if reset is not None]
    return min(upcoming, default=None)


class AntigravityAdapter(PlatformAdapter):
    """Consulta una CLI instalada, con caché independiente del refresco del widget."""

    def __init__(self, cli_path: Path | None = None) -> None:
        self._cli_path = cli_path
        self._next_refresh = 0.0
        self._last: PlatformSnapshot | None = None

    @property
    def platform_id(self) -> str:
        return "antigravity"

    def _query(self, executable: str) -> dict[str, tuple[int, datetime | None]]:
        try:
            completed = subprocess.run(
                [executable, "usage", "--json"],
                check=True,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=12,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.SubprocessError):
            return {}
        return _parse_quotas(completed.stdout) if len(completed.stdout) <= 64 * 1024 else {}

    def _executable(self) -> str | None:
        """Resuelve la CLI oficial sin depender del PATH de pythonw."""

        if self._cli_path is not None:
            candidates = [self._cli_path]
        elif os.name == "nt":
            appdata = os.environ.get("LOCALAPPDATA")
            candidates = [Path(appdata) / "agy" / "bin" / "agy.exe"] if appdata else []
            on_path = shutil.which("agy.exe")
            if on_path:
                candidates.append(Path(on_path))
        else:
            on_path = shutil.which("agy")
            candidates = [Path(on_path)] if on_path else []
        # Nunca ejecutar envoltorios en Windows ni caminos relativos.
        for path in candidates:
            if (
                path.is_absolute()
                and (os.name != "nt" or path.suffix.casefold() == ".exe")
                and path.is_file()
            ):
                return str(path)
        return None

    async def collect(self) -> PlatformSnapshot:
        if self._last is not None and monotonic() < self._next_refresh:
            return self._last
        executable = self._executable()
        values = await asyncio.to_thread(self._query, executable) if executable else {}
        if values:
            message = "Cuota consultada"
        elif not executable:
            message = "CLI no encontrada: instala Antigravity CLI (agy)."
        else:
            message = "Sin datos: comprueba agy usage --json."
        self._last = PlatformSnapshot(
            platform_id=self.platform_id,
            display_name="Gemini · Antigravity",
            status=AgentState.IDLE if executable else AgentState.OFFLINE,
            status_message=message,
            rolling_remaining_pct=values.get("rolling_remaining_pct", (None, None))[0],
            weekly_remaining_pct=values.get("weekly_remaining_pct", (None, None))[0],
            next_reset_at=_next_reset(values),
        )
        self._next_refresh = monotonic() + 300
        return self._last
