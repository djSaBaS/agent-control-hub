"""Cuotas de Gemini obtenidas con la CLI oficial de Antigravity."""

import asyncio
import json
import os
import shutil
import subprocess
from pathlib import Path
from time import monotonic

from agent_control_hub.adapters.base import PlatformAdapter
from agent_control_hub.models import AgentState, PlatformSnapshot

WINDOWS = {"gemini-5h": "rolling_remaining_pct", "gemini-weekly": "weekly_remaining_pct"}


def parse_usage(raw: bytes) -> dict[str, int]:
    """Lee solo ventanas Gemini confirmadas; no interpreta texto libre ni otros grupos."""
    try:
        envelope = json.loads(raw)
        if envelope["status"] != "SUCCESS" or envelope["command"]["name"] != "usage":
            return {}
        groups = envelope["command"]["data"]["groups"]
        result: dict[str, int] = {}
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
                    result[name] = max(1, int(fraction * 100)) if fraction else 0
        return result
    except (ValueError, KeyError, TypeError, AttributeError):
        return {}


class AntigravityAdapter(PlatformAdapter):
    """Consulta una CLI instalada, con caché independiente del refresco del widget."""

    def __init__(self) -> None:
        self._next_refresh = 0.0
        self._last: PlatformSnapshot | None = None

    @property
    def platform_id(self) -> str:
        return "antigravity"

    def _query(self, executable: str) -> dict[str, int]:
        try:
            completed = subprocess.run(
                [executable, "usage", "--json"],
                check=True,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=12,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
        except (OSError, subprocess.SubprocessError):
            return {}
        return parse_usage(completed.stdout) if len(completed.stdout) <= 64 * 1024 else {}

    async def collect(self) -> PlatformSnapshot:
        if self._last is not None and monotonic() < self._next_refresh:
            return self._last
        executable = shutil.which("agy")
        # No ejecutar envoltorios de comandos en Windows.
        if os.name == "nt" and executable and Path(executable).suffix.lower() != ".exe":
            executable = None
        values = await asyncio.to_thread(self._query, executable) if executable else {}
        self._last = PlatformSnapshot(
            platform_id=self.platform_id,
            display_name="Gemini · Antigravity",
            status=AgentState.IDLE if executable else AgentState.OFFLINE,
            status_message="Cuota consultada" if values else "Cuota no disponible",
            rolling_remaining_pct=values.get("rolling_remaining_pct"),
            weekly_remaining_pct=values.get("weekly_remaining_pct"),
        )
        self._next_refresh = monotonic() + 300
        return self._last
