"""Provider image « flux » : modèles de diffusion FLUX.1 sur Hugging Face Spaces.

Deux modèles de diffusion latente (Black Forest Labs), appelés sur les GPU
partagés (ZeroGPU) des Spaces officiels via l'API REST de Gradio :

- **FLUX.1 [schnell]** (texte → image, 4 étapes de débruitage) : portraits de
  référence et cases sans personnage connu ;
- **FLUX.1 Kontext [dev]** (image + texte → image) : chaque case est générée en
  partant du portrait de référence des personnages présents. Le modèle encode
  ce portrait dans l'espace latent de son VAE et le débruite vers la nouvelle
  scène : c'est ce conditionnement par l'image qui garde le même personnage
  d'une case à l'autre.

Le token Hugging Face augmente le quota GPU quotidien ; sans token, les Spaces
restent accessibles avec un quota plus faible.
"""

from __future__ import annotations

import datetime
import io
import json
from typing import Any

import httpx
from PIL import Image

from storyworld.providers.base import ProviderError

SCHNELL_SPACE = "https://black-forest-labs-flux-1-schnell.hf.space"
KONTEXT_SPACE = "https://black-forest-labs-flux-1-kontext-dev.hf.space"

# Jour où le quota GPU du token a été épuisé : partagé entre les requêtes de l'API.
_token_exhausted_on: datetime.date | None = None


class FluxSpaceImageProvider:
    """Diffusion FLUX.1 via les Spaces Hugging Face (texte→image et image→image)."""

    # L'ImageGenerator envoie à ce provider le prompt court en anglais
    # (``build_diffusion_prompt``), adapté à l'encodeur de texte T5 de FLUX.
    prompt_format = "diffusion"

    def __init__(
        self,
        token: str | None = None,
        schnell_steps: int = 4,
        kontext_steps: int = 16,
        kontext_guidance: float = 2.5,
        timeout: float = 240.0,
        client: httpx.Client | None = None,
    ):
        self.token = token
        # Passe à False quand le quota GPU du compte est épuisé : on continue
        # alors en anonyme, dont le quota (par adresse IP) est distinct.
        self.use_token = bool(token) and _token_exhausted_on != datetime.date.today()
        self.schnell_steps = schnell_steps
        self.kontext_steps = kontext_steps
        self.kontext_guidance = kontext_guidance
        self.timeout = timeout
        self._client = client or httpx.Client(timeout=timeout, follow_redirects=True)
        # Paramètres de la dernière génération (modèle, étapes, graine), journalisés.
        self.last_meta: dict[str, Any] = {}

    # -- API publique -----------------------------------------------------------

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
            try:
                return self._kontext(prompt, refs, seed)
            except ProviderError as exc:
                # Quota Kontext épuisé ou Space indisponible : texte → image seul,
                # la fiche du personnage dans le prompt garde une cohérence partielle.
                self.last_meta = {"kontext_error": str(exc)[:200]}
        return self._schnell(prompt, size, seed)

    # -- Modèles ----------------------------------------------------------------

    def _schnell(self, prompt: str, size: tuple[int, int], seed: int) -> bytes:
        width, height = size
        data = [prompt, seed, False, width, height, self.schnell_steps]
        image = self._with_quota_fallback(lambda: self._run(SCHNELL_SPACE, "infer", data))
        self.last_meta = {
            **self.last_meta,
            "model": "FLUX.1-schnell",
            "mode": "texte→image",
            "steps": self.schnell_steps,
            "seed": seed,
        }
        return image

    def _kontext(self, prompt: str, refs: list[bytes], seed: int) -> bytes:
        reference = compose_references(refs)

        def call() -> bytes:
            uploaded = self._upload(KONTEXT_SPACE, reference)
            data = [
                {"path": uploaded, "meta": {"_type": "gradio.FileData"}},
                prompt,
                seed,
                False,
                self.kontext_guidance,
                self.kontext_steps,
            ]
            return self._run(KONTEXT_SPACE, "infer", data)

        image = self._with_quota_fallback(call)
        self.last_meta = {
            "model": "FLUX.1-Kontext-dev",
            "mode": "image→image (portrait de référence)",
            "steps": self.kontext_steps,
            "guidance": self.kontext_guidance,
            "seed": seed,
            "references": len(refs),
            "compte": "token" if self.use_token else "anonyme",
        }
        return image

    # -- Protocole Gradio ---------------------------------------------------------

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"} if self.use_token else {}

    def _with_quota_fallback(self, call):
        try:
            return call()
        except ProviderError:
            if not self.use_token:
                raise
            global _token_exhausted_on
            _token_exhausted_on = datetime.date.today()
            self.use_token = False
            return call()

    def _upload(self, base: str, png: bytes) -> str:
        try:
            response = self._client.post(
                f"{base}/gradio_api/upload",
                headers=self._headers(),
                files={"files": ("reference.png", png, "image/png")},
            )
            response.raise_for_status()
            return response.json()[0]
        except (httpx.HTTPError, ValueError, IndexError, KeyError) as exc:
            raise ProviderError(f"Envoi du portrait de référence impossible : {exc}") from exc

    def _run(self, base: str, endpoint: str, data: list) -> bytes:
        try:
            response = self._client.post(
                f"{base}/gradio_api/call/{endpoint}", headers=self._headers(), json={"data": data}
            )
            response.raise_for_status()
            event_id = response.json()["event_id"]
            stream = self._client.get(
                f"{base}/gradio_api/call/{endpoint}/{event_id}", headers=self._headers()
            )
            stream.raise_for_status()
        except httpx.TimeoutException as exc:
            raise ProviderError(f"Timeout du Space FLUX : {exc}") from exc
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            raise ProviderError(f"Space FLUX indisponible : {exc}") from exc

        url = parse_result_url(stream.text)
        try:
            image = self._client.get(url, headers=self._headers())
            image.raise_for_status()
        except httpx.HTTPError as exc:
            raise ProviderError(f"Téléchargement de l'image FLUX impossible : {exc}") from exc
        return image.content


def parse_result_url(sse: str) -> str:
    """Extrait l'URL de l'image du flux SSE Gradio, ou lève l'erreur du Space."""
    event = None
    for line in sse.splitlines():
        if line.startswith("event:"):
            event = line.removeprefix("event:").strip()
        elif line.startswith("data:") and event in ("complete", "error"):
            payload = line.removeprefix("data:").strip()
            if event == "error":
                message = payload
                try:
                    parsed = json.loads(payload)
                    if isinstance(parsed, dict):
                        message = parsed.get("error") or parsed.get("message") or payload
                except ValueError:
                    pass
                if message in ("", "null"):
                    # Gradio masque le détail : c'est presque toujours le quota ZeroGPU.
                    message = "quota GPU gratuit (ZeroGPU) épuisé ou Space indisponible"
                raise ProviderError(f"Space FLUX : {message}")
            try:
                first = json.loads(payload)[0]
                return first["url"]
            except (ValueError, IndexError, KeyError, TypeError) as exc:
                raise ProviderError("Réponse du Space FLUX illisible") from exc
    raise ProviderError("Le Space FLUX n'a renvoyé aucune image")


def compose_references(refs: list[bytes], side: int = 1024) -> bytes:
    """Place un ou deux portraits côte à côte sur un fond blanc carré.

    FLUX Kontext n'accepte qu'une image d'entrée : quand deux personnages sont
    dans la case, leurs portraits forment une seule planche de référence.
    """
    images = [Image.open(io.BytesIO(raw)).convert("RGB") for raw in refs[:2]]
    canvas = Image.new("RGB", (side, side), "white")
    slot = side // len(images)
    for index, image in enumerate(images):
        image.thumbnail((slot, side))
        x = index * slot + (slot - image.width) // 2
        canvas.paste(image, (x, (side - image.height) // 2))
    out = io.BytesIO()
    canvas.save(out, format="PNG")
    return out.getvalue()
