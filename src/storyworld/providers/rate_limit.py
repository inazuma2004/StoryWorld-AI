"""Régulation des appels Gemini sous le quota gratuit (15 requêtes / minute / modèle).

Tous les providers Gemini (texte, SVG, image) partagent le même compteur par
modèle : le scénario, la relecture, les dessins et leurs critiques ne peuvent
donc pas, ensemble, dépasser le quota, même quand deux cases s'impriment en
parallèle. Une erreur 429 / 503 qui passe malgré tout est relancée après le
délai demandé par l'API.
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable

# 60 s / 14 requêtes : marge sous la limite de 15 par minute.
MIN_INTERVAL_S = 60 / 14
MAX_WAIT_S = 45.0

_lock = threading.Lock()
_next_slot: dict[str, float] = {}
# Modèles dont le quota JOURNALIER est épuisé : ignorés jusqu'au redémarrage.
_exhausted: set[str] = set()


class DailyQuotaExceeded(Exception):
    """Quota journalier gratuit épuisé pour un modèle : inutile d'attendre."""


def is_daily_quota(exc: Exception) -> bool:
    text = str(exc)
    return ("429" in text or "RESOURCE_EXHAUSTED" in text) and (
        "per day" in text or "PerDay" in text
    )


def available(models: list[str]) -> list[str]:
    """Modèles encore utilisables aujourd'hui, dans l'ordre (tous si aucun ne l'est)."""
    usable = [model for model in models if model not in _exhausted]
    return usable or list(models)


def throttle(model: str, interval: float = MIN_INTERVAL_S) -> None:
    """Réserve le prochain créneau libre pour ``model`` et attend jusque-là."""
    with _lock:
        now = time.monotonic()
        slot = max(now, _next_slot.get(model, 0.0))
        _next_slot[model] = slot + interval
    delay = slot - time.monotonic()
    if delay > 0:
        time.sleep(delay)


def retry_delay(exc: Exception) -> float | None:
    """Délai de relance pour une erreur passagère (429 / 503), sinon ``None``."""
    text = str(exc)
    if is_daily_quota(exc):
        return None
    if not any(code in text for code in ("429", "503", "RESOURCE_EXHAUSTED", "UNAVAILABLE")):
        return None
    match = re.search(r"retry in ([\d.]+)s|retryDelay'?\"?:\s*'?\"?(\d+)", text)
    seconds = float(next(group for group in match.groups() if group)) if match else 8.0
    return min(seconds + 1.0, MAX_WAIT_S)


def call_with_quota[T](model: str, call: Callable[[], T], retries: int = 3) -> T:
    """Appelle ``call`` sous régulation, avec relance sur quota ou surcharge."""
    for attempt in range(retries + 1):
        throttle(model)
        try:
            return call()
        except Exception as exc:
            if is_daily_quota(exc):
                _exhausted.add(model)
                raise DailyQuotaExceeded(f"{model} : quota journalier épuisé") from exc
            wait = retry_delay(exc)
            if wait is None or attempt == retries:
                raise
            time.sleep(wait)
    raise AssertionError("unreachable")
