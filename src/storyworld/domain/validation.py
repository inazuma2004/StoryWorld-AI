"""Règles de validation narrative sur un scénario généré."""

from __future__ import annotations

import re

from storyworld.config import Settings
from storyworld.domain.models import StoryDraft


class ValidationIssue:
    """Problème détecté lors de la validation narrative."""

    def __init__(self, code: str, message: str, panel_index: int | None = None):
        self.code = code
        self.message = message
        self.panel_index = panel_index

    def __eq__(self, other):
        if not isinstance(other, ValidationIssue):
            return NotImplemented
        return (
            self.code == other.code
            and self.message == other.message
            and self.panel_index == other.panel_index
        )

    def __repr__(self):
        return f"ValidationIssue(code={self.code!r}, message={self.message!r}, panel_index={self.panel_index!r})"


def validate_story(story: StoryDraft, settings: Settings | None = None) -> list[ValidationIssue]:
    """Vérifie la cohérence narrative d'un StoryDraft.

    Règles :
    - titre non vide
    - dialogues non vides et <= max_dialogue_chars
    - personnages référencés dans les cases existent dans la liste des personnages
    """
    settings = settings or Settings()
    issues: list[ValidationIssue] = []

    if not story.title or not story.title.strip():
        issues.append(ValidationIssue("empty_title", "Le titre ne doit pas être vide."))

    character_names = {c.name for c in story.characters}

    for scene in story.scenes:
        for panel in scene.panels:
            dialogue = (panel.dialogue or "").strip()
            if not dialogue:
                issues.append(
                    ValidationIssue(
                        "empty_dialogue",
                        f"Case {panel.numero} : le dialogue est vide.",
                        panel.numero,
                    )
                )
            elif len(dialogue) > settings.max_dialogue_chars:
                issues.append(
                    ValidationIssue(
                        "dialogue_too_long",
                        f"Case {panel.numero} : le dialogue dépasse {settings.max_dialogue_chars} caractères.",
                        panel.numero,
                    )
                )

            for name in panel.personnages:
                if name not in character_names:
                    issues.append(
                        ValidationIssue(
                            "unknown_character",
                            f"Case {panel.numero} : personnage inconnu '{name}'.",
                            panel.numero,
                        )
                    )

    if not story.debut.strip():
        issues.append(ValidationIssue("missing_beginning", "Le début de l'histoire est absent."))
    if not story.conclusion.strip():
        issues.append(ValidationIssue("missing_conclusion", "La conclusion est absente."))

    return issues


def repair_story(story: StoryDraft, settings: Settings | None = None) -> StoryDraft:
    """Répare ce qui peut l'être sans rappeler le LLM.

    Numérote les cases dans l'ordre de lecture et coupe les dialogues trop
    longs, pour ne jamais perdre une histoire générée pour un détail de forme.
    """
    settings = settings or Settings()
    limit = settings.max_dialogue_chars
    for scene_index, scene in enumerate(story.scenes, start=1):
        scene.numero = scene_index
    names = [c.name for c in story.characters if c.name]
    for numero, panel in enumerate(story.panels(), start=1):
        panel.numero = numero
        panel.personnages = cast_from_description(panel, names)
        dialogue = _strip_speaker((panel.dialogue or "").strip(), names)
        if len(dialogue) > limit:
            dialogue = dialogue[: limit - 1].rstrip() + "…"
        panel.dialogue = dialogue
    return story


def _strip_speaker(dialogue: str, names: list[str]) -> str:
    """Retire « Nom : » et les guillemets ajoutés par certains LLM : la bulle désigne déjà le locuteur."""
    for name in names:
        for sep in (" : ", ": ", " :", ":"):
            if dialogue.startswith(name + sep):
                dialogue = dialogue[len(name) + len(sep):].strip()
                break
    if dialogue.endswith(")") and "(" in dialogue:  # « Wouf ! (enthousiaste) »
        dialogue = dialogue[: dialogue.rfind("(")].strip() or dialogue
    if len(dialogue) >= 2 and dialogue[0] in "«\"“" and dialogue[-1] in "»\"”":
        dialogue = dialogue[1:-1].strip()
    return dialogue


def cast_from_description(panel, names: list[str]) -> list[str]:
    """Ajoute à la case tout personnage nommé dans sa description.

    Sinon le dessin ne reçoit pas son portrait alors que la scène le montre : le
    modèle l'invente (personnage différent) ou dédouble un autre personnage.
    """
    text = f"{panel.visual_en} {panel.description_visuelle}".lower()
    cast = list(panel.personnages)
    for name in names:
        if name not in cast and re.search(rf"\b{re.escape(name.lower())}\b", text):
            cast.append(name)
    return [name for name in names if name in cast] + [n for n in cast if n not in names]
