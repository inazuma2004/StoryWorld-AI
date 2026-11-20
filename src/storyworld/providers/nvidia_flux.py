"""Provider image NVIDIA NIM (FLUX.1 dev) : portraits et cases sans personnage.

L'API d'essai n'accepte pas d'image d'entrée arbitraire (Kontext y est limité à des
exemples) : ce moteur refuse donc les cases qui ont des portraits de référence,
pour que la chaîne passe à un moteur qui les respecte.
"""

from __future__ import annotations

import base64
from typing import Any

import httpx

from storyworld.providers.base import ProviderError

API = "https://ai.api.nvidia.com/v1/genai/black-forest-labs/{model}"
SIZES = (768, 832, 896, 960, 1024, 1088, 1152, 1216, 1280, 1344)


def _nearest(value: int) -> int:
    return min(SIZES, key=lambda size: abs(size - value))


class NvidiaFluxImageProvider:
    prompt_format = "diffusion"
    references = False  # la chaîne le saute sans bruit quand la case a des portraits

    def __init__(
        self,
        api_key: str,
        model: str = "flux.1-dev",
        steps: int = 24,
        timeout: float = 120.0,
        client: httpx.Client | None = None,
    ):
        self.api_key = api_key
        self.model = model
        self.steps = steps
        self._client = client or httpx.Client(timeout=timeout)
        self.last_meta: dict[str, Any] = {}

    def generate(
        self,
        prompt: str,
        *,
        size: tuple[int, int] = (1024, 1024),
        seed: int | None = None,
        reference: bytes | list[bytes] | None = None,
    ) -> bytes:
        if reference:
            raise ProviderError("NVIDIA FLUX : texte → image seulement (pas de portrait de référence)")
        width, height = _nearest(size[0]), _nearest(size[1])
        try:
            response = self._client.post(
                API.format(model=self.model),
                headers={"Authorization": f"Bearer {self.api_key}", "Accept": "application/json"},
                # Pas de « seed » : l'API le refuse (422).
                json={"prompt": prompt[:4000], "width": width, "height": height, "steps": self.steps},
            )
        except httpx.TimeoutException as exc:
            raise ProviderError(f"Timeout NVIDIA FLUX : {exc}") from exc
        except httpx.RequestError as exc:
            raise ProviderError(f"Erreur réseau NVIDIA : {exc}") from exc
        if response.status_code != 200:
            raise ProviderError(f"NVIDIA FLUX HTTP {response.status_code} : {response.text[:200]}")
        try:
            artifact = response.json()["artifacts"][0]
        except (ValueError, KeyError, IndexError) as exc:
            raise ProviderError("Réponse NVIDIA illisible") from exc
        if artifact.get("finishReason") not in (None, "SUCCESS"):
            raise ProviderError(f"NVIDIA FLUX : image refusée ({artifact.get('finishReason')})")
        self.last_meta = {
            "model": "FLUX.1-dev" if self.model == "flux.1-dev" else self.model,
            "mode": "texte→image", "steps": self.steps, "hote": "NVIDIA NIM",
        }
        return base64.b64decode(artifact["base64"])
