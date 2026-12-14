"""Opt-in local bridge; stores selected measurements, never the input payload."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile

from agent_control_hub.models import (
    AgentState,
    PlatformSnapshot,
    RateLimitsSnapshot,
    RateLimitWindowSnapshot,
    UsageBreakdown,
)
from agent_control_hub.widget_preferences import application_data

NAMES = {"claude": "Claude Code", "qwen-code": "Qwen Code", "hermes": "Hermes Agent"}
MAX_INPUT = 256 * 1024
MAX_SNAPSHOT = 8192
FRESHNESS = timedelta(minutes=3)
HERMES_CONTEXT = re.compile(r"(?m)^Current context:\s+([\d,]{1,14}) / ([\d,]{1,14})\s+\(")


def _mapping(value: object) -> dict[str, object]:
    return value if isinstance(value, dict) else {}


def _number(value: object, maximum: float) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= maximum:
        return float(value)
    return None


def _window(value: object, length: int, now: datetime) -> RateLimitWindowSnapshot | None:
    row = _mapping(value)
    used = _number(row.get("used_percentage"), 100)
    epoch = _number(row.get("resets_at"), 4_102_444_800)
    if used is None or epoch is None:
        return None
    reset = datetime.fromtimestamp(epoch, UTC)
    if reset <= now:
        return None
    return RateLimitWindowSnapshot(
        used_percent=used, remaining_percent=100 - used, resets_at=reset, window_minutes=length
    )


def parse(provider: str, raw: bytes, now: datetime) -> PlatformSnapshot | None:
    if provider not in NAMES or len(raw) > MAX_INPUT:
        return None
    context = None
    note = None
    limits = None
    if provider == "hermes":
        if match := HERMES_CONTEXT.search(raw.decode("utf-8", errors="replace")):
            try:
                used, size = (int(value.replace(",", "")) for value in match.groups())
                context = 100 * used / size if 0 <= used <= size and size else None
            except ValueError:
                pass
    else:
        try:
            data = _mapping(json.loads(raw))
        except (ValueError, RecursionError):
            return None
        context = _number(_mapping(data.get("context_window")).get("used_percentage"), 100)
        if provider == "claude":
            rate = _mapping(data.get("rate_limits"))
            primary = _window(rate.get("five_hour"), 300, now)
            secondary = _window(rate.get("seven_day"), 10080, now)
            if primary or secondary:
                limits = RateLimitsSnapshot(
                    limit_id="claude",
                    source="claude-code-statusline",
                    updated_at=now,
                    primary=primary,
                    secondary=secondary,
                )
            cost = _number(_mapping(data.get("cost")).get("total_cost_usd"), 1_000_000)
            if cost is not None:
                note = f"Coste equivalente de la sesión: {cost:.4f} USD (no es un cargo)"
        else:
            window = _mapping(data.get("context_window"))
            input_tokens = _number(window.get("total_input_tokens"), 10**12)
            output_tokens = _number(window.get("total_output_tokens"), 10**12)
            if input_tokens is not None and output_tokens is not None:
                note = f"Tokens de la sesión: {int(input_tokens + output_tokens):,}"
    return PlatformSnapshot(
        platform_id=provider,
        display_name=NAMES[provider],
        status=AgentState.IDLE,
        rate_limits=limits,
        status_message=note,
        usage=UsageBreakdown(
            context_used_percent_estimated=context,
            context_estimation_method="reported",
        )
        if context is not None
        else None,
    )


def _path(provider: str) -> Path:
    return application_data() / "widget-metrics" / f"{provider}.json"


def publish(provider: str, raw: bytes, now: datetime) -> bool:
    row = parse(provider, raw, now)
    if row is None:
        return False
    path = _path(provider)
    temp = None
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as out:
            temp = Path(out.name)
            json.dump({"observed": now.isoformat(), "metrics": row.model_dump(mode="json")}, out)
        os.replace(temp, path)
        return True
    except OSError:
        return False
    finally:
        if temp is not None:
            with suppress(OSError):
                temp.unlink(missing_ok=True)


def read_statuslines(now: datetime) -> tuple[PlatformSnapshot, ...]:
    rows = []
    for provider in NAMES:
        try:
            with _path(provider).open("rb") as stream:
                raw = stream.read(MAX_SNAPSHOT + 1)
            if len(raw) > MAX_SNAPSHOT:
                continue
            data = _mapping(json.loads(raw))
            observed = data.get("observed")
            if not isinstance(observed, str):
                continue
            age = now - datetime.fromisoformat(observed)
            if not timedelta() <= age <= FRESHNESS:
                continue
            row = PlatformSnapshot.model_validate(data.get("metrics"))
            if row.platform_id == provider:
                # A freshly read cache can still contain a window that already reset.
                if (limits := row.rate_limits) is not None:
                    for window in ("primary", "secondary"):
                        value = getattr(limits, window)
                        if value is not None and value.resets_at <= now:
                            setattr(limits, window, None)
                rows.append(row)
        except (OSError, ValueError, TypeError, RecursionError):
            continue
    return tuple(rows)


def run() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", choices=NAMES)
    provider = parser.parse_args().provider
    published = publish(provider, sys.stdin.buffer.read(MAX_INPUT + 1), datetime.now(UTC))
    # The invoking CLI treats stdout as visible status text.
    print("Agent Control Hub" if published else "Agent Control Hub · sin datos")


if __name__ == "__main__":
    run()
