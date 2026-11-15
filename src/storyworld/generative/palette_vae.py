"""VAE de palettes : un espace latent 2D des harmonies de couleurs par ambiance.

Chaque palette = 5 couleurs RVB triées par luminance (vecteur de 15 valeurs).
Le jeu d'entraînement est échantillonné à partir de règles d'harmonie (teintes
analogues, complémentaires, triadiques) propres à chaque ambiance du brief.
Le VAE apprend à les compresser dans un plan latent 2D :

- le centre de chaque ambiance dans ce plan (moyenne des μ) sert de point de
  départ pour une nouvelle BD ;
- l'utilisateur peut déplacer ce point sur la carte latente : le décodeur produit
  une nouvelle palette, injectée dans le prompt de diffusion de chaque case ;
- un point entre deux ambiances donne une palette intermédiaire (interpolation).
"""

from __future__ import annotations

import colorsys
import random
from functools import lru_cache
from pathlib import Path

import torch
from torch import nn
from torch.nn import functional as F

MOODS = ("joyeuse", "mysterieuse", "epique", "dramatique")
N_COLORS = 5
LATENT_DIM = 2
WEIGHTS = Path(__file__).parent / "weights" / "palette_vae.pt"


class PaletteVAE(nn.Module):
    """VAE à perceptrons : 15 → 64 → 32 → (μ, log σ²) en 2D → 32 → 64 → 15."""

    def __init__(self, latent_dim: int = LATENT_DIM):
        super().__init__()
        dim = N_COLORS * 3
        self.encoder = nn.Sequential(nn.Linear(dim, 64), nn.ReLU(), nn.Linear(64, 32), nn.ReLU())
        self.fc_mu = nn.Linear(32, latent_dim)
        self.fc_logvar = nn.Linear(32, latent_dim)
        self.decoder = nn.Sequential(
            nn.Linear(latent_dim, 32), nn.ReLU(), nn.Linear(32, 64), nn.ReLU(),
            nn.Linear(64, dim), nn.Sigmoid(),
        )
        # Centre de chaque ambiance dans l'espace latent (rempli après entraînement).
        self.register_buffer("anchors", torch.zeros(len(MOODS), latent_dim))

    def encode(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        hidden = self.encoder(x)
        return self.fc_mu(hidden), self.fc_logvar(hidden)

    def decode(self, z: torch.Tensor) -> torch.Tensor:
        return self.decoder(z)

    def forward(self, x: torch.Tensor):
        mu, logvar = self.encode(x)
        z = mu + torch.randn_like(mu) * torch.exp(0.5 * logvar)
        return self.decode(z), mu, logvar


def palette_loss(recon, target, mu, logvar, beta: float = 0.5) -> torch.Tensor:
    """Reconstruction (MSE sommée) + β·KL, moyennées par palette."""
    mse = F.mse_loss(recon, target, reduction="sum") / target.size(0)
    kl = -0.5 * torch.sum(1 + logvar - mu.pow(2) - logvar.exp()) / target.size(0)
    return mse * 10 + beta * kl


# -- Données : palettes échantillonnées par ambiance --------------------------------


def sample_palette(mood: str, rng: random.Random) -> list[tuple[float, float, float]]:
    """Une palette harmonieuse de 5 couleurs RVB dans [0, 1] pour une ambiance."""
    if mood == "joyeuse":
        base = rng.uniform(15, 65)
        hues = [base, base + rng.uniform(15, 35), base + 180, base + rng.choice([120, 200]), base]
        sats = [rng.uniform(0.55, 0.9) for _ in hues]
        vals = [rng.uniform(0.75, 1.0) for _ in hues]
        sats[-1], vals[-1] = rng.uniform(0.05, 0.2), rng.uniform(0.95, 1.0)  # papier clair
    elif mood == "mysterieuse":
        base = rng.uniform(195, 285)
        hues = [base + rng.uniform(-25, 25) for _ in range(4)] + [rng.uniform(40, 60)]
        sats = [rng.uniform(0.3, 0.7) for _ in range(4)] + [rng.uniform(0.3, 0.6)]
        vals = [rng.uniform(0.1, 0.5) for _ in range(4)] + [rng.uniform(0.75, 0.95)]
    elif mood == "epique":
        warm, cold = rng.uniform(25, 50), rng.uniform(205, 235)
        hues = [warm, warm + 10, cold, cold + 15, warm]
        sats = [rng.uniform(0.6, 0.95) for _ in hues]
        vals = [rng.uniform(0.8, 1.0), rng.uniform(0.6, 0.85), rng.uniform(0.25, 0.5),
                rng.uniform(0.1, 0.3), rng.uniform(0.9, 1.0)]
        sats[-1] = rng.uniform(0.15, 0.35)
    else:  # dramatique
        red = rng.uniform(-12, 12)
        hues = [red, red + rng.uniform(-8, 8), rng.uniform(0, 360), red, rng.uniform(20, 45)]
        sats = [rng.uniform(0.7, 1.0), rng.uniform(0.5, 0.9), rng.uniform(0.0, 0.15),
                rng.uniform(0.6, 0.9), rng.uniform(0.1, 0.3)]
        vals = [rng.uniform(0.55, 0.9), rng.uniform(0.2, 0.4), rng.uniform(0.02, 0.12),
                rng.uniform(0.08, 0.2), rng.uniform(0.8, 0.95)]
    colors = [colorsys.hsv_to_rgb((h % 360) / 360, s, v) for h, s, v in zip(hues, sats, vals)]
    return sorted(colors, key=_luminance)


def _luminance(rgb: tuple[float, float, float]) -> float:
    r, g, b = rgb
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def make_dataset(per_mood: int = 4000, seed: int = 42) -> tuple[torch.Tensor, torch.Tensor]:
    rng = random.Random(seed)
    rows, labels = [], []
    for index, mood in enumerate(MOODS):
        for _ in range(per_mood):
            rows.append([c for color in sample_palette(mood, rng) for c in color])
            labels.append(index)
    return torch.tensor(rows, dtype=torch.float32), torch.tensor(labels)


def train(epochs: int = 60, seed: int = 42, path: Path = WEIGHTS) -> dict:
    """Entraîne le VAE (quelques secondes sur CPU) et enregistre poids et ancres."""
    torch.manual_seed(seed)
    data, labels = make_dataset(seed=seed)
    model = PaletteVAE()
    optimizer = torch.optim.Adam(model.parameters(), lr=2e-3)
    history = []
    for _ in range(epochs):
        order = torch.randperm(len(data))
        total = 0.0
        for start in range(0, len(data), 256):
            batch = data[order[start : start + 256]]
            recon, mu, logvar = model(batch)
            loss = palette_loss(recon, batch, mu, logvar)
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            total += loss.item() * len(batch)
        history.append(round(total / len(data), 4))
    model.eval()
    with torch.no_grad():
        mu, _ = model.encode(data)
        for index in range(len(MOODS)):
            model.anchors[index] = mu[labels == index].mean(0)
        mse = F.mse_loss(model.decode(mu), data).item()
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), path)
    return {"loss": history, "reconstruction_mse": round(mse, 5)}


# -- Utilisation dans l'application ----------------------------------------------


@lru_cache(maxsize=1)
def load_model() -> PaletteVAE:
    model = PaletteVAE()
    if not WEIGHTS.exists():
        train()
    model.load_state_dict(torch.load(WEIGHTS, map_location="cpu", weights_only=True))
    model.eval()
    return model


def to_hex(rgb: list[float]) -> str:
    return "#" + "".join(f"{round(max(0.0, min(1.0, c)) * 255):02x}" for c in rgb)


@torch.no_grad()
def decode(z: list[float]) -> list[str]:
    """Décode un point du plan latent en 5 couleurs hexadécimales (sombre → clair)."""
    values = load_model().decode(torch.tensor([z], dtype=torch.float32))[0].tolist()
    return [to_hex(values[i : i + 3]) for i in range(0, len(values), 3)]


def anchor(mood: str) -> list[float]:
    index = MOODS.index(mood) if mood in MOODS else 0
    return [round(v, 3) for v in load_model().anchors[index].tolist()]


def palette_for(mood: str, seed: int = 0) -> tuple[list[float], list[str]]:
    """Point de départ d'une BD : centre de l'ambiance + petit écart aléatoire."""
    rng = random.Random(seed)
    z = [round(v + rng.gauss(0, 0.25), 3) for v in anchor(mood)]
    return z, decode(z)


def latent_map(steps: int = 9, extent: float = 2.5) -> dict:
    """Grille de palettes décodées sur le plan latent, pour la carte de l'interface."""
    axis = [round(-extent + 2 * extent * i / (steps - 1), 3) for i in range(steps)]
    grid = [[decode([x, y]) for x in axis] for y in reversed(axis)]
    return {
        "extent": extent,
        "axis": axis,
        "grid": grid,
        "anchors": {mood: anchor(mood) for mood in MOODS},
    }


_NAMED = {
    "black": (0.05, 0.05, 0.05), "charcoal": (0.2, 0.2, 0.22), "grey": (0.5, 0.5, 0.5),
    "off-white": (0.95, 0.94, 0.9), "cream": (0.98, 0.93, 0.78), "navy": (0.08, 0.12, 0.3),
    "deep blue": (0.1, 0.25, 0.6), "sky blue": (0.5, 0.75, 0.95), "teal": (0.1, 0.5, 0.5),
    "deep purple": (0.25, 0.1, 0.4), "lavender": (0.7, 0.6, 0.85), "forest green": (0.12, 0.35, 0.15),
    "leaf green": (0.4, 0.75, 0.3), "olive": (0.45, 0.45, 0.15), "golden yellow": (0.98, 0.8, 0.2),
    "orange": (0.98, 0.55, 0.15), "amber": (0.85, 0.55, 0.1), "crimson": (0.75, 0.08, 0.15),
    "dark red": (0.35, 0.04, 0.06), "coral": (0.98, 0.5, 0.42), "pink": (0.95, 0.6, 0.75),
    "brown": (0.4, 0.25, 0.12), "sand": (0.85, 0.75, 0.55),
}


def describe(palette: list[str]) -> list[str]:
    """Nom de couleur le plus proche de chaque teinte, plus lisible pour FLUX que l'hexadécimal."""
    names = []
    for color in palette:
        rgb = tuple(int(color[i : i + 2], 16) / 255 for i in (1, 3, 5))
        name = min(_NAMED, key=lambda n: sum((a - b) ** 2 for a, b in zip(_NAMED[n], rgb)))
        names.append(f"{name} {color}")
    return names
