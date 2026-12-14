"""Cuotas de Gemini obtenidas con la CLI oficial de Antigravity."""

import asyncio
import json
import os
import shutil
import subprocess
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from time import monotonic

from agent_control_hub.adapters.base import PlatformAdapter
from agent_control_hub.models import AgentState, PlatformSnapshot

WINDOWS = {"gemini-5h": "rolling_remaining_pct", "gemini-weekly": "weekly_remaining_pct"}


QuotaValues = dict[str, tuple[int, datetime | None]]
_REFRESH_SECONDS = 300
_RETRY_SECONDS = (45, 120, 300)
_MAX_LAST_AGE = 600


@dataclass(frozen=True)
class QuotaRead:
    """Resultado normalizado; nunca contiene stdout, stderr ni tokens."""

    values: QuotaValues
    issue: str = ""


def _decode_usage(raw: bytes) -> QuotaRead:
    """Valida las ventanas Gemini sin mezclar otros grupos o estados."""

    if len(raw) > 64 * 1024:
        return QuotaRead({}, "La respuesta de Antigravity superó el límite de tamaño.")
    try:
        envelope = json.loads(raw)
    except (ValueError, UnicodeError):
        return QuotaRead({}, "Antigravity no devolvió JSON utilizable.")
    try:
        if envelope["status"] != "SUCCESS":
            return QuotaRead({}, "Antigravity no confirmó la consulta de cuota.")
        if envelope["command"]["name"] != "usage":
            return QuotaRead({}, "Respuesta de cuota de Antigravity no reconocida.")
        groups = envelope["command"]["data"]["groups"]
        result: QuotaValues = {}
        duplicates: set[str] = set()
        for group in groups:
            for bucket in group["buckets"]:
                name = WINDOWS.get(bucket.get("id"))
                fraction = bucket.get("remaining_fraction")
                if name is None or bucket.get("disabled", False) is not False:
                    continue
                if type(fraction) not in (float, int) or not 0 <= fraction <= 1:
                    continue
                pct = max(1, int(fraction * 100)) if fraction else 0
                reset = None
                value = bucket.get("reset_time")
                if isinstance(value, str):
                    with suppress(ValueError):
                        timestamp = datetime.fromisoformat(value)
                        if timestamp.tzinfo is not None:
                            reset = timestamp
                if name in result:
                    duplicates.add(name)
                result[name] = pct, reset
        for name in duplicates:
            result.pop(name)
        return (
            QuotaRead(result)
            if result
            else QuotaRead({}, "Antigravity no devolvió ventanas Gemini válidas.")
        )
    except (ValueError, KeyError, TypeError, AttributeError):
        return QuotaRead({}, "Formato de cuota de Antigravity no reconocido.")


def _parse_quotas(raw: bytes) -> QuotaValues:
    return _decode_usage(raw).values


def parse_usage(raw: bytes) -> dict[str, int]:
    """Expone los porcentajes sin mezclar la hora del otro grupo de cuotas."""

    return {name: pct for name, (pct, _) in _parse_quotas(raw).items()}


def _next_reset(quotas: QuotaValues) -> datetime | None:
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
        self._last_valid: tuple[float, QuotaValues] | None = None
        self._last_executable: str | None = None
        self._failures = 0
        self._issue = ""

    @property
    def platform_id(self) -> str:
        return "antigravity"

    def _query(self, executable: str) -> QuotaRead:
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
        except subprocess.TimeoutExpired:
            return QuotaRead({}, "Antigravity no respondió a tiempo.")
        except subprocess.CalledProcessError:
            return QuotaRead({}, "Falló agy usage; comprueba la sesión o la conexión.")
        except OSError:
            return QuotaRead({}, "No se pudo ejecutar Antigravity CLI.")
        return _decode_usage(completed.stdout)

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

    def _snapshot(self, executable: str | None, reading: QuotaRead, now: float) -> PlatformSnapshot:
        """El último dato queda solo como texto antiguo; nunca activa alertas o barras."""

        values = reading.values
        reason = None
        message = "Cuota consultada" if values else reading.issue
        if not values and self._last_valid is not None:
            checked_at, previous = self._last_valid
            if now - checked_at < _MAX_LAST_AGE:
                labels = {"rolling_remaining_pct": "Ventana", "weekly_remaining_pct": "Semana"}
                parts = " · ".join(f"{labels[key]} {quota[0]}%" for key, quota in previous.items())
                reason = "quota_stale"
                message = f"Última lectura (antigua): {parts}\n{reading.issue}"
        return PlatformSnapshot(
            platform_id=self.platform_id,
            display_name="Gemini · Antigravity",
            status=AgentState.IDLE if executable else AgentState.OFFLINE,
            status_reason=reason,
            status_message=message,
            rolling_remaining_pct=values.get("rolling_remaining_pct", (None, None))[0],
            weekly_remaining_pct=values.get("weekly_remaining_pct", (None, None))[0],
            next_reset_at=_next_reset(values),
        )

    async def collect(self) -> PlatformSnapshot:
        now = monotonic()
        if self._last is not None and now < self._next_refresh:
            if (
                self._last.status_reason == "quota_stale"
                and self._last_valid is not None
                and now - self._last_valid[0] >= _MAX_LAST_AGE
            ):
                self._last_valid = None
                self._last = self._snapshot(self._last_executable, QuotaRead({}, self._issue), now)
            return self._last
        executable = self._executable()
        if executable != self._last_executable:
            self._last_valid = None
            self._failures = 0
        self._last_executable = executable
        if executable:
            reading = await asyncio.to_thread(self._query, executable)
        else:
            reading = QuotaRead({}, "CLI no encontrada: instala Antigravity CLI (agy).")
        now = monotonic()
        self._issue = reading.issue
        if reading.values:
            self._last_valid = now, reading.values
            self._failures = 0
            interval = _REFRESH_SECONDS
        elif executable:
            interval = _RETRY_SECONDS[min(self._failures, len(_RETRY_SECONDS) - 1)]
            self._failures = min(self._failures + 1, len(_RETRY_SECONDS))
        else:
            interval = _REFRESH_SECONDS
        self._next_refresh = now + interval
        self._last = self._snapshot(executable, reading, now)
        return self._last
