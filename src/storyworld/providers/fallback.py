"""Chaînes de moteurs : si un moteur échoue (quota, panne, réseau), le suivant prend le relais.

L'application ne dépend ainsi d'aucun fournisseur unique : Gemini épuisé, les
cases passent par la diffusion FLUX ; le Space FLUX saturé, par Gemini SVG ;
le scénario sans Gemini, par Ollama local puis par le scénario de secours.
"""

from __future__ import annotations

import inspect
import logging
from typing import Any

from storyworld.providers import quota
from storyworld.providers.base import ImageProvider, ProviderError, TextProvider

logger = logging.getLogger(__name__)


class FallbackTextProvider:
    def __init__(self, providers: list[tuple[str, TextProvider]]):
        if not providers:
            raise ProviderError("Aucun moteur texte configuré")
        self.providers = providers
        self.last_engine: str | None = None

    @property
    def degraded(self) -> bool:
        """Vrai si le dernier appel n'a pas été servi par le moteur principal."""
        return self.last_engine not in (None, self.providers[0][0])

    def generate_json(self, prompt: str, schema: Any, *, timeout: float = 60.0) -> dict:
        errors = []
        for name, provider in self.providers:
            if quota.is_paused(name):
                errors.append(f"{name} : en pause (quota)")
                continue
            try:
                result = provider.generate_json(prompt, schema, timeout=timeout)
            except Exception as exc:  # noqa: BLE001 — on passe au moteur suivant
                logger.warning("Moteur texte %s indisponible : %s", name, exc)
                quota.penalize(name, exc)
                errors.append(f"{name} : {exc}")
                continue
            self.last_engine = name
            return result
        raise ProviderError("Tous les moteurs texte ont échoué. " + " | ".join(errors))


class FallbackImageProvider:
    def __init__(self, providers: list[tuple[str, ImageProvider]]):
        if not providers:
            raise ProviderError("Aucun moteur d'images configuré")
        self.providers = providers
        self.last_engine: str | None = None
        self.last_meta: dict[str, Any] = {}
        self.last_scores: list[int] = []

    def generate(
        self,
        prompt: str,
        *,
        size: tuple[int, int] = (1024, 1024),
        seed: int | None = None,
        reference: bytes | list[bytes] | None = None,
        diffusion_prompt: str | None = None,
    ) -> bytes:
        errors = []
        for name, provider in self.providers:
            if quota.is_paused(name):
                errors.append(f"{name} : en pause (quota)")
                continue
            if reference and getattr(provider, "references", True) is False:
                continue  # moteur texte → image seul : il ne doit pas dessiner sans les portraits
            text = (
                diffusion_prompt
                if diffusion_prompt and getattr(provider, "prompt_format", "") == "diffusion"
                else prompt
            )
            kwargs: dict[str, Any] = {"size": size, "seed": seed}
            if reference and accepts(provider, "reference"):
                kwargs["reference"] = reference
            try:
                image = provider.generate(text, **kwargs)
            except Exception as exc:  # noqa: BLE001 — on passe au moteur suivant
                logger.warning("Moteur d'images %s indisponible : %s", name, exc)
                quota.penalize(name, exc)
                errors.append(f"{name} : {exc}")
                continue
            self.last_engine = name
            self.last_meta = dict(getattr(provider, "last_meta", {}) or {})
            scores = getattr(provider, "last_scores", None)
            if scores:
                self.last_scores.extend(scores)
                scores.clear()
            return image
        raise ProviderError("Tous les moteurs d'images ont échoué. " + " | ".join(errors))


def accepts(provider: Any, parameter: str) -> bool:
    try:
        return parameter in inspect.signature(provider.generate).parameters
    except (TypeError, ValueError):
        return False
