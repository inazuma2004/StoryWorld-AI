"""Générateur d'images avec cache par hash du prompt."""

from __future__ import annotations

import hashlib
import inspect
import io
import json
from pathlib import Path

from PIL import Image

from storyworld.domain.models import CharacterDraft, PanelDraft, SceneDraft, Style
from storyworld.providers.base import ImageProvider, ProviderError
from storyworld.services.prompt_builder import (
    build_diffusion_portrait_prompt,
    build_diffusion_prompt,
    build_image_prompt,
    build_portrait_prompt,
)


class ImageGenerator:
    """Génère et met en cache les illustrations de cases.

    Le cache est clé par le hash SHA-256 du prompt (tronqué à 16 caractères),
    complété par la version de la case : régénérer une case (version + 1)
    contourne le cache et produit une nouvelle image.
    """

    def __init__(self, image_provider: ImageProvider, output_dir: Path):
        self.image_provider = image_provider
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.last_prompt = ""
        # Moteur et paramètres de la dernière image produite (None si servie par le cache).
        self.last_engine: str | None = None
        self.last_meta: dict = {}

    def generate_panel_image(
        self,
        scene: SceneDraft,
        character: CharacterDraft | list[CharacterDraft],
        style: Style,
        panel_index: int,
        panel: PanelDraft | None = None,
        mood: str = "",
        reference: Path | list[Path] | None = None,
        palette: list[str] | None = None,
        attempt: int = 0,
    ) -> Path:
        prompt = build_image_prompt(scene, character, style, panel_index, panel=panel, mood=mood)
        version = panel.version if panel is not None else 1
        refs = _existing(reference)
        diffusion = None
        if panel is not None:
            characters = character if isinstance(character, list) else [character]
            diffusion = build_diffusion_prompt(
                scene, characters, style, panel, mood, palette,
                with_reference=bool(refs) and _accepts(self.image_provider, "reference"),
            )
        seed = (panel.numero if panel is not None else panel_index) * 100 + version
        return self._render(prompt, version, refs, diffusion, seed, attempt=attempt)

    def generate_portrait(
        self,
        character: CharacterDraft,
        style: Style,
        palette: list[str] | None = None,
        attempt: int = 0,
    ) -> Path:
        return self._render(
            build_portrait_prompt(character, style), 1, [],
            build_diffusion_portrait_prompt(character, style, palette), 7, size=(768, 1024),
            attempt=attempt,
        )

    def _render(
        self,
        prompt: str,
        version: int,
        refs: list[Path],
        diffusion: str | None = None,
        seed: int | None = None,
        size: tuple[int, int] = (1024, 1024),
        attempt: int = 0,
    ) -> Path:
        # Les modèles de diffusion reçoivent leur prompt dédié (anglais, court).
        if diffusion and getattr(self.image_provider, "prompt_format", "") == "diffusion":
            prompt, diffusion = diffusion, None
        elif not _accepts(self.image_provider, "diffusion_prompt"):
            diffusion = None
        self.last_prompt = prompt if not diffusion else f"{prompt}\n\n[diffusion] {diffusion}"
        self.last_engine, self.last_meta = None, {}
        key = self.last_prompt if version <= 1 else f"{self.last_prompt}#v{version}"
        if attempt:  # nouvel essai demandé par le juge : autre graine, autre fichier
            key, seed = f"{key}#a{attempt}", (seed or version) + 7919 * attempt
        image_hash = hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
        output_path = self.output_dir / f"{image_hash}.png"

        meta_path = output_path.with_suffix(".json")
        if output_path.exists():
            # Image en cache : on retrouve le moteur qui l'a dessinée (badge de la case).
            if meta_path.exists():
                self.last_meta = json.loads(meta_path.read_text(encoding="utf-8"))
                self.last_engine = self.last_meta.get("engine")
            return output_path

        kwargs: dict = {"seed": seed if seed is not None else version}
        if size != (1024, 1024):
            kwargs["size"] = size
        # Portraits de référence transmis seulement aux providers qui les gèrent (BF-22).
        if refs and _accepts(self.image_provider, "reference"):
            kwargs["reference"] = [path.read_bytes() for path in refs]
        if diffusion:
            kwargs["diffusion_prompt"] = diffusion
        image_bytes = self.image_provider.generate(prompt, **kwargs)
        meta = dict(getattr(self.image_provider, "last_meta", {}) or {})
        self.last_meta = meta
        self.last_engine = (
            meta.get("model")
            or getattr(self.image_provider, "last_engine", None)
            or type(self.image_provider).__name__
        )
        try:
            with Image.open(io.BytesIO(image_bytes)) as image:
                normalized = image.convert("RGB")
                normalized.save(output_path, format="PNG")
        except Exception as exc:
            raise ProviderError(
                "Le provider d'images a renvoyé un contenu illisible"
            ) from exc
        meta_path.write_text(json.dumps({**meta, "engine": self.last_engine}), encoding="utf-8")
        return output_path


def _existing(reference: Path | list[Path] | None) -> list[Path]:
    refs = [reference] if isinstance(reference, Path) else list(reference or [])
    return [path for path in refs if path.exists()]


def _accepts(provider: ImageProvider, parameter: str) -> bool:
    try:
        return parameter in inspect.signature(provider.generate).parameters
    except (TypeError, ValueError):
        return False
