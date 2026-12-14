"""Consulta mensual de Chat mediante el SDK oficial opcional de GitHub Copilot."""

import asyncio
import os
from contextlib import suppress
from datetime import datetime
from importlib import import_module
from pathlib import Path

# Solo reutiliza la sesión que el usuario abrió en la CLI. No usar posibles
# tokens de un repositorio, otra cuenta o un pipeline heredados del entorno.
_TOKEN_ENV = {
    "COPILOT_GITHUB_TOKEN",
    "COPILOT_SDK_AUTH_TOKEN",
    "GH_TOKEN",
    "GITHUB_TOKEN",
    "GH_ENTERPRISE_TOKEN",
    "GITHUB_ENTERPRISE_TOKEN",
}


def normalize_chat_quota(
    remaining: object, entitlement: object, unlimited: object, reset: object
) -> tuple[int, datetime | None] | None:
    """Valida la cuota de Chat sin confundirla con créditos o completados."""

    if (
        unlimited is not False
        or type(entitlement) is not int
        or entitlement <= 0
        or not isinstance(remaining, (int, float))
        or isinstance(remaining, bool)
        or not 0 <= remaining <= 100
    ):
        return None
    timestamp = None
    if isinstance(reset, str):
        with suppress(ValueError):
            parsed = datetime.fromisoformat(reset)
            # Una fecha sin zona no acredita una hora local de recuperación.
            if parsed.tzinfo is not None:
                timestamp = parsed
    pct = max(1, int(remaining)) if remaining > 0 else 0
    return pct, timestamp


async def query_chat_quota(executable: str) -> tuple[int, datetime | None] | None:
    """Llama solo a account.getQuota por stdio, sin crear una sesión de agente."""

    path = Path(executable)
    if not path.is_absolute() or (os.name == "nt" and path.suffix.casefold() != ".exe"):
        return None
    try:
        # El SDK es opcional; la ruta explícita impide descargar una CLI implícita.
        sdk = import_module("copilot")
        rpc = import_module("copilot.rpc")
        # SDK 2.x usa protocolo 4. El modo coding-agent conserva el inicio
        # de sesión de la CLI, pero aquí nunca se crea una sesión de agente.
        runtime = sdk.RuntimeConnection.for_spawned_stdio(
            path=executable,
            env={k: v for k, v in os.environ.items() if k.upper() not in _TOKEN_ENV},
        )
        client = sdk.CopilotClient(
            mode="coding-agent",
            runtime=runtime,
            github={"use_logged_in_user": True},
            observability={"log_level": "error"},
        )
        try:
            async with asyncio.timeout(12):
                await client.start()
                response = await client.rpc.account.get_quota(rpc.AccountGetQuotaRequest())
                chat = response.quota_snapshots.get("chat")
                if chat is None:
                    return None
                return normalize_chat_quota(
                    chat.remaining_percentage,
                    chat.entitlement_requests,
                    chat.is_unlimited_entitlement,
                    chat.reset_date,
                )
        finally:
            # Solo se termina el proceso que abrió este conector, nunca el IDE
            # ni una CLI interactiva del usuario.
            with suppress(Exception):
                await asyncio.wait_for(client.force_stop(), timeout=5)
    except Exception:
        # No publicar trazas del SDK que puedan incluir detalles de la cuenta.
        return None
