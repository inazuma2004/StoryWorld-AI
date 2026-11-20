"""Mémoire des quotas : un moteur épuisé est mis en pause au lieu d'être réessayé.

Sans elle, chaque case retentait un fournisseur qui venait de répondre « quota
épuisé » (temps perdu, journaux pollués). Limite par minute : courte pause ;
quota journalier : pause jusqu'à minuit UTC (remise à zéro de Cloudflare, Groq…).
"""

from __future__ import annotations

import threading
import time
from datetime import UTC, datetime, timedelta

_LOCK = threading.Lock()
_PAUSED: dict[str, tuple[float, str]] = {}

_PER_MINUTE = ("per minute", "tpm", "rpm", "tokens per min", "requests per min", "retry-after")
_DAILY = ("daily", "per day", "allocation", "quota", "402", "épuisé", "budget", "pollen")
SHORT_PAUSE = 120.0


def _next_midnight_utc() -> float:
    now = datetime.now(UTC)
    return (now + timedelta(days=1)).replace(hour=0, minute=0, second=5, microsecond=0).timestamp()


def penalize(name: str, exc: BaseException) -> None:
    """Met le moteur en pause si l'erreur ressemble à une limite d'usage."""
    text = str(exc).lower()
    if any(key in text for key in _PER_MINUTE):
        until = time.time() + SHORT_PAUSE
    elif any(key in text for key in _DAILY):
        until = _next_midnight_utc()
    elif "429" in text or "too many requests" in text:
        until = time.time() + SHORT_PAUSE
    else:
        return  # panne ponctuelle (réseau, 500) : on réessaiera au prochain appel
    with _LOCK:
        _PAUSED[name] = (until, str(exc)[:160])


def is_paused(name: str) -> bool:
    with _LOCK:
        entry = _PAUSED.get(name)
        if entry and entry[0] <= time.time():
            del _PAUSED[name]
            return False
        return entry is not None


def status() -> dict[str, dict]:
    """Moteurs en pause : jusqu'à quand (ISO, UTC) et pourquoi."""
    now = time.time()
    with _LOCK:
        return {
            name: {"until": datetime.fromtimestamp(until, UTC).isoformat(), "reason": reason}
            for name, (until, reason) in _PAUSED.items()
            if until > now
        }


def reset() -> None:
    with _LOCK:
        _PAUSED.clear()
