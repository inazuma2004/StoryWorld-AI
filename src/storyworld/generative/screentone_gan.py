"""DCGAN de trames : génère les textures d'impression BD (points, hachures, pointillé).

Les trames (« screentones ») sont les motifs imprimés qui donnent leur grain aux
planches de BD. Le jeu d'entraînement contient des tuiles 32×32 en niveaux de
gris produites par des règles d'imprimerie : trame de points à densité variable,
hachures, hachures croisées, lignes ondulées. Le DCGAN (Radford et
al., 2015) apprend leur distribution puis en génère de nouvelles, qui mélangent
ces familles.

Dans l'application, chaque BD reçoit un vecteur de bruit z (graine ``trame_seed``) :
la tuile générée, teintée avec la palette du VAE, sert de fond à la couverture,
aux gouttières de la planche et à l'en-tête du PDF.
"""

from __future__ import annotations

import io
import math
from functools import lru_cache
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from torch import nn

LATENT_DIM = 64
TILE = 32
WEIGHTS = Path(__file__).parent / "weights" / "screentone_dcgan.pt"


class Generator(nn.Module):
    """z (64) → 4×4 → 8×8 → 16×16 → 32×32, convolutions transposées + BatchNorm."""

    def __init__(self, latent_dim: int = LATENT_DIM, width: int = 32):
        super().__init__()
        self.latent_dim = latent_dim
        self.net = nn.Sequential(
            nn.ConvTranspose2d(latent_dim, width * 8, 4, 1, 0, bias=False),
            nn.BatchNorm2d(width * 8), nn.ReLU(True),
            nn.ConvTranspose2d(width * 8, width * 4, 4, 2, 1, bias=False),
            nn.BatchNorm2d(width * 4), nn.ReLU(True),
            nn.ConvTranspose2d(width * 4, width * 2, 4, 2, 1, bias=False),
            nn.BatchNorm2d(width * 2), nn.ReLU(True),
            nn.ConvTranspose2d(width * 2, 1, 4, 2, 1, bias=False),
            nn.Tanh(),
        )

    def forward(self, z: torch.Tensor) -> torch.Tensor:
        return self.net(z.view(z.size(0), -1, 1, 1))


class Discriminator(nn.Module):
    """32×32 → 16 → 8 → 4 → logit, LeakyReLU + BatchNorm (sans sigmoïde)."""

    def __init__(self, width: int = 32):
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv2d(1, width, 4, 2, 1, bias=False), nn.LeakyReLU(0.2, True),
            nn.Conv2d(width, width * 2, 4, 2, 1, bias=False),
            nn.BatchNorm2d(width * 2), nn.LeakyReLU(0.2, True),
            nn.Conv2d(width * 2, width * 4, 4, 2, 1, bias=False),
            nn.BatchNorm2d(width * 4), nn.LeakyReLU(0.2, True),
            nn.Conv2d(width * 4, 1, 4, 1, 0, bias=False),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x).view(-1)


# -- Données : trames d'imprimerie ------------------------------------------------


def make_tile(rng: np.random.Generator, supersample: int = 4) -> np.ndarray:
    """Une tuile 32×32 dans [-1, 1] (encre = -1, papier = 1), bords anticrénelés.

    Le motif est calculé sur une grille 4 fois plus fine puis moyenné : des
    niveaux de gris doux sont plus faciles à apprendre que des pixels binaires.
    """
    n = TILE * supersample
    yy, xx = (np.mgrid[0:n, 0:n].astype(np.float32) + 0.5) / supersample
    kind = rng.integers(0, 4)
    angle = rng.uniform(0, math.pi)
    u = xx * math.cos(angle) + yy * math.sin(angle)
    v = -xx * math.sin(angle) + yy * math.cos(angle)
    if kind == 0:  # trame de points, rayon croissant le long d'un dégradé
        period = rng.uniform(6, 11)
        tone = (u - u.min()) / (u.max() - u.min() + 1e-6)
        radius = period * (0.15 + 0.35 * tone)
        du = (u % period) - period / 2
        dv = (v % period) - period / 2
        ink = np.sqrt(du**2 + dv**2) < radius
    elif kind == 1:  # hachures
        period, width = rng.uniform(5, 10), rng.uniform(1.5, 3.5)
        ink = (u % period) < width
    elif kind == 2:  # hachures croisées
        period, width = rng.uniform(7, 12), rng.uniform(1.2, 2.5)
        ink = ((u % period) < width) | ((v % period) < width)
    else:  # lignes ondulées
        period, width = rng.uniform(7, 12), rng.uniform(1.5, 3.0)
        wave = u + rng.uniform(1, 3) * np.sin(v / rng.uniform(3, 6))
        ink = (wave % period) < width
    paper = np.where(ink, 0.0, 1.0).reshape(TILE, supersample, TILE, supersample).mean((1, 3))
    return (paper * 2 - 1).astype(np.float32)


def make_dataset(count: int = 6000, seed: int = 42) -> torch.Tensor:
    rng = np.random.default_rng(seed)
    return torch.from_numpy(np.stack([make_tile(rng) for _ in range(count)])).unsqueeze(1)


def diversity(generator: Generator, noise: torch.Tensor) -> float:
    """Écart-type moyen entre échantillons : proche de 0 = mode collapse."""
    generator.eval()
    with torch.no_grad():
        samples = generator(noise)
    generator.train()
    return round(samples.std(dim=0).mean().item(), 4)


def init_weights(module: nn.Module) -> None:
    """Initialisation du papier DCGAN : N(0 ; 0,02), BatchNorm N(1 ; 0,02)."""
    if isinstance(module, (nn.Conv2d, nn.ConvTranspose2d)):
        nn.init.normal_(module.weight, 0.0, 0.02)
    elif isinstance(module, nn.BatchNorm2d):
        nn.init.normal_(module.weight, 1.0, 0.02)
        nn.init.zeros_(module.bias)


def train(iterations: int = 3000, seed: int = 42, path: Path = WEIGHTS, log=print) -> dict:
    """Entraînement adversarial classique (BCE, Adam 2e-4, β1 = 0,5), quelques minutes CPU."""
    torch.manual_seed(seed)
    data = make_dataset(seed=seed)
    generator, discriminator = Generator(), Discriminator()
    generator.apply(init_weights)
    discriminator.apply(init_weights)
    opt_g = torch.optim.Adam(generator.parameters(), lr=2e-4, betas=(0.5, 0.999))
    opt_d = torch.optim.Adam(discriminator.parameters(), lr=2e-4, betas=(0.5, 0.999))
    bce = nn.BCEWithLogitsLoss()
    fixed = torch.randn(32, LATENT_DIM)
    history: dict[str, list[float]] = {"d_loss": [], "g_loss": [], "diversity": []}
    for step in range(1, iterations + 1):
        real = data[torch.randint(0, len(data), (64,))]
        fake = generator(torch.randn(64, LATENT_DIM))
        # Discriminateur : vraies trames → 1 (lissé à 0,9), fausses → 0.
        loss_d = bce(discriminator(real), torch.full((64,), 0.9)) + bce(
            discriminator(fake.detach()), torch.zeros(64)
        )
        opt_d.zero_grad()
        loss_d.backward()
        opt_d.step()
        # Générateur : tromper le discriminateur.
        loss_g = bce(discriminator(fake), torch.ones(64))
        opt_g.zero_grad()
        loss_g.backward()
        opt_g.step()
        if step % 100 == 0:
            history["d_loss"].append(round(loss_d.item(), 4))
            history["g_loss"].append(round(loss_g.item(), 4))
            history["diversity"].append(diversity(generator, fixed))
            log(f"iter {step}: D={loss_d.item():.3f} G={loss_g.item():.3f} "
                f"diversité={history['diversity'][-1]}")
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(generator.state_dict(), path)
    return history


# -- Utilisation dans l'application ----------------------------------------------


@lru_cache(maxsize=1)
def load_generator() -> Generator:
    generator = Generator()
    if not WEIGHTS.exists():
        raise FileNotFoundError(
            "Poids du DCGAN absents : lancez python -m storyworld.generative.train"
        )
    generator.load_state_dict(torch.load(WEIGHTS, map_location="cpu", weights_only=True))
    generator.eval()
    return generator


@torch.no_grad()
def tile(seed: int) -> np.ndarray:
    """Tuile générée pour la graine z donnée, dans [0, 1] (0 = encre)."""
    noise = torch.randn(1, LATENT_DIM, generator=torch.Generator().manual_seed(seed))
    return ((load_generator()(noise)[0, 0].numpy() + 1) / 2).clip(0, 1)


def _hex(color: str) -> np.ndarray:
    return np.array([int(color[i : i + 2], 16) for i in (1, 3, 5)], dtype=np.float32)


def texture(
    seed: int,
    size: tuple[int, int] = (512, 512),
    ink: str = "#1f1a17",
    paper: str = "#f4efe6",
    scale: int = 2,
) -> Image.Image:
    """Texture teintée : tuile DCGAN agrandie et répétée en miroir (raccords invisibles)."""
    base = tile(seed)
    mirrored = np.block([[base, base[:, ::-1]], [base[::-1, :], base[::-1, ::-1]]])
    reps = (math.ceil(size[1] / (2 * TILE * scale)), math.ceil(size[0] / (2 * TILE * scale)))
    big = np.kron(np.tile(mirrored, reps), np.ones((scale, scale)))[: size[1], : size[0]]
    rgb = _hex(ink) + big[..., None] * (_hex(paper) - _hex(ink))
    return Image.fromarray(rgb.astype(np.uint8), "RGB")


def texture_png(seed: int, **kwargs) -> bytes:
    out = io.BytesIO()
    texture(seed, **kwargs).save(out, format="PNG")
    return out.getvalue()
