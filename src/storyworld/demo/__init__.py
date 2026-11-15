"""Projet de démonstration préchargé (BF-28), utilisable sans réseau ni quota.

``assets/story.json`` et ses images sont produits une fois par
``python -m storyworld.demo.build`` avec les vrais providers, puis versionnés.
Sans ces fichiers, une histoire hors ligne est construite avec les providers mock.
"""

from __future__ import annotations

import io
import json
import shutil
from pathlib import Path

from PIL import Image

from storyworld.domain.models import StoryDraft

ASSETS = Path(__file__).parent / "assets"


def load_demo_story(dest_dir: Path) -> StoryDraft:
    """Copie les images de démo dans ``dest_dir`` et renvoie l'histoire prête à sauver."""
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    story_file = ASSETS / "story.json"
    if story_file.exists():
        story = StoryDraft.model_validate_json(story_file.read_text(encoding="utf-8"))
    else:
        story = _offline_story()

    for item in [*story.characters, *story.panels()]:
        attr = "portrait_path" if hasattr(item, "portrait_path") else "image_path"
        name = getattr(item, attr)
        if not name:
            continue
        source = ASSETS / Path(name).name
        target = dest_dir / Path(name).name
        if source.exists():
            shutil.copyfile(source, target)
        elif not target.exists():
            _placeholder(target)
        setattr(item, attr, str(target))
        if attr == "image_path":
            item.status = "generated"
    story.project_id = None
    return story


def _offline_story() -> StoryDraft:
    from storyworld.domain.models import StoryBrief
    from storyworld.providers.mock import MockTextProvider

    story = StoryDraft.model_validate(MockTextProvider().generate_json("", StoryDraft))
    story.brief = StoryBrief(
        idea="Une étudiante découvre un robot qui protège les jardins de Casablanca",
        genre="aventure",
        style="manga",
        audience="enfant",
        language="fr",
        panel_count=4,
    )
    story.title = f"{story.title} (démo hors ligne)"
    for panel in story.panels():
        panel.image_path = f"demo_case_{panel.numero}.png"
    return story


def _placeholder(target: Path) -> None:
    colors = [(230, 0, 126), (0, 158, 224), (255, 222, 0), (40, 40, 40)]
    color = colors[hash(target.name) % len(colors)]
    buffer = io.BytesIO()
    Image.new("RGB", (768, 768), color).save(buffer, format="PNG")
    target.write_bytes(buffer.getvalue())


def export_demo(story: StoryDraft) -> None:
    """Fige une histoire générée comme démo (images copiées dans ``assets``)."""
    ASSETS.mkdir(exist_ok=True)
    data = json.loads(story.model_dump_json())
    for character in data["characters"]:
        character["portrait_path"] = _copy_asset(character.get("portrait_path"))
    for scene in data["scenes"]:
        for panel in scene["panels"]:
            panel["image_path"] = _copy_asset(panel.get("image_path"))
    data["project_id"] = None
    (ASSETS / "story.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _copy_asset(path: str | None) -> str | None:
    if not path or not Path(path).exists():
        return None
    shutil.copyfile(path, ASSETS / Path(path).name)
    return Path(path).name
