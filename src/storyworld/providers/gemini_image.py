"""Provider image Gemini (génération d'images via l'API Google)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from google import genai
from google.genai import types

from storyworld.providers.base import ProviderError
from storyworld.providers.rate_limit import available, call_with_quota

DEFAULT_MODEL = "gemini-3.1-flash-image"
DEFAULT_FALLBACKS = ("gemini-2.5-flash-image",)


def _aspect_ratio(size: tuple[int, int]) -> str:
    width, height = size
    ratio = width / height
    if ratio > 1.6:
        return "16:9"
    if ratio > 1.15:
        return "4:3"
    if ratio < 0.62:
        return "9:16"
    if ratio < 0.87:
        return "3:4"
    return "1:1"


class GeminiImageProvider:
    """Génère une illustration et renvoie ses octets PNG/JPEG.

    Gemini renvoie l'image dans un ``inline_data`` de la réponse. Le provider
    essaie le modèle principal puis les modèles de secours ; les erreurs de
    quota ou de disponibilité sont remontées en ``ProviderError``.
    """

    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_MODEL,
        fallback_models: Iterable[str] | None = None,
        timeout: float = 120.0,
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
        candidates: list[str] = []
        for model in [self.model, *self.fallback_models]:
            if model and model not in candidates:
                candidates.append(model)
        return available(candidates)

    def generate(
        self,
        prompt: str,
        *,
        size: tuple[int, int] = (1024, 1024),
        seed: int | None = None,
        reference: bytes | list[bytes] | None = None,
    ) -> bytes:
        del seed  # Gemini ne prend pas de seed explicite
        aspect_ratio = _aspect_ratio(size)
        errors: list[str] = []
        # Portrait de référence joint au prompt pour garder le personnage stable.
        references = [reference] if isinstance(reference, bytes) else list(reference or [])
        contents = (
            [prompt, *(types.Part.from_bytes(data=ref, mime_type="image/png") for ref in references)]
            if references
            else prompt
        )

        for model in self.models():
            try:
                response = call_with_quota(model, lambda m=model: self._client.models.generate_content(
                    model=m,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        response_modalities=["IMAGE"],
                        image_config=types.ImageConfig(aspect_ratio=aspect_ratio),
                    ),
                ), retries=self.quota_retries)
            except Exception as exc:  # noqa: BLE001 — tout échec passe au modèle suivant
                errors.append(f"{model} : {exc}")
                continue

            data = self._extract_image(response)
            if data:
                return data
            errors.append(f"{model} : aucune image dans la réponse")

        raise ProviderError(
            "Erreur Gemini image (aucun modèle disponible) : "
            + " | ".join(errors[-2:])
        )

    @staticmethod
    def _extract_image(response: Any) -> bytes | None:
        candidates = getattr(response, "candidates", None) or []
        for candidate in candidates:
            content = getattr(candidate, "content", None)
            for part in getattr(content, "parts", None) or []:
                inline = getattr(part, "inline_data", None)
                if inline is not None and getattr(inline, "data", None):
                    return inline.data
        return None
