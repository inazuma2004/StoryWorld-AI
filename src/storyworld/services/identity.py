"""Contrôle d'identité par embeddings DINOv2 : le personnage de la case est-il celui du portrait ?

Le personnage est détouré sur son portrait (fond uni), puis comparé à des fenêtres
glissantes de la case ; la ressemblance d'un personnage est la meilleure similarité
cosinus, celle de la case la plus faible des personnages présents. Calibré sur 46
paires « même personnage » / 192 paires « autre BD » : AUC 0,878 ; plancher 0,55
(96 % des bonnes cases acceptées, 59 % des mauvaises rejetées ; voir EVALUATION.md).
"""

from __future__ import annotations

import io
import logging
import threading
from pathlib import Path

import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)

_LOCK = threading.Lock()
_MODEL: dict = {}


def _model():
    """DINOv2 ViT-S/14 chargé une fois (cache torch.hub après le premier téléchargement)."""
    with _LOCK:
        if "net" not in _MODEL:
            import torch
            from torchvision import transforms

            net = torch.hub.load(
                "facebookresearch/dinov2", "dinov2_vits14", trust_repo=True, skip_validation=True
            ).eval()
            _MODEL["net"] = net
            _MODEL["prep"] = transforms.Compose([
                transforms.Resize((224, 224)),
                transforms.ToTensor(),
                transforms.Normalize((0.485, 0.456, 0.406), (0.229, 0.224, 0.225)),
            ])
        return _MODEL["net"], _MODEL["prep"]


def _embed(images: list[Image.Image]) -> np.ndarray:
    import torch

    net, prep = _model()
    batch = torch.stack([prep(image.convert("RGB")) for image in images])
    with torch.no_grad():
        features = net(batch)
    return torch.nn.functional.normalize(features, dim=1).numpy()


def subject(image: Image.Image) -> Image.Image:
    """Détoure le personnage du portrait : pixels éloignés de la couleur du fond."""
    pixels = np.asarray(image.convert("RGB")).astype(int)
    border = np.concatenate([pixels[:8].reshape(-1, 3), pixels[-8:].reshape(-1, 3)])
    mask = np.abs(pixels - np.median(border, axis=0)).sum(axis=2) > 40
    ys, xs = np.where(mask)
    if len(xs) < 50:
        return image
    return image.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))


def windows(image: Image.Image) -> list[Image.Image]:
    """Fenêtres de trois tailles (format portrait) balayant la case."""
    width, height = image.size
    crops = []
    for fraction in (0.4, 0.6, 0.85):
        cw, ch = int(width * fraction * 0.75), int(height * fraction)
        step_x, step_y = max(1, (width - cw) // 3), max(1, (height - ch) // 3)
        for y in range(0, height - ch + 1, step_y):
            for x in range(0, width - cw + 1, step_x):
                crops.append(image.crop((x, y, x + cw, y + ch)))
    return crops


def similarity(panel_png: bytes, portraits: list[Path]) -> float | None:
    """Plus faible ressemblance (cosinus) des personnages ; None si non mesurable."""
    if not portraits:
        return None
    try:
        panel = _embed(windows(Image.open(io.BytesIO(panel_png)).convert("RGB")))
        refs = _embed([subject(Image.open(path)) for path in portraits])
    except Exception as exc:  # noqa: BLE001 — modèle absent ou hors ligne : contrôle ignoré
        logger.warning("Contrôle DINOv2 indisponible : %s", exc)
        return None
    return round(float((panel @ refs.T).max(axis=0).min()), 3)


def build_identity(settings):
    """Contrôle actif hors mode mock (les tests ne chargent jamais le modèle)."""
    if not settings.identity_check or settings.image_provider == "mock":
        return None
    return similarity
