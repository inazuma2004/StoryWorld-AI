"""Construit le projet de démonstration avec les providers configurés dans ``.env``.

Usage : ``python -m storyworld.demo.build``
"""

from __future__ import annotations

from storyworld.config import Settings
from storyworld.demo import export_demo
from storyworld.domain.models import StoryBrief
from storyworld.providers.registry import build_image_provider, build_text_provider
from storyworld.services.story_generator import StoryGenerator
from storyworld.storage import Repository, create_session_factory


def main() -> None:
    settings = Settings()
    repo = Repository(create_session_factory(settings.data_dir / "demo_build.db"))
    generator = StoryGenerator(
        build_text_provider(settings), build_image_provider(settings), repo, settings
    )
    brief = StoryBrief(
        idea="Une étudiante découvre un robot qui protège les jardins de Casablanca",
        genre="aventure",
        style="manga",
        audience="enfant",
        language="fr",
        panel_count=4,
        author="Lamzouri Ishak & Amrani Ismail",
    )
    story = generator.generate(brief)
    export_demo(story)
    ok = sum(p.status == "generated" for p in story.panels())
    print(f"Démo « {story.title} » : {ok}/{len(story.panels())} cases illustrées.")


if __name__ == "__main__":
    main()
