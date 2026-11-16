"""Compositeur de pages de BD : assemble les cases, bulles et titres."""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from storyworld.domain.models import PanelDraft, StoryDraft
from storyworld.services.arabic import is_rtl, visual

_FONT_CANDIDATES = {
    False: [
        r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ],
    True: [
        r"C:\Windows\Fonts\arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
}


def _mix(base: str, color: str, amount: float) -> str:
    """Mélange deux couleurs hexadécimales (amount = part de ``color``)."""
    a = [int(base[i : i + 2], 16) for i in (1, 3, 5)]
    b = [int(color[i : i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * amount):02x}" for x, y in zip(a, b))


class Composer:
    """Compose des pages A4 (150 DPI) avec 4 cases maximum par page."""

    PAGE_SIZE = (1240, 1754)  # A4 à 150 DPI
    MARGIN = 60
    GAP = 24
    COLUMNS = 2
    PANELS_PER_PAGE = 4

    def __init__(self) -> None:
        self._font_cache: dict[tuple[int, bool], ImageFont.FreeTypeFont] = {}

    # ------------------------------------------------------------------
    # API publique
    # ------------------------------------------------------------------

    def compose_story(
        self,
        story: StoryDraft,
        panel_images: dict[int, Path],
        output_dir: Path,
    ) -> list[Path]:
        """Compose toutes les pages de l'histoire et retourne leurs chemins.

        ``panel_images`` est indexé par la position globale de la case
        (1 = première case de la première scène).
        """
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        panels = [
            (index, panel)
            for index, panel in enumerate(self._flatten_panels(story), start=1)
        ]
        pages: list[Path] = []
        for page_index, chunk in enumerate(self._split_pages(panels)):
            output_path = output_dir / f"page_{page_index + 1}.png"
            self._render_page(story, chunk, page_index, panel_images, output_path)
            pages.append(output_path)
        return pages

    def render_page(
        self,
        story: StoryDraft,
        panel_images: dict[int, Path],
        page_index: int,
        output_path: Path,
    ) -> Path:
        """Rend une page précise (compatibilité avec l'ancienne API)."""
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        panels = [
            (index, panel)
            for index, panel in enumerate(self._flatten_panels(story), start=1)
        ]
        chunk = self._split_pages(panels)[page_index]
        self._render_page(story, chunk, page_index, panel_images, output_path)
        return output_path

    def _split_pages(self, panels: list) -> list[list]:
        """Répartit les cases en planches équilibrées (5 -> 3 + 2, jamais 4 + 1)."""
        count = max(1, math.ceil(len(panels) / self.PANELS_PER_PAGE))
        base, extra = divmod(len(panels), count)
        sizes = [base + 1] * extra + [base] * (count - extra)
        starts = [sum(sizes[:i]) for i in range(count)]
        return [panels[start : start + size] for start, size in zip(starts, sizes)]

    # ------------------------------------------------------------------
    # Rendu
    # ------------------------------------------------------------------

    def _render_page(
        self,
        story: StoryDraft,
        panels: list[tuple[int, PanelDraft]],
        page_index: int,
        panel_images: dict[int, Path],
        output_path: Path,
    ) -> None:
        width, height = self.PAGE_SIZE
        page = self._paper(story)
        draw = ImageDraw.Draw(page)

        top = self.MARGIN
        if page_index == 0:
            top = self._draw_header(draw, story, top, width)

        count = len(panels)
        # 1 ou 2 cases : bandes pleine largeur ; sinon grille de 2 colonnes.
        columns = 1 if count <= 2 else self.COLUMNS
        rows = max(1, math.ceil(count / columns))
        full_width = width - 2 * self.MARGIN
        cell_width = (full_width - (columns - 1) * self.GAP) // columns
        available_height = height - top - self.MARGIN - (rows - 1) * self.GAP
        cell_height = available_height // rows

        for position, (global_index, panel) in enumerate(panels):
            column = position % columns
            row = position // columns
            # Dernière case seule sur sa ligne : elle prend toute la largeur.
            alone = position == count - 1 and count % columns
            x = self.MARGIN + column * (cell_width + self.GAP)
            y = top + row * (cell_height + self.GAP)
            self._draw_panel(
                page,
                draw,
                panel,
                panel_images.get(global_index),
                x,
                y,
                full_width if alone else cell_width,
                cell_height,
            )

        draw.text(
            (width // 2, height - 32),
            str(page_index + 1),
            fill=(120, 120, 120),
            font=self._font(18),
            anchor="mm",
        )
        page.save(output_path, format="PNG")

    def _draw_header(
        self, draw: ImageDraw.ImageDraw, story: StoryDraft, top: int, width: int
    ) -> int:
        # Arabe : texte aligné à droite, comme dans l'interface.
        rtl = is_rtl(story.title + story.synopsis)
        x, anchor = (width - self.MARGIN, "ra") if rtl else (self.MARGIN, "la")
        draw.text(
            (x, top),
            visual(story.title),
            fill=(17, 24, 39),
            font=self._font(46, bold=True),
            anchor=anchor,
        )
        top += 70

        synopsis_font = self._font(22)
        for line in self._wrap(story.synopsis, synopsis_font, width - 2 * self.MARGIN)[:3]:
            draw.text((x, top), visual(line), fill=(75, 85, 99), font=synopsis_font, anchor=anchor)
            top += 30

        top += 16
        draw.line(
            (self.MARGIN, top, width - self.MARGIN, top), fill=(209, 213, 219), width=2
        )
        # Palette décodée par le VAE : nuancier imprimé sous l'en-tête.
        for index, color in enumerate(story.palette[:5]):
            x = width - self.MARGIN - (5 - index) * 34
            draw.rectangle((x, top + 6, x + 30, top + 18), fill=color)
        return top + 26

    def _paper(self, story: StoryDraft) -> Image.Image:
        """Papier de la planche : trame du DCGAN très claire, ou blanc à défaut."""
        if story.trame_seed is None or len(story.palette) < 2:
            return Image.new("RGB", self.PAGE_SIZE, "white")
        try:
            from storyworld.generative.screentone_gan import texture

            paper = "#ffffff"
            return texture(
                story.trame_seed, size=self.PAGE_SIZE, ink=_mix(paper, story.palette[1], 0.12),
                paper=paper, scale=3,
            )
        except Exception:  # noqa: BLE001 — poids absents : papier blanc
            return Image.new("RGB", self.PAGE_SIZE, "white")

    def _draw_panel(
        self,
        page: Image.Image,
        draw: ImageDraw.ImageDraw,
        panel: PanelDraft,
        image_path: Path | None,
        x: int,
        y: int,
        width: int,
        height: int,
    ) -> None:
        if image_path and Path(image_path).exists():
            with Image.open(image_path) as source:
                image = ImageOps.fit(
                    source.convert("RGB"),
                    (width, height),
                    method=Image.Resampling.LANCZOS,
                    centering=(0.5, 0.3),  # cases larges : garder le haut (visages)
                )
            page.paste(image, (x, y))
        else:
            draw.rectangle((x, y, x + width, y + height), fill=(229, 231, 235))
            draw.text(
                (x + width // 2, y + height // 2),
                "Image indisponible",
                fill=(107, 114, 128),
                font=self._font(22),
                anchor="mm",
            )

        draw.rectangle((x, y, x + width, y + height), outline=(17, 24, 39), width=4)

        if panel.dialogue and panel.dialogue.strip():
            # Même règle que l'interface : côté du locuteur, sinon alternance.
            side = panel.bulle or ("gauche" if panel.numero % 2 else "droite")
            self._draw_bubble(draw, panel.dialogue.strip(), x, y, width, side)

    def _draw_bubble(
        self,
        draw: ImageDraw.ImageDraw,
        dialogue: str,
        panel_x: int,
        panel_y: int,
        panel_width: int,
        side: str = "gauche",
    ) -> None:
        font = self._font(20)
        padding = 16
        line_height = 28
        max_text_width = int(panel_width * 0.72) - 2 * padding

        lines = self._wrap(dialogue, font, max_text_width)[:5]
        if not lines:
            return

        text_width = max(self._text_width(line, font) for line in lines)
        bubble_width = min(panel_width - 24, text_width + 2 * padding)
        bubble_height = len(lines) * line_height + 2 * padding

        inset = 18
        bubble_x = (
            panel_x + inset
            if side == "gauche"
            else panel_x + panel_width - inset - bubble_width
        )
        bubble_y = panel_y + 16
        # Queue de la bulle, orientée vers le locuteur.
        tail_x = bubble_x + 34 if side == "gauche" else bubble_x + bubble_width - 34
        lean = -14 if side == "gauche" else 14
        tail = [
            (tail_x - 12, bubble_y + bubble_height - 3),
            (tail_x + 12, bubble_y + bubble_height - 3),
            (tail_x + lean, bubble_y + bubble_height + 24),
        ]
        draw.polygon(tail, fill=(255, 255, 255), outline=(17, 24, 39))
        draw.line([tail[0], tail[2], tail[1]], fill=(17, 24, 39), width=3)
        draw.rounded_rectangle(
            (
                bubble_x,
                bubble_y,
                bubble_x + bubble_width,
                bubble_y + bubble_height,
            ),
            radius=18,
            fill=(255, 255, 255),
            outline=(17, 24, 39),
            width=3,
        )
        rtl = is_rtl(dialogue)
        for index, line in enumerate(lines):
            draw.text(
                (
                    bubble_x + bubble_width - padding if rtl else bubble_x + padding,
                    bubble_y + padding + index * line_height,
                ),
                visual(line),
                fill=(17, 24, 39),
                font=font,
                anchor="ra" if rtl else "la",
            )

    # ------------------------------------------------------------------
    # Utilitaires texte
    # ------------------------------------------------------------------

    def _font(self, size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
        key = (size, bold)
        if key not in self._font_cache:
            font = None
            for candidate in _FONT_CANDIDATES[bold]:
                if Path(candidate).exists():
                    font = ImageFont.truetype(candidate, size=size)
                    break
            if font is None:
                font = ImageFont.load_default(size=size)
            self._font_cache[key] = font
        return self._font_cache[key]

    def _text_width(self, text: str, font: ImageFont.FreeTypeFont) -> int:
        draw = ImageDraw.Draw(Image.new("RGB", (1, 1)))
        return int(draw.textlength(visual(text), font=font))

    def _wrap(
        self, text: str, font: ImageFont.FreeTypeFont, max_width: int
    ) -> list[str]:
        """Découpe un texte en lignes qui tiennent dans ``max_width``."""
        words: list[str] = []
        for token in text.split():
            # Ponctuation française détachée (« fleurs ! ») : jamais seule en début de ligne.
            if words and token in {"!", "?", ":", ";", "»", "!!", "?!", "!?", "..."}:
                words[-1] += f" {token}"
            else:
                words.append(token)
        if not words:
            return []

        lines: list[str] = []
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if self._text_width(candidate, font) <= max_width:
                current = candidate
                continue
            if current:
                lines.append(current)
            # Mot plus large que la ligne : découpe caractère par caractère
            if self._text_width(word, font) > max_width:
                chunk = ""
                for char in word:
                    if self._text_width(chunk + char, font) <= max_width:
                        chunk += char
                    else:
                        lines.append(chunk)
                        chunk = char
                current = chunk
            else:
                current = word
        if current:
            lines.append(current)
        return lines

    @staticmethod
    def _flatten_panels(story: StoryDraft) -> list[PanelDraft]:
        return [panel for scene in story.scenes for panel in scene.panels]
