"""Adaptador inicial para detectar GitHub Copilot CLI."""

# Importa utilidades estándar para localizar ejecutables instalados.
import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from time import monotonic

# Importa el contrato común y los modelos normalizados del servicio.
from agent_control_hub.adapters.base import PlatformAdapter
from agent_control_hub.adapters.copilot_quota import query_chat_quota
from agent_control_hub.models import AgentState, PlatformSnapshot


# Implementa la primera fase de integración con GitHub Copilot.
def read_monthly_usage(path: Path) -> float | None:
    """Importa un informe oficial de créditos del mes actual, nunca un saldo."""
    try:
        with path.open("rb") as source:
            raw = source.read(256 * 1024 + 1)
        if len(raw) > 256 * 1024:
            return None
        report = json.loads(raw)
        now = datetime.now().astimezone()
        period = report["timePeriod"]
        if (period.get("year"), period.get("month")) != (now.year, now.month):
            return None
        amounts = []
        for row in report["usageItems"]:
            if row["product"] != "Copilot AI Credits" or row["unitType"] != "ai-credits":
                continue
            quantity = row["grossQuantity"]
            if type(quantity) not in (int, float) or not 0 <= quantity <= 1e9:
                return None
            amounts.append(quantity)
        return float(sum(amounts)) if amounts else None
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


class CopilotAdapter(PlatformAdapter):
    """Recoge la cuota mensual de Chat o, por separado, créditos del informe."""

    def __init__(self, executable: str = "copilot", usage_file: Path | None = None) -> None:
        self._executable = executable
        self._usage_file = usage_file
        self._live: tuple[int, datetime | None] | None = None
        self._next_refresh = 0.0

    @property
    def platform_id(self) -> str:
        return "copilot"

    async def collect(self) -> PlatformSnapshot:
        """Consulta la sesión local como máximo una vez cada cinco minutos."""

        executable = shutil.which(self._executable)
        if executable is None and os.name == "nt" and self._executable == "copilot":
            root = os.environ.get("LOCALAPPDATA")
            if root:
                installed = Path(root) / "GitHubCopilotCLI" / "copilot.exe"
                if installed.is_absolute() and installed.is_file():
                    executable = str(installed)
        if monotonic() >= self._next_refresh:
            self._live = await query_chat_quota(executable) if executable else None
            self._next_refresh = monotonic() + 300
        remaining, reset = self._live or (None, None)
        used = read_monthly_usage(self._usage_file) if self._usage_file is not None else None
        if remaining is not None:
            message = "Cuota mensual de Chat"
        elif used is not None:
            message = f"Créditos consumidos este mes: {used:g}"
        elif self._usage_file is not None:
            message = "Informe del mes no válido"
        elif executable is None:
            message = "Falta Copilot CLI para leer la cuota"
        else:
            message = "Cuota no disponible: comprueba SDK y sesión CLI"
        return PlatformSnapshot(
            platform_id=self.platform_id,
            display_name="GitHub Copilot",
            status=AgentState.IDLE if executable or self._usage_file else AgentState.OFFLINE,
            status_message=message,
            monthly_remaining_pct=remaining,
            next_reset_at=reset,
        )
