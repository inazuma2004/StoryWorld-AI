"""Évaluation technique sur un jeu de tests fixe (cahier des charges §2.3 et §11).

Usage :
    python -m storyworld.evaluation               # scénario seul, providers de .env
    python -m storyworld.evaluation --images      # parcours complet jusqu'au PDF
    python -m storyworld.evaluation --mock        # providers hors ligne

Mesures : taux de sorties JSON valides (après réparation), conformité au
nombre de cases, dialogues <= 120 caractères, présence début/conclusion,
temps par scénario et par case, taux de réussite du parcours complet idée -> PDF.
"""

from __future__ import annotations

import argparse
import json
import tempfile
import time
from datetime import datetime
from pathlib import Path

from storyworld.config import Settings
from storyworld.domain.models import StoryBrief
from storyworld.domain.validation import validate_story
from storyworld.providers.registry import build_image_provider, build_text_provider
from storyworld.services.composer import Composer
from storyworld.services.exporter import Exporter
from storyworld.services.story_generator import StoryGenerator
from storyworld.storage import Repository, create_session_factory

TEST_SET = [
    ("Une étudiante découvre un robot qui protège les jardins de Casablanca", "aventure", "manga", "enfant", "fr", 4, "guide"),
    ("Un dragon timide apprend à voler au-dessus de l'Atlas", "fantastique", "aquarelle", "enfant", "fr", 4, "express"),
    ("Une station spatiale perd le contact avec la Terre", "science-fiction", "comics", "adolescent", "fr", 5, "guide"),
    ("Un chat détective enquête sur un tapis volé à Fès", "comedie", "cartoon", "enfant", "fr", 4, "guide"),
    ("Comment un paquet de données traverse Internet", "educatif", "cartoon", "adolescent", "fr", 4, "educatif"),
    ("A young inventor builds a solar bike in Marrakech", "aventure", "comics", "adolescent", "en", 4, "guide"),
    ("Les bons réflexes face à un courriel d'hameçonnage", "educatif", "comics", "adulte", "fr", 3, "educatif"),
    ("Le Petit Poucet sème des cailloux blancs pour retrouver sa maison", "fantastique", "aquarelle", "enfant", "fr", 4, "adaptation"),
]


def run(settings: Settings, with_images: bool, limit: int | None = None) -> dict:
    workdir = Path(tempfile.mkdtemp(prefix="storyworld-eval-"))
    settings = settings.model_copy(update={"data_dir": workdir})
    repo = Repository(create_session_factory(workdir / "eval.db"))
    generator = StoryGenerator(
        build_text_provider(settings), build_image_provider(settings), repo, settings
    )
    rows = []
    for idea, genre, style, audience, language, count, mode in TEST_SET[:limit]:
        brief = StoryBrief(
            idea=idea, genre=genre, style=style, audience=audience,
            language=language, panel_count=count, mode=mode,
        )
        row = {"idea": idea, "mode": mode, "panels_requested": count}
        started = time.perf_counter()
        try:
            story = generator.generate(brief, with_images=with_images)
        except Exception as exc:  # noqa: BLE001 — un échec est une mesure, pas un crash
            row.update(json_ok=False, error=str(exc)[:200], duration_s=_since(started))
            rows.append(row)
            continue
        panels = story.panels()
        issues = {issue.code for issue in validate_story(story, settings)}
        row.update(
            json_ok=True,
            duration_s=_since(started),
            panels=len(panels),
            panel_count_ok=len(panels) == count,
            dialogues_ok=not ({"dialogue_too_long", "empty_dialogue"} & issues),
            structure_ok=not ({"missing_beginning", "missing_conclusion"} & issues),
            unknown_characters="unknown_character" in issues,
        )
        if with_images:
            ok = sum(panel.status == "generated" for panel in panels)
            row["images_ok"] = f"{ok}/{len(panels)}"
            try:
                images = {
                    i: Path(p.image_path) for i, p in enumerate(panels, 1) if p.image_path
                }
                out = workdir / "exports" / story.project_id
                pages = Composer().compose_story(story, images, out)
                pdf = Exporter().export_pdf(story, pages, out / "story.pdf")
                row["full_path_ok"] = ok == len(panels) and pdf.stat().st_size > 0
            except Exception as exc:  # noqa: BLE001
                row["full_path_ok"] = False
                row["error"] = str(exc)[:200]
        rows.append(row)
        print(f"- {idea[:50]:50} json={row['json_ok']} {row['duration_s']}s")

    total = len(rows)
    summary = {
        "date": datetime.now().isoformat(timespec="seconds"),
        "text_provider": settings.text_provider,
        "image_provider": settings.image_provider if with_images else None,
        "cases": total,
        "json_valid_rate": _rate(rows, "json_ok"),
        "panel_count_ok_rate": _rate(rows, "panel_count_ok"),
        "dialogues_ok_rate": _rate(rows, "dialogues_ok"),
        "structure_ok_rate": _rate(rows, "structure_ok"),
        "mean_scenario_s": round(sum(r["duration_s"] for r in rows) / total, 2),
        "generation_stats": repo.generation_stats(),
    }
    if with_images:
        summary["full_path_rate"] = _rate(rows, "full_path_ok")
    return {"summary": summary, "rows": rows}


def _since(started: float) -> float:
    return round(time.perf_counter() - started, 2)


def _rate(rows: list[dict], key: str) -> float:
    return round(sum(bool(r.get(key)) for r in rows) / len(rows), 3)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images", action="store_true", help="parcours complet avec images et PDF")
    parser.add_argument("--mock", action="store_true", help="providers mock hors ligne")
    parser.add_argument("--output", type=Path, default=Path("docs/evaluation"))
    parser.add_argument("--limit", type=int, default=None, help="nombre de cas (quota)")
    args = parser.parse_args()

    settings = (
        Settings(_env_file=None, text_provider="mock", image_provider="mock")
        if args.mock
        else Settings()
    )
    result = run(settings, args.images, args.limit)
    args.output.mkdir(parents=True, exist_ok=True)
    name = f"results_{settings.text_provider}{'_images' if args.images else ''}.json"
    (args.output / name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
