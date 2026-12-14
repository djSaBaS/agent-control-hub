"""Adaptador inicial para detectar GitHub Copilot CLI."""

# Importa utilidades estándar para localizar ejecutables instalados.
import json
import shutil
from datetime import datetime
from pathlib import Path

# Importa el contrato común y los modelos normalizados del servicio.
from agent_control_hub.adapters.base import PlatformAdapter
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
    """Detecta Copilot CLI sin inventar sesiones ni consumo."""

    # Inicializa el nombre del ejecutable configurable para pruebas.
    def __init__(self, executable: str = "copilot", usage_file: Path | None = None) -> None:
        """Guarda el comando que debe localizarse en el sistema."""

        # Conserva el nombre o ruta facilitados por configuración.
        self._executable = executable
        self._usage_file = usage_file

    # Expone el identificador estable del adaptador.
    @property
    # Declara el tipo de retorno del identificador.
    def platform_id(self) -> str:
        """Devuelve el identificador interno de GitHub Copilot."""

        # Devuelve el nombre utilizado por configuración y protocolo.
        return "copilot"

    # Detecta la disponibilidad local sin solicitar credenciales.
    async def collect(self) -> PlatformSnapshot:
        """Devuelve disponibilidad básica de Copilot CLI."""

        # Busca el ejecutable en las rutas disponibles para el servicio.
        executable_path = shutil.which(self._executable)
        # Marca la plataforma como desconectada cuando no está instalada.
        if executable_path is None and self._usage_file is None:
            # Devuelve una instantánea mínima y explícita.
            return PlatformSnapshot(
                # Identifica el conector afectado.
                platform_id=self.platform_id,
                # Define el nombre visible en el dispositivo.
                display_name="GitHub Copilot",
                # Informa de que la CLI no está disponible localmente.
                status=AgentState.OFFLINE,
                status_message="Cuota no disponible; consulta Copilot en el IDE.",
            )
        # Solo publica créditos consumidos, nunca saldo ni porcentajes estimados.
        used = read_monthly_usage(self._usage_file) if self._usage_file is not None else None
        return PlatformSnapshot(
            # Identifica la plataforma normalizada.
            platform_id=self.platform_id,
            # Define el nombre visible para el usuario.
            display_name="GitHub Copilot",
            # Utiliza estado inactivo hasta implementar telemetría de sesiones.
            status=AgentState.IDLE,
            status_message=(
                f"Créditos consumidos este mes: {used:g}"
                if used is not None
                else "Informe del mes no válido"
                if self._usage_file is not None
                else "Cuota no disponible; consulta Copilot en el IDE."
            ),
            # No declara agentes activos sin una fuente oficial.
            active_agents=0,
        )
