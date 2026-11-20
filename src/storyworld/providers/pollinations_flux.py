"""Provider image Pollinations (FLUX.2 klein) : cases dessinées à partir des portraits.

Les portraits de référence sont envoyés une fois sur media.pollinations.ai (adresse
publique, mise en cache par empreinte), puis passés au modèle en ``image=`` (plusieurs
personnages séparés par des virgules). Facturé en « pollen » sur le compte du jeton.
"""

from __future__ import annotations

import hashlib
import threading
import urllib.parse
from typing import Any

import httpx

from storyworld.providers.base import ProviderError

GENERATE = "https://gen.pollinations.ai/image/{prompt}"
UPLOAD = "https://media.pollinations.ai/upload"

_UPLOADS: dict[str, str] = {}
_LOCK = threading.Lock()


class PollinationsFluxImageProvider:
    prompt_format = "diffusion"

    def __init__(
        self,
        token: str,
        model: str = "klein",
        timeout: float = 180.0,
        client: httpx.Client | None = None,
    ):
        self.token = token
        self.model = model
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
        params: dict[str, Any] = {
            "model": self.model, "width": size[0], "height": size[1],
            "seed": int(seed or 0), "nologo": "true",
        }
        if refs:
            params["image"] = ",".join(self._upload(raw) for raw in refs[:4])
        try:
            response = self._client.get(
                GENERATE.format(prompt=urllib.parse.quote(prompt[:1800])),
                params=params, headers=self._auth(),
            )
        except httpx.TimeoutException as exc:
            raise ProviderError(f"Timeout Pollinations : {exc}") from exc
        except httpx.RequestError as exc:
            raise ProviderError(f"Erreur réseau Pollinations : {exc}") from exc
        if response.status_code != 200 or not response.headers.get(
            "content-type", ""
        ).startswith("image"):
            raise ProviderError(f"Pollinations HTTP {response.status_code} : {response.text[:200]}")
        self.last_meta = {
            "model": "FLUX.2-klein" if self.model == "klein" else self.model,
            "mode": "image→image (portraits de référence)" if refs else "texte→image",
            "references": len(refs), "seed": params["seed"], "hote": "Pollinations",
        }
        return response.content

    def _auth(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}

    def _upload(self, raw: bytes) -> str:
        """Adresse publique du portrait, envoyé une seule fois (cache par empreinte)."""
        digest = hashlib.sha256(raw).hexdigest()
        with _LOCK:
            if digest in _UPLOADS:
                return _UPLOADS[digest]
        try:
            response = self._client.post(
                UPLOAD, headers=self._auth(), files={"file": (f"{digest[:12]}.png", raw, "image/png")}
            )
            response.raise_for_status()
            url = response.json()["url"]
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            raise ProviderError(f"Envoi du portrait sur Pollinations impossible : {exc}") from exc
        with _LOCK:
            _UPLOADS[digest] = url
        return url
