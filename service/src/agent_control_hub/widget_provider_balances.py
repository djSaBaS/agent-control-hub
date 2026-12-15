"""Optional account queries for the desktop widget, outside the device protocol."""

import http.client
import json
import re
from contextlib import suppress
from dataclasses import dataclass

RUNWAY_KEY_ENV = "RUNWAYML_API_SECRET"
RUNWAY_HOST = "api.dev.runwayml.com"
RUNWAY_POLL_SECONDS = 300
RUNWAY_STALE_SECONDS = 360
MAX_BODY = 8192
PROVIDER_NAMES = {"cursor": "Cursor", "runway": "Runway API"}
PROVIDER_PANELS = {"cursor": "https://cursor.com/dashboard", "runway": "https://dev.runwayml.com/"}


@dataclass(frozen=True)
class RunwayBalance:
    credits: float | None = None
    status: str = "Sin lectura"


def fetch_runway_balance(secret: str) -> RunwayBalance:
    """GET only, fixed HTTPS host/path, no redirects and no response logging."""

    if not secret:
        return RunwayBalance(status="Falta la clave API en el entorno local")
    if len(secret) > 1024 or not re.fullmatch(r"[!-~]+", secret):
        return RunwayBalance(status="Comprueba la clave API local")
    connection = http.client.HTTPSConnection(RUNWAY_HOST, timeout=5)
    try:
        connection.request(
            "GET",
            "/v1/organization",
            headers={
                "Authorization": f"Bearer {secret}",
                "X-Runway-Version": "2024-11-06",
                "Accept": "application/json",
            },
        )
        response = connection.getresponse()
        if response.status in (401, 403):
            return RunwayBalance(status="Runway no autorizó la consulta")
        if response.status == 429:
            return RunwayBalance(status="Consulta temporalmente limitada")
        if response.status != 200:
            return RunwayBalance(status="Runway no devolvió el saldo")
        raw = response.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            return RunwayBalance(status="Respuesta demasiado grande")
        payload = json.loads(raw)
        credits = payload.get("creditBalance") if isinstance(payload, dict) else None
        if (
            isinstance(credits, (float, int))
            and not isinstance(credits, bool)
            and (0 <= credits <= 10**12)
        ):
            return RunwayBalance(float(credits), "Saldo API actualizado")
        return RunwayBalance(status="Runway no devolvió un saldo válido")
    except (OSError, ValueError, http.client.HTTPException, RecursionError):
        return RunwayBalance(status="No se pudo consultar Runway")
    finally:
        with suppress(OSError):
            connection.close()
