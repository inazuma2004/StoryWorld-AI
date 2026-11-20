"""Orchestre la génération d'une histoire : texte → validation → images → stockage.

Les étapes sont aussi exposées séparément (portraits, une case) pour que
l'interface affiche chaque case dès qu'elle est prête et puisse relancer une
seule étape sans perdre le reste du projet.
"""

from __future__ import annotations

import logging
import random
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from storyworld.config import Settings
from storyworld.domain.models import PanelDraft, StoryBrief, StoryDraft
from storyworld.domain.validation import cast_from_description, repair_story
from storyworld.providers.base import ImageProvider, TextProvider
from storyworld.services.identity import build_identity
from storyworld.services.image_generator import ImageGenerator
from storyworld.services.panel_judge import Verdict, build_judge
from storyworld.services.prompt_builder import build_story_prompt, build_story_revision_prompt
from storyworld.storage import Repository

logger = logging.getLogger(__name__)


def _provider_slug(name: str) -> str:
    """Normalise le nom d'un provider pour un nom de dossier sûr."""
    slug = "".join(char if char.isalnum() or char in ("-", "_") else "-" for char in name)
    return slug.strip("-") or "default"


class StoryGenerator:
    def __init__(
        self,
        text_provider: TextProvider,
        image_provider: ImageProvider,
        repository: Repository,
        settings: Settings,
        judge=None,
        identity=None,
    ):
        self.text_provider = text_provider
        self.image_provider = image_provider
        self.repository = repository
        self.settings = settings
        self.judge = judge if judge is not None else build_judge(settings)
        self.identity = identity if identity is not None else build_identity(settings)

    # -- Scénario -------------------------------------------------------------

    def generate(self, brief: StoryBrief, with_images: bool = True) -> StoryDraft:
        prompt = build_story_prompt(brief, StoryDraft.model_json_schema())
        started = time.perf_counter()
        try:
            raw = self.text_provider.generate_json(prompt, StoryDraft)
            story = StoryDraft.model_validate(raw)
        except Exception:
            self._log(None, "scenario", prompt, started, "error", self.settings.text_provider)
            raise
        story = repair_story(story, self.settings)
        # Relecture seulement par Gemini : gpt-oss (Cloudflare) raisonne déjà avant
        # d'écrire, et un moteur de secours (Ollama, scénario d'exemple) n'en vaut pas la peine.
        engine = getattr(self.text_provider, "last_engine", None)
        if self.settings.story_revision and engine in (None, "gemini"):
            story = self._revise(story, brief)
        story.brief = brief
        story.project_id = None
        apply_generative_style(story, brief)
        if with_images:
            self.generate_portraits(story)
            for panel in story.panels():
                self._illustrate(story, panel)
        project_id = self.repository.save_project(story)
        story.project_id = project_id
        self._log(project_id, "scenario", prompt, started, "ok", self.settings.text_provider)
        return story

    def _revise(self, story: StoryDraft, brief: StoryBrief) -> StoryDraft:
        """Relecture par le LLM ; en cas d'échec ou de structure modifiée, l'original reste."""
        prompt = build_story_revision_prompt(story.model_dump_json(exclude_none=True), brief)
        started = time.perf_counter()
        try:
            revised = StoryDraft.model_validate(
                self.text_provider.generate_json(prompt, StoryDraft)
            )
        except Exception as exc:  # noqa: BLE001 — la relecture est un bonus
            logger.warning("Relecture du scénario ignorée : %s", exc)
            self._log(None, "revision", prompt, started, "error", self.settings.text_provider)
            return story
        same_shape = [len(s.panels) for s in revised.scenes] == [
            len(s.panels) for s in story.scenes
        ] and {c.name for c in revised.characters} == {c.name for c in story.characters}
        self._log(
            None, "revision", prompt, started, "ok" if same_shape else "rejected",
            self.settings.text_provider,
        )
        return repair_story(revised, self.settings) if same_shape else story

    # -- Images ---------------------------------------------------------------

    def _image_generator(self, kind: str) -> ImageGenerator:
        # Un sous-dossier par provider : changer de provider ne réutilise pas
        # par erreur une image mise en cache par un autre moteur.
        provider_dir = _provider_slug(self.settings.image_provider)
        output_dir: Path = self.settings.data_dir / "media" / kind / provider_dir
        return ImageGenerator(self.image_provider, output_dir)

    def generate_portraits(self, story: StoryDraft) -> None:
        """Portrait de référence de chaque personnage, généré une seule fois (BF-21)."""
        style = story.brief.style if story.brief else "comics"
        image_gen = self._image_generator("portraits")
        for character in story.characters:
            if character.portrait_path and Path(character.portrait_path).exists():
                continue
            started = time.perf_counter()
            sheet = f"{character.name}: {character.look_en or character.apparence}"
            try:
                path, scores = self._best_of(
                    lambda attempt, c=character: image_gen.generate_portrait(
                        c, style, story.palette or None, attempt=attempt
                    ),
                    lambda image, sheet=sheet: self.judge.review_portrait(image, sheet),
                )
                character.portrait_path = str(path)
                state = "ok"
            except RejectedImage as exc:
                # Un portrait imparfait reste une référence valable : mieux vaut lui
                # que pas de portrait du tout (toute la BD attendrait).
                character.portrait_path, scores, state = str(exc.best), exc.info, "ok"
            except Exception as exc:  # noqa: BLE001 — un portrait manquant ne bloque pas l'histoire
                logger.warning("Portrait impossible pour %s : %s", character.name, exc)
                state, scores = "error", {}
            self._log(
                story.project_id, "portrait", image_gen.last_prompt, started, state,
                model=image_gen.last_engine,
                params={**self._critic_scores(), **scores, **image_gen.last_meta},
            )

    def generate_panel(self, story: StoryDraft, numero: int, *, new_version: bool) -> PanelDraft:
        """(Re)génère l'illustration d'une seule case (BF-16)."""
        panel = next((p for p in story.panels() if p.numero == numero), None)
        if panel is None:
            raise KeyError(numero)
        if new_version and panel.image_path:
            panel.version += 1
        self._illustrate(story, panel)
        return panel

    def _illustrate(self, story: StoryDraft, panel: PanelDraft) -> None:
        scene = next(s for s in story.scenes if any(p is panel for p in s.panels))
        style = story.brief.style if story.brief else "comics"
        mood = story.brief.mood if story.brief else ""
        image_gen = self._image_generator("panels")
        started = time.perf_counter()
        # BD créées avant cette règle : personnages nommés dans la description inclus.
        panel.personnages = cast_from_description(panel, [c.name for c in story.characters])
        # Sans portrait de référence, le modèle invente un personnage différent à chaque
        # case : on crée d'abord les portraits manquants, sinon la case attend.
        missing = _missing_portraits(story, panel)
        if missing:
            self.generate_portraits(story)
            missing = _missing_portraits(story, panel)
        if missing:
            panel.status = "error"
            from storyworld.providers import quota

            cause = (
                " Les moteurs d'images ont atteint leur quota (Laboratoire → État des moteurs)."
                if quota.status() else ""
            )
            panel.erreur = (
                f"Portrait de référence indisponible ({', '.join(missing)}) : la case attend "
                f"pour garder les mêmes personnages.{cause} Réimprimez-la plus tard."
            )
            self._log(story.project_id, "panel", "", started, "error")
            return
        reference = _reference_portrait(story, panel)
        refs = [p.read_bytes() for p in reference if p.exists()]
        request = panel.visual_en or panel.description_visuelle
        # Le juge reçoit la fiche, pas seulement le nom (sinon « Milo » chien = humain raté).
        cast = [
            f"{c.name} ({c.look_en or c.apparence})"
            for c in story.characters
            if c.name in panel.personnages
        ]
        judged: dict = {}
        try:
            path, judged = self._best_of(
                lambda attempt: image_gen.generate_panel_image(
                    scene,
                    story.characters,
                    style,
                    panel.numero,
                    panel=panel,
                    mood=mood,
                    reference=reference,
                    palette=story.palette or None,
                    attempt=attempt,
                ),
                lambda image: self.judge.review_panel(image, refs, request, cast),
                identity=(lambda image: self.identity(image, reference)) if self.identity else None,
            )
            panel.image_path = str(path)
            panel.status = "generated"
            panel.erreur = ""
            panel.ressemblance = judged.get("ressemblance")
            panel.identite = judged.get("identite")
            if image_gen.last_engine:
                panel.moteur = image_gen.last_engine
            state = "ok"
        except RejectedImage as exc:
            judged = exc.info
            panel.ressemblance, panel.identite = judged["ressemblance"], judged["identite"]
            panel.status = "error"
            panel.erreur = (
                "Image refusée par le contrôle de ressemblance (personnage différent ou "
                "défaut visible) : la case attend. Réimprimez-la pour un nouvel essai."
            )
            state = "rejected"
        except Exception as exc:  # noqa: BLE001 — statut passé à "error" en cas d'échec générateur
            panel.status = "error"
            panel.erreur = _panel_error(exc)
            state = "error"
            logger.warning("Illustration impossible pour la case %s : %s", panel.numero, exc)
        params = {**self._critic_scores(), **judged}
        if params.get("critic_scores"):
            panel.note_ia = max(params["critic_scores"])
        elif image_gen.last_engine:
            panel.note_ia = None  # note d'un ancien moteur, sans objet pour la nouvelle image
        self._log(
            story.project_id, "panel", image_gen.last_prompt, started, state,
            model=image_gen.last_engine, seed=panel.version,
            params={**params, **image_gen.last_meta},
        )

    def _best_of(self, draw, review, identity=None) -> tuple[Path, dict]:
        """Dessine, fait juger, réimprime sous le seuil ; garde la meilleure image.

        Sans juge, une seule image. Si un nouvel essai échoue (quota), on garde la
        meilleure image déjà obtenue plutôt que de perdre la case.
        """
        path = draw(0)
        if self.judge is None and identity is None:
            return path, {}
        best, scores, defects, dinos = None, [], [], []
        similar = self.settings.panel_similarity_threshold
        for attempt in range(1 + max(0, self.settings.panel_judge_retries)):
            if attempt:
                try:
                    path = draw(attempt)
                except Exception as exc:  # noqa: BLE001 — garder la meilleure image obtenue
                    logger.warning("Réimpression demandée par le juge impossible : %s", exc)
                    break
            image = path.read_bytes()
            # Juge (réseau) et DINOv2 (processeur) en même temps : ~5 s gagnées par essai.
            with ThreadPoolExecutor(max_workers=2) as pool:
                judged_future = pool.submit(review, image) if self.judge is not None else None
                dino = identity(image) if identity else None
                verdict = judged_future.result() if judged_future else Verdict(available=False)
            if not verdict.available and dino is None:
                return path, {}
            if not verdict.available:  # juge muet : la note vient du seul contrôle DINOv2
                verdict = Verdict(score=8)
            # Défaut bloquant (texte, image vide, personnage faux ou trop peu ressemblant) :
            # la note est plafonnée pour qu'une meilleure image l'emporte.
            ok = (
                verdict.passes(0)
                and verdict.score >= 5  # 1-4 = « inutilisable » (ex. personnages fusionnés)
                and verdict.similarity >= similar
                and (dino is None or dino >= self.settings.identity_threshold)
            )
            score = verdict.score if ok else min(verdict.score, 4)
            scores.append(score)
            defects.append(verdict.defects)
            dinos.append(dino)
            if best is None or score > best[0] or (ok and not best[4]):
                best = (score, path, verdict.similarity, dino, ok)
            if ok and verdict.passes(self.settings.panel_judge_threshold):
                break
            if ok and attempt >= 1:
                break  # personnages conformes : une seule relance pour un défaut de mise en scène
        info = {
            "critic_scores": scores, "judge_defects": defects, "ressemblance": best[2],
            "identite": best[3], "dinov2": dinos,
        }
        if not best[4]:
            # Aucun essai n'a passé les contrôles : mieux vaut une case qui attend
            # qu'un personnage différent ou une image avec du faux texte.
            raise RejectedImage(info, best[1])
        return best[1], info

    def _critic_scores(self) -> dict:
        """Notes de l'auto-critique du dernier dessin (provider gemini-svg)."""
        scores = getattr(self.image_provider, "last_scores", None)
        if not scores:
            return {}
        taken = list(scores)
        scores.clear()
        return {"critic_scores": taken}

    def _log(
        self, project_id, target, prompt, started, state, model=None, seed=None, params=None
    ) -> None:
        self.repository.log_generation(
            project_id,
            target,
            prompt=prompt,
            model=model or self.settings.image_provider,
            seed=seed,
            params=params or {},
            duration_s=round(time.perf_counter() - started, 3),
            status=state,
        )


def _panel_error(exc: Exception) -> str:
    """Message court pour l'utilisateur : quota épuisé ou panne du moteur."""
    text = str(exc).lower()
    if "quota" in text or "402" in text or "429" in text:
        return (
            "Quota FLUX gratuit épuisé pour aujourd'hui : la case attend. "
            "Réimprimez-la plus tard (le quota se recharge chaque jour)."
        )
    return "Moteur de diffusion indisponible : réimprimez la case dans quelques minutes."


def apply_generative_style(story: StoryDraft, brief: StoryBrief) -> None:
    """Palette (VAE de palettes) et trame (DCGAN) d'une nouvelle BD.

    Le point de départ dans l'espace latent du VAE est le centre de l'ambiance
    choisie, décalé d'un écart propre au titre : deux BD de même ambiance ont
    des palettes voisines mais différentes.
    """
    seed = zlib.crc32(f"{story.title}|{brief.idea}".encode())
    if story.trame_seed is None:
        story.trame_seed = random.Random(seed).randrange(1_000_000)
    if story.palette_z is None:
        try:
            from storyworld.generative.palette_vae import palette_for

            story.palette_z, story.palette = palette_for(brief.mood, seed)
        except Exception as exc:  # noqa: BLE001 — la palette est un bonus de style
            logger.warning("Palette VAE indisponible : %s", exc)


class RejectedImage(Exception):
    """Toutes les images essayées ont échoué au juge ou au seuil de ressemblance."""

    def __init__(self, info: dict, best: Path):
        super().__init__("images rejetées par le contrôle qualité")
        self.info = info
        self.best = best  # meilleure image obtenue, utilisable comme portrait de référence


def _missing_portraits(story: StoryDraft, panel: PanelDraft) -> list[str]:
    """Personnages de la case sans portrait de référence utilisable."""
    return [
        c.name
        for c in story.characters
        if c.name in panel.personnages
        and not (c.portrait_path and Path(c.portrait_path).exists())
    ]


def _reference_portrait(story: StoryDraft, panel: PanelDraft) -> list[Path]:
    """Portraits des personnages présents dans la case (trois au plus)."""
    return [
        Path(character.portrait_path)
        for character in story.characters
        if character.name in panel.personnages and character.portrait_path
    ][:3]
