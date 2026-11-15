"""Provider texte Gemini (Google Generative AI)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any, TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel

from storyworld.providers.base import ProviderError
from storyworld.providers.rate_limit import available, call_with_quota
from storyworld.services.json_repair import parse_json_object, repair_json_object

T = TypeVar("T", bound=BaseModel)

DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_FALLBACKS = ("gemini-3.1-flash-lite", "gemini-flash-lite-latest")


class GeminiTextProvider:
    """Génère un objet JSON structuré via l'API Gemini.

    Le schéma Pydantic est transmis en sortie structurée (``response_schema``)
    et le modèle est configurable. Si un modèle est indisponible (503, quota,
    timeout), le provider essaie les modèles de secours avant d'échouer.
    """

    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_MODEL,
        fallback_models: Iterable[str] | None = None,
        timeout: float = 60.0,
        quota_retries: int = 3,
        client: Any = None,
    ):
        self.api_key = api_key
        self.model = model
        self.quota_retries = quota_retries
        self.fallback_models = list(
            DEFAULT_FALLBACKS if fallback_models is None else fallback_models
        )
        self.timeout = timeout
        self._client = client or genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=int(timeout * 1000),
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )

    def models(self) -> list[str]:
        """Liste ordonnée et dédupliquée des modèles à essayer."""
        candidates: list[str] = []
        for model in [self.model, *self.fallback_models]:
            if model and model not in candidates:
                candidates.append(model)
        return available(candidates)

    def generate_json(
        self, prompt: str, schema: type[T], *, timeout: float | None = None
    ) -> dict:
        del timeout  # le délai est fixé à la construction du client
        errors: list[str] = []

        for model in self.models():
            try:
                response = call_with_quota(model, lambda m=model: self._client.models.generate_content(
                    model=m,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=schema,
                        max_output_tokens=8192,
                    ),
                ), retries=self.quota_retries)
                text = response.text or ""
            except Exception as exc:  # noqa: BLE001 — tout échec passe au modèle suivant
                errors.append(f"{model} : {exc}")
                continue

            try:
                return parse_json_object(text)
            except ValueError:
                pass

            repaired = repair_json_object(text)
            if repaired is not None:
                return repaired

            errors.append(f"{model} : réponse non JSON")

        raise ProviderError(
            "Erreur Gemini (aucun modèle disponible) : " + " | ".join(errors[-3:])
        )
