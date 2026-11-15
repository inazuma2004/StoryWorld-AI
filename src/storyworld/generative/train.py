"""Entraîne les modèles maison utilisés par l'application (CPU, quelques minutes).

    python -m storyworld.generative.train            # VAE de palettes + DCGAN de trames
    python -m storyworld.generative.train --only vae

Les historiques sont écrits dans ``weights/history.json`` et une planche
d'échantillons dans ``weights/*_samples.png`` (affichés par le Laboratoire).
"""

from __future__ import annotations

import argparse
import json
import time

from PIL import Image, ImageDraw

from storyworld.generative import palette_vae, screentone_gan

HISTORY = palette_vae.WEIGHTS.parent / "history.json"


def _palette_sheet(path) -> None:
    """Carte latente 9×9 des palettes décodées."""
    palette_vae.load_model.cache_clear()
    data = palette_vae.latent_map(steps=9)
    cell = 60
    image = Image.new("RGB", (cell * 9, cell * 9), "white")
    draw = ImageDraw.Draw(image)
    for row, line in enumerate(data["grid"]):
        for col, palette in enumerate(line):
            for k, color in enumerate(palette):
                x0 = col * cell + k * cell // 5
                draw.rectangle([x0, row * cell, x0 + cell // 5, (row + 1) * cell - 2], fill=color)
    image.save(path)


def _trame_sheet(path) -> None:
    screentone_gan.load_generator.cache_clear()
    size = screentone_gan.TILE * 2
    sheet = Image.new("L", (8 * size, 4 * size))
    for index in range(32):
        tile = Image.fromarray((screentone_gan.tile(index) * 255).astype("uint8"), "L")
        sheet.paste(tile.resize((size, size), Image.NEAREST), ((index % 8) * size, (index // 8) * size))
    sheet.save(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=["vae", "dcgan"])
    parser.add_argument("--iterations", type=int, default=3000)
    args = parser.parse_args(argv)
    history = json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else {}
    if args.only in (None, "vae"):
        started = time.perf_counter()
        history["palette_vae"] = palette_vae.train()
        history["palette_vae"]["seconds"] = round(time.perf_counter() - started, 1)
        _palette_sheet(palette_vae.WEIGHTS.parent / "palette_latent_map.png")
        print("VAE de palettes :", history["palette_vae"]["reconstruction_mse"], "MSE")
    if args.only in (None, "dcgan"):
        started = time.perf_counter()
        history["screentone_dcgan"] = screentone_gan.train(iterations=args.iterations)
        history["screentone_dcgan"]["seconds"] = round(time.perf_counter() - started, 1)
        _trame_sheet(screentone_gan.WEIGHTS.parent / "screentone_samples.png")
    HISTORY.write_text(json.dumps(history, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
