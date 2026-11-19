"""Provider image « cloudflare » : diffusion FLUX sur Cloudflare Workers AI.

- **FLUX.1 [schnell]** (texte → image) pour les portraits de référence ;
- **FLUX.2 [klein]** (texte + jusqu'à 4 images de référence → image) pour les
  cases : chaque portrait des personnages présents est envoyé comme image de
  référence séparée, ce qui garde les personnages identiques d'une case à l'autre.

Le niveau gratuit de Workers AI donne 10 000 « neurons » par jour (≈ 80 cases
FLUX.2 klein ou ≈ 150 portraits schnell), remis à zéro à 00:00 UTC. Il faut un
identifiant de compte et un jeton API avec la permission « Workers AI ».
"""

from __future__ import annotations

import base64
import io
from typing import Any

import httpx
from PIL import Image

from storyworld.providers.base import ProviderError

API = "https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}"
SCHNELL = "@cf/black-forest-labs/flux-1-schnell"
KLEIN = "@cf/black-forest-labs/flux-2-klein-4b"


class CloudflareFluxImageProvider:
    prompt_format = "diffusion"

    def __init__(
        self,
        account_id: str,
        api_token: str,
        schnell_steps: int = 8,
        klein_model: str = KLEIN,
        timeout: float = 120.0,
        client: httpx.Client | None = None,
    ):
        self.account_id = account_id
        self.api_token = api_token
        self.schnell_steps = max(1, min(schnell_steps, 8))
        self.klein_model = klein_model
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
        refs = [reference] if isinstance(reference, bytes) else list(reference or [])
        seed = int(seed or 0)
        if refs:
            return self._klein(prompt, refs[:4], size, seed)
        return self._schnell(prompt, seed)

    def _schnell(self, prompt: str, seed: int) -> bytes:
        image = self._post(
            # Le schéma Workers AI de schnell refuse « seed » (HTTP 400, testé en réel).
            SCHNELL, json={"prompt": prompt[:2048], "steps": self.schnell_steps}
        )
        self.last_meta = {
            "model": "FLUX.1-schnell", "mode": "texte→image", "steps": self.schnell_steps,
            "hote": "Cloudflare Workers AI",
        }
        return image

    def _klein(self, prompt: str, refs: list[bytes], size: tuple[int, int], seed: int) -> bytes:
        width, height = size
        form = {"prompt": prompt, "width": str(width), "height": str(height), "seed": str(seed)}
        # Réduit sous 512 px, le visage d'un portrait en pied ne fait que ~60 px : on
        # joint aussi un gros plan du visage (4 références au plus).
        if len(refs) <= 2:
            refs = [*refs, *(head_crop(ref) for ref in refs)]
        # Workers AI exige des images de référence inférieures à 512×512.
        files = {f"input_image_{i}": (f"ref{i}.png", shrink(ref), "image/png") for i, ref in enumerate(refs)}
        image = self._post(self.klein_model, data=form, files=files)
        self.last_meta = {
            "model": "FLUX.2-klein", "mode": "image→image (portraits de référence)",
            "references": len(refs), "seed": seed, "hote": "Cloudflare Workers AI",
        }
        return image

    def _post(self, model: str, **kwargs) -> bytes:
        url = API.format(account=self.account_id, model=model)
        try:
            response = self._client.post(
                url, headers={"Authorization": f"Bearer {self.api_token}"}, **kwargs
            )
        except httpx.TimeoutException as exc:
            raise ProviderError(f"Timeout Cloudflare Workers AI : {exc}") from exc
        except httpx.RequestError as exc:
            raise ProviderError(f"Erreur réseau Cloudflare : {exc}") from exc
        if response.status_code != 200:
            raise ProviderError(
                f"Cloudflare Workers AI HTTP {response.status_code} : {response.text[:200]}"
            )
        try:
            payload = response.json()
            encoded = (payload.get("result") or payload)["image"]
            return base64.b64decode(encoded)
        except (ValueError, KeyError, TypeError) as exc:
            raise ProviderError("Réponse Cloudflare illisible") from exc


def shrink(raw: bytes, limit: int = 511) -> bytes:
    """Réduit une image de référence sous la taille maximale acceptée (PNG)."""
    image = Image.open(io.BytesIO(raw)).convert("RGB")
    image.thumbnail((limit, limit))
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def head_crop(raw: bytes) -> bytes:
    """Haut du portrait en pied (tête et épaules), centré horizontalement."""
    image = Image.open(io.BytesIO(raw)).convert("RGB")
    width, height = image.size
    box = (int(width * 0.2), 0, int(width * 0.8), int(height * 0.38))
    out = io.BytesIO()
    image.crop(box).save(out, format="PNG")
    return out.getvalue()
