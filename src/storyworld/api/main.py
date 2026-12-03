"""Application FastAPI : exposition des services StoryWorld."""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from storyworld.config import Settings
from storyworld.demo import load_demo_story
from storyworld.domain.models import (
    Audience,
    Genre,
    Language,
    Mode,
    Mood,
    Review,
    StoryBrief,
    StoryDraft,
    Style,
)
from storyworld.domain.safety import blocked_terms
from storyworld.domain.validation import repair_story, validate_story
from storyworld.lab.models import VAE, DCGANDiscriminator, DCGANGenerator
from storyworld.lab.train import (
    make_fashion_mnist_loader,
    resolve_device,
    save_dcgan_samples,
    save_vae_samples,
    train_dcgan,
    train_vae,
)
from storyworld.providers.base import ProviderError
from storyworld.providers.registry import build_image_provider, build_text_provider
from storyworld.services.composer import Composer
from storyworld.services.exporter import Exporter
from storyworld.services.prompt_builder import build_review_prompt
from storyworld.services.story_generator import StoryGenerator
from storyworld.storage import Repository, create_session_factory
from storyworld.storage.passwords import hash_password, verify_password

logger = logging.getLogger(__name__)

app = FastAPI(title="StoryWorld AI API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    # Application locale : tout port de localhost (Vite peut changer de port).
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Dépendances
# ---------------------------------------------------------------------------

_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def get_base_repository(settings: Annotated[Settings, Depends(get_settings)]) -> Repository:
    """Base complète, sans filtre de propriétaire (comptes et sessions)."""
    db_path = settings.data_dir / "api.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    session_factory = create_session_factory(db_path)
    return Repository(session_factory)


BaseRepo = Annotated[Repository, Depends(get_base_repository)]


def _token(request: Request) -> str | None:
    """Jeton de l'en-tête ``Authorization: Bearer`` ou du paramètre ``access_token``.

    Le paramètre sert aux liens que le navigateur ouvre seul (PDF, ZIP, trame).
    """
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip() or None
    return request.query_params.get("access_token") or None


def current_user(request: Request, base: BaseRepo) -> dict:
    token = _token(request)
    user = base.user_for_token(token) if token else None
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Connexion requise.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


CurrentUser = Annotated[dict, Depends(current_user)]


def get_repository(user: CurrentUser, base: BaseRepo) -> Repository:
    """Repository limité aux projets de l'utilisateur connecté."""
    return base.for_owner(user["id"])


# ---------------------------------------------------------------------------
# Fichiers médias (images générées) servis au frontend
# ---------------------------------------------------------------------------


def _serve_file(root: Path, relative: str) -> FileResponse:
    """Sert un fichier sous ``root`` en refusant toute sortie du dossier."""
    root = root.resolve()
    target = (root / relative).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        raise HTTPException(status_code=404, detail="Média introuvable")
    return FileResponse(target)


@app.get("/media/{file_path:path}")
def serve_media(
    file_path: str, settings: Annotated[Settings, Depends(get_settings)]
) -> FileResponse:
    return _serve_file(settings.data_dir / "media", file_path)


_GENERATIVE_MEDIA = {"palette_latent_map.png", "screentone_samples.png"}


@app.get("/generative-media/{name}")
def serve_generative_media(name: str):
    """Planches d'échantillons des modèles maison (liste blanche de fichiers)."""
    from storyworld.generative.palette_vae import WEIGHTS

    path = WEIGHTS.parent / name
    if name not in _GENERATIVE_MEDIA or not path.exists():
        raise HTTPException(status_code=404, detail="Fichier introuvable")
    return FileResponse(path)


@app.get("/lab-media/{file_path:path}")
def serve_lab_media(
    file_path: str, settings: Annotated[Settings, Depends(get_settings)]
) -> FileResponse:
    # « demo/ » (démo courte) vit toujours dans data/lab ; le reste suit _lab_dir.
    root = settings.data_dir / "lab" if file_path.startswith("demo/") else _lab_dir(settings)
    return _serve_file(root, file_path)


# ---------------------------------------------------------------------------
# Schémas d'entrée/sortie API
# ---------------------------------------------------------------------------


class ProjectIn(BaseModel):
    title: str
    story: dict


class ProjectOut(BaseModel):
    id: str
    title: str
    status: str
    favori: bool = False
    updated_at: str | None = None
    cover_url: str | None = None
    panels: int = 0
    style: str | None = None


class GenerationIn(BaseModel):
    idea: str = Field(min_length=1, max_length=4000)
    genre: Genre
    style: Style
    audience: Audience
    language: Language = "fr"
    panel_count: int = Field(default=4, ge=1, le=12)
    mode: Mode = "guide"
    mood: Mood = "joyeuse"
    author: str = Field(default="", max_length=120)
    # False : seul le scénario est généré ; l'interface illustre ensuite case par case.
    with_images: bool = True


class StoryIn(BaseModel):
    story: dict


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/v1/engines")
def engines(settings: Annotated[Settings, Depends(get_settings)]):
    """Moteurs configurés, dans l'ordre de la chaîne de secours."""
    from storyworld.providers import quota

    gemini = bool(settings.gemini_api_key)
    cloudflare = bool(settings.cloudflare_account_id and settings.cloudflare_api_token)
    groq, nvidia = bool(settings.groq_api_key), bool(settings.nvidia_api_key)
    pollinations = bool(settings.pollinations_token)
    text = {
        "auto": (["groq"] if groq else []) + (["cloudflare"] if cloudflare else [])
        + (["gemini"] if gemini else []) + ["ollama", "secours"],
    }.get(settings.text_provider, [settings.text_provider])
    image = {
        "auto": (["nvidia"] if nvidia else []) + (["pollinations"] if pollinations else [])
        + (["cloudflare"] if cloudflare else []) + ["flux"],
    }.get(settings.image_provider, [settings.image_provider])
    judge = (
        [f"juge-{n}" for n, on in (("nvidia", nvidia), ("groq", groq),
                                   ("cloudflare", cloudflare), ("gemini", gemini)) if on]
        if settings.panel_judge else []
    )
    return {
        "text": text,
        "image": image,
        "judge": judge,
        "identity": "DINOv2 ViT-S/14 (local)" if settings.identity_check else None,
        "paused": quota.status(),
        "hf_token": bool(settings.hf_token),
        "generative": {
            "palette_vae": "VAE de palettes (espace latent 2D)",
            "screentone_dcgan": "DCGAN de trames (64×64)",
        },
    }


@app.post("/api/v1/engines/resume")
def resume_engines(_user: CurrentUser):
    """Lève les pauses de quota : à utiliser quand un quota est revenu avant l'heure prévue."""
    from storyworld.providers import quota

    quota.reset()
    return {"paused": quota.status()}


# ---------------------------------------------------------------------------
# Conversion chemins disque <-> URLs médias
# ---------------------------------------------------------------------------


def _to_url(path: str | None, media_root: Path) -> str | None:
    if not path:
        return None
    resolved = Path(path).resolve()
    try:
        relative = resolved.relative_to(media_root)
    except ValueError:
        relative = Path(resolved.name)
    return f"/media/{relative.as_posix()}"


def _to_path(url: str | None, media_root: Path) -> str | None:
    """Inverse de ``_to_url`` ; refuse tout chemin hors du dossier médias."""
    if not url or not url.startswith("/media/"):
        return None
    target = (media_root / url.removeprefix("/media/")).resolve()
    return str(target) if target.is_relative_to(media_root) else None


def _story_out(story: StoryDraft, settings: Settings, warnings=None) -> dict:
    media_root = (settings.data_dir / "media").resolve()
    result = story.model_dump()
    for character in result["characters"]:
        character["portrait_url"] = _to_url(character.pop("portrait_path", None), media_root)
    for scene in result["scenes"]:
        for panel in scene["panels"]:
            panel["image_url"] = _to_url(panel.pop("image_path", None), media_root)
    if warnings is not None:
        result["warnings"] = warnings
    return result


def _story_in(data: dict, settings: Settings) -> StoryDraft:
    media_root = (settings.data_dir / "media").resolve()
    data = json.loads(json.dumps(data))  # copie profonde
    for character in data.get("characters", []):
        character["portrait_path"] = _to_path(character.pop("portrait_url", None), media_root)
    for scene in data.get("scenes", []):
        for panel in scene.get("panels", []):
            panel["image_path"] = _to_path(panel.pop("image_url", None), media_root)
    try:
        return StoryDraft.model_validate(data)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Histoire invalide : {exc}") from exc


def _provider_message(exc: Exception) -> str:
    """Traduit une erreur de fournisseur en message clair pour l'utilisateur."""
    text = str(exc)
    if "quota journalier" in text or "per day" in text:
        return (
            "Quota journalier gratuit Gemini épuisé sur tous les modèles. Réessayez "
            "demain, utilisez une autre clé API, ou ouvrez la planche de démonstration."
        )
    if "429" in text or "RESOURCE_EXHAUSTED" in text:
        return (
            "Quota gratuit Gemini atteint (15 requêtes par minute). Patientez une "
            "minute puis relancez, ou ouvrez la planche de démonstration."
        )
    if "503" in text or "UNAVAILABLE" in text:
        return "Gemini est momentanément surchargé. Relancez dans quelques instants."
    return f"Le fournisseur de génération a échoué : {text}"


def _check_safe(*texts: str) -> None:
    found = blocked_terms(" ".join(texts))
    if found:
        raise HTTPException(
            status_code=400,
            detail=(
                "Contenu refusé par le filtre de sécurité (" + ", ".join(found) + "). "
                "Reformulez l'idée pour un public tous âges."
            ),
        )


def _warnings(story: StoryDraft, settings: Settings) -> list[dict]:
    return [
        {"code": i.code, "message": i.message, "panel_index": i.panel_index}
        for i in validate_story(story, settings)
    ]


def _generator(settings: Settings, repo: Repository) -> StoryGenerator:
    try:
        return StoryGenerator(
            build_text_provider(settings), build_image_provider(settings), repo, settings
        )
    except ProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Projets : bibliothèque, édition, versions
# ---------------------------------------------------------------------------

class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=200)


def _email(raw: str) -> str:
    email = raw.strip().lower()
    local, _, domain = email.partition("@")
    if not local or "." not in domain or " " in email:
        raise HTTPException(status_code=422, detail="Adresse email invalide.")
    return email


@app.post("/api/v1/auth/register", status_code=status.HTTP_201_CREATED)
def register(payload: Credentials, base: BaseRepo):
    email = _email(payload.email)
    user_id = base.create_user(email, hash_password(payload.password))
    if user_id is None:
        raise HTTPException(status_code=409, detail="Un compte existe déjà avec cet email.")
    return {"token": base.open_session(user_id), "user": {"id": user_id, "email": email}}


@app.post("/api/v1/auth/login")
def login(payload: Credentials, base: BaseRepo):
    # shortcut: pas de limitation des essais ; à ajouter si l'application est exposée en ligne.
    user = base.get_user_by_email(_email(payload.email))
    if user is None or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Email ou mot de passe incorrect.")
    return {"token": base.open_session(user["id"]), "user": {"id": user["id"], "email": user["email"]}}


@app.get("/api/v1/auth/me")
def me(user: CurrentUser):
    return user


@app.post("/api/v1/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, user: CurrentUser, base: BaseRepo):
    base.close_session(_token(request))


Repo = Annotated[Repository, Depends(get_repository)]
_SAVE_LOCK = threading.Lock()
Conf = Annotated[Settings, Depends(get_settings)]


@app.get("/api/v1/projects", response_model=list[ProjectOut])
def list_projects(repo: Repo, settings: Conf):
    media_root = (settings.data_dir / "media").resolve()
    projects = repo.list_projects()
    for project in projects:
        project["cover_url"] = _to_url(project.pop("cover_path"), media_root)
    return projects


@app.post("/api/v1/projects", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectIn, repo: Repo):
    try:
        story = StoryDraft.model_validate(payload.story)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Histoire invalide : {exc}") from exc
    project_id = repo.save_project(story)
    return {"id": project_id, "title": payload.title, "status": "draft"}


@app.get("/api/v1/projects/{project_id}")
def get_project(project_id: str, repo: Repo, settings: Conf):
    story = _get_story_or_404(repo, project_id)
    return _story_out(story, settings, _warnings(story, settings))


@app.put("/api/v1/projects/{project_id}")
def update_project(project_id: str, payload: StoryIn, repo: Repo, settings: Conf):
    """Enregistre les modifications de l'utilisateur (texte, ordre, favoris, style)."""
    _get_story_or_404(repo, project_id)
    story = repair_story(_story_in(payload.story, settings), settings)
    texts = [p.dialogue for p in story.panels()] + [p.description_visuelle for p in story.panels()]
    _check_safe(story.title, *texts)
    repo.update_project(project_id, story, label="modification")
    return _story_out(story, settings, _warnings(story, settings))


@app.delete("/api/v1/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: str, repo: Repo):
    if not repo.delete_project(project_id):
        raise HTTPException(status_code=404, detail="Projet introuvable")


@app.post("/api/v1/projects/{project_id}/duplicate", response_model=ProjectOut)
def duplicate_project(project_id: str, repo: Repo):
    new_id = repo.duplicate_project(project_id)
    if new_id is None:
        raise HTTPException(status_code=404, detail="Projet introuvable")
    story = repo.get_project(new_id)
    return {"id": new_id, "title": story.title, "status": "draft"}


@app.get("/api/v1/projects/{project_id}/versions")
def list_versions(project_id: str, repo: Repo):
    _get_story_or_404(repo, project_id)
    return repo.list_versions(project_id)


@app.post("/api/v1/projects/{project_id}/versions/{version_id}/restore")
def restore_version(project_id: str, version_id: str, repo: Repo, settings: Conf):
    story = repo.restore_version(project_id, version_id)
    if story is None:
        raise HTTPException(status_code=404, detail="Version introuvable")
    return _story_out(story, settings, _warnings(story, settings))


# ---------------------------------------------------------------------------
# Génération : scénario, portraits, case par case, révision, démo
# ---------------------------------------------------------------------------


@app.post("/api/v1/generate", response_model=dict)
def generate_story(payload: GenerationIn, repo: Repo, settings: Conf):
    _check_safe(payload.idea)
    brief = StoryBrief(**payload.model_dump(exclude={"with_images"}))
    generator = _generator(settings, repo)
    try:
        story = generator.generate(brief, with_images=payload.with_images)
    except ProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=_provider_message(exc)
        ) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    # Les problèmes restants sont des avertissements : l'histoire n'est jamais perdue.
    warnings = _warnings(story, settings)
    engine = getattr(generator.text_provider, "last_engine", None)
    if engine in ("ollama", "secours"):
        warnings.insert(0, {
            "code": "moteur_secours",
            "message": (
                "Moteurs de texte en ligne indisponibles (quota) : scénario écrit par "
                "Ollama, le modèle local, plus simple. Relancez plus tard pour mieux."
                if engine == "ollama"
                else "Aucun moteur de texte disponible (quotas atteints, Ollama arrêté) : "
                "scénario d'exemple de secours, sans rapport avec votre idée. Relancez plus tard."
            ),
            "panel_index": None,
        })
    return _story_out(story, settings, warnings)


def _check_image_quota(repo: Repository, project_id: str, settings: Settings) -> None:
    if repo.count_images(project_id) >= settings.max_images_per_project:
        raise HTTPException(
            status_code=429,
            detail=(
                f"Limite de {settings.max_images_per_project} images atteinte pour ce "
                "projet (quota et coût des API)."
            ),
        )


@app.post("/api/v1/projects/{project_id}/portraits")
def generate_portraits(project_id: str, repo: Repo, settings: Conf):
    story = _get_story_or_404(repo, project_id)
    _check_image_quota(repo, project_id, settings)
    _generator(settings, repo).generate_portraits(story)
    repo.update_project(project_id, story, label="portraits", snapshot=False)
    return _story_out(story, settings)


@app.post("/api/v1/projects/{project_id}/panels/{numero}/generate")
def generate_panel(
    project_id: str, numero: int, repo: Repo, settings: Conf, new_version: bool = True
):
    """Illustre ou régénère une seule case sans toucher au reste du projet."""
    _check_image_quota(repo, project_id, settings)
    try:
        story, panel = _print_panel(repo, settings, project_id, numero, new_version)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"Case {numero} introuvable") from exc
    result = _story_out(story, settings)
    result["panel"] = next(
        p for scene in result["scenes"] for p in scene["panels"] if p["numero"] == panel.numero
    )
    return result


def _print_panel(repo: Repository, settings: Settings, project_id: str, numero: int,
                 new_version: bool):
    """Dessine une case puis l'enregistre seule dans le projet relu (KeyError si absente)."""
    story = _get_story_or_404(repo, project_id)
    panel = _generator(settings, repo).generate_panel(story, numero, new_version=new_version)
    # Plusieurs cases s'impriment en parallèle : on relit le projet et on ne
    # remplace que cette case, sous verrou, pour ne perdre aucune autre image.
    with _SAVE_LOCK:
        fresh = _get_story_or_404(repo, project_id)
        for scene in fresh.scenes:
            for index, item in enumerate(scene.panels):
                if item.numero == panel.numero:
                    scene.panels[index] = panel
        # Portraits créés à la volée par cette case : ne pas les perdre.
        drawn = {c.name: c.portrait_path for c in story.characters if c.portrait_path}
        for character in fresh.characters:
            if not character.portrait_path and drawn.get(character.name):
                character.portrait_path = drawn[character.name]
        repo.update_project(project_id, fresh, label=f"case {numero}", snapshot=new_version)
    return fresh, panel


# -- Impression en arrière-plan : elle continue si l'onglet est fermé ------------

_JOBS: dict[str, dict] = {}
_JOBS_LOCK = threading.Lock()


def _job(project_id: str) -> dict:
    with _JOBS_LOCK:
        job = dict(_JOBS.get(project_id) or {"active": False, "stage": "idle"})
        job["running"] = list(job.get("running", []))
        return job


def _run_print(repo: Repository, settings: Settings, project_id: str, numbers: list[int],
               new_version: bool) -> None:
    def update(**fields) -> None:
        with _JOBS_LOCK:
            _JOBS[project_id].update(fields)

    try:
        _check_image_quota(repo, project_id, settings)
        story = _get_story_or_404(repo, project_id)
        _generator(settings, repo).generate_portraits(story)
        with _SAVE_LOCK:
            fresh = _get_story_or_404(repo, project_id)
            portraits = {c.name: c.portrait_path for c in story.characters}
            for character in fresh.characters:
                character.portrait_path = character.portrait_path or portraits.get(character.name)
            repo.update_project(project_id, fresh, label="portraits", snapshot=False)
        update(stage="panels")
        queue = list(numbers)

        def press() -> None:
            while True:
                with _JOBS_LOCK:
                    if not queue:
                        return
                    numero = queue.pop(0)
                    _JOBS[project_id]["running"].append(numero)
                try:
                    _print_panel(repo, settings, project_id, numero, new_version)
                except Exception as exc:  # noqa: BLE001 — une case ratée n'arrête pas les autres
                    logger.warning("Case %s non imprimée : %s", numero, exc)
                with _JOBS_LOCK:
                    _JOBS[project_id]["running"].remove(numero)
                    _JOBS[project_id]["done"] += 1

        workers = [threading.Thread(target=press, daemon=True) for _ in range(3)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()
    except Exception as exc:  # noqa: BLE001 — l'erreur est rapportée à l'interface
        update(error=getattr(exc, "detail", None) or str(exc))
    finally:
        update(active=False, stage="done")


class PrintIn(BaseModel):
    new_version: bool = False
    only_pending: bool = False


@app.post("/api/v1/projects/{project_id}/print")
def start_print(project_id: str, repo: Repo, settings: Conf, payload: PrintIn | None = None):
    """Lance portraits + cases sur le serveur ; l'interface suit avec GET /print."""
    payload = payload or PrintIn()
    story = _get_story_or_404(repo, project_id)
    numbers = [
        p.numero for p in story.panels()
        if not payload.only_pending or p.status == "error" or not p.image_path
    ]
    with _JOBS_LOCK:
        if not (_JOBS.get(project_id) or {}).get("active"):
            _JOBS[project_id] = {
                "active": True, "stage": "portraits", "total": len(numbers), "done": 0,
                "running": [], "error": None,
            }
            threading.Thread(
                target=_run_print,
                args=(repo, settings, project_id, numbers, payload.new_version),
                daemon=True,
            ).start()
    return {"job": _job(project_id), "story": _story_out(story, settings)}


@app.get("/api/v1/projects/{project_id}/print")
def print_status(project_id: str, repo: Repo, settings: Conf):
    """Progression de l'impression et état à jour de la planche."""
    story = _get_story_or_404(repo, project_id)
    return {"job": _job(project_id), "story": _story_out(story, settings)}


@app.post("/api/v1/projects/{project_id}/review", response_model=Review)
def review_project(project_id: str, repo: Repo, settings: Conf):
    """Assistant de révision : propositions à accepter ou refuser (BF-25)."""
    story = _get_story_or_404(repo, project_id)
    language = story.brief.language if story.brief else "fr"
    slim = {
        "title": story.title,
        "synopsis": story.synopsis,
        "cases": [
            {"numero": p.numero, "dialogue": p.dialogue, "description_visuelle": p.description_visuelle}
            for p in story.panels()
        ],
    }
    prompt = build_review_prompt(json.dumps(slim, ensure_ascii=False), language)
    try:
        raw = build_text_provider(settings).generate_json(prompt, Review)
        review = Review.model_validate(raw)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=_provider_message(exc)) from exc
    numeros = {p.numero for p in story.panels()}
    review.suggestions = [
        s for s in review.suggestions
        if s.panel_numero in numeros and not blocked_terms(s.proposition)
    ]
    return review


@app.post("/api/v1/demo")
def load_demo(repo: Repo, settings: Conf):
    """Charge le projet de démonstration pré-généré (réseau ou quota indisponible)."""
    story = load_demo_story(settings.data_dir / "media" / "demo")
    story.project_id = repo.save_project(story)
    return _story_out(story, settings, [])


# ---------------------------------------------------------------------------
# Modèles génératifs maison : VAE de palettes, DCGAN de trames
# ---------------------------------------------------------------------------


class PaletteIn(BaseModel):
    z: list[float] = Field(min_length=2, max_length=2)


@app.get("/api/v1/generative/palette-map")
def palette_map():
    """Carte de l'espace latent 2D du VAE : une palette décodée par point de la grille."""
    from storyworld.generative.palette_vae import latent_map

    return latent_map()


@app.post("/api/v1/projects/{project_id}/palette")
def set_palette(project_id: str, payload: PaletteIn, repo: Repo, settings: Conf):
    """Déplace la BD dans l'espace latent : le décodeur du VAE donne la nouvelle palette."""
    from storyworld.generative.palette_vae import decode

    z = [max(-3.0, min(3.0, round(v, 3))) for v in payload.z]
    with _SAVE_LOCK:
        story = _get_story_or_404(repo, project_id)
        story.palette_z, story.palette = z, decode(z)
        repo.update_project(project_id, story, label="palette", snapshot=False)
    return _story_out(story, settings)


@app.post("/api/v1/projects/{project_id}/trame")
def reroll_trame(project_id: str, repo: Repo, settings: Conf):
    """Nouveau vecteur de bruit z pour le DCGAN : nouvelle trame de couverture."""
    import random

    with _SAVE_LOCK:
        story = _get_story_or_404(repo, project_id)
        story.trame_seed = random.randrange(1_000_000)
        repo.update_project(project_id, story, label="trame", snapshot=False)
    return _story_out(story, settings)


@app.get("/api/v1/projects/{project_id}/trame.png")
def trame_png(project_id: str, repo: Repo, w: int = 512, h: int = 512):
    """Texture générée par le DCGAN, teintée avec la palette du VAE."""
    from storyworld.generative.screentone_gan import texture_png

    story = _get_story_or_404(repo, project_id)
    ink, paper = trame_colors(story)
    try:
        png = texture_png(
            story.trame_seed or 0, size=(max(64, min(w, 1600)), max(64, min(h, 1600))),
            ink=ink, paper=paper,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return Response(png, media_type="image/png", headers={"Cache-Control": "max-age=3600"})


def trame_colors(story: StoryDraft) -> tuple[str, str]:
    """Encre = 2e couleur la plus sombre de la palette, papier = la plus claire."""
    if len(story.palette) >= 2:
        return story.palette[1], story.palette[-1]
    return "#1f1a17", "#f4efe6"


@app.get("/api/v1/stats")
def generation_stats(repo: Repo):
    """Durée moyenne et taux d'échec des générations (évaluation)."""
    return repo.generation_stats()


# ---------------------------------------------------------------------------
# Export PDF / images
# ---------------------------------------------------------------------------


def _panel_images(story: StoryDraft) -> dict[int, Path]:
    images: dict[int, Path] = {}
    for index, panel in enumerate(story.panels(), start=1):
        if panel.image_path:
            path = Path(panel.image_path)
            if path.exists():
                images[index] = path
    return images


def _safe_filename(title: str) -> str:
    cleaned = "".join(
        char if char.isalnum() or char in ("-", "_") else "-" for char in title
    ).strip("-")
    return cleaned or "storyworld"


def _get_story_or_404(repo: Repository, project_id: str) -> StoryDraft:
    story = repo.get_project(project_id)
    if story is None:
        raise HTTPException(status_code=404, detail="Projet introuvable")
    return story


@app.get("/api/v1/projects/{project_id}/export/pdf")
def export_project_pdf(project_id: str, repo: Repo, settings: Conf):
    story = _get_story_or_404(repo, project_id)
    export_dir = settings.data_dir / "exports" / project_id

    pages = Composer().compose_story(story, _panel_images(story), export_dir)
    pdf_path = Exporter().export_pdf(story, pages, export_dir / "story.pdf")
    repo.log_export(project_id, "pdf", str(pdf_path))

    return FileResponse(
        pdf_path,
        media_type="application/pdf",
        filename=f"{_safe_filename(story.title)}.pdf",
    )


@app.get("/api/v1/projects/{project_id}/export/images")
def export_project_images(project_id: str, repo: Repo, settings: Conf):
    story = _get_story_or_404(repo, project_id)
    export_dir = settings.data_dir / "exports" / project_id

    zip_path = Exporter().export_png_zip(
        story, _panel_images(story), export_dir / "images.zip"
    )
    repo.log_export(project_id, "zip", str(zip_path))
    return FileResponse(
        zip_path,
        media_type="application/zip",
        filename=f"{_safe_filename(story.title)}-images.zip",
    )


# ---------------------------------------------------------------------------
# Laboratoire VAE / DCGAN
# ---------------------------------------------------------------------------


class LabTrainIn(BaseModel):
    epochs: int = 1
    limit_batches: int = 10
    batch_size: int = 32
    latent_dim: int = 16


def _diffusion_samples(repo: Repository, media_root: Path, limit: int = 2) -> list[str]:
    """Dernières cases réellement dessinées par un modèle de diffusion (FLUX)."""
    found = []
    for item in repo.list_projects()[:20]:
        story = repo.get_project(item["id"])
        for panel in story.panels() if story else []:
            path = Path(panel.image_path) if panel.image_path else None
            if panel.moteur.startswith("FLUX") and path and path.exists():
                found.append(path)
    found.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    return [_to_url(str(path), media_root) for path in found[:limit]]


# Entraînement de référence (15 epochs) versionné : affiché sur une installation neuve.
REFERENCE_LAB = Path(__file__).resolve().parents[3] / "docs" / "evaluation"


def _lab_dir(settings: Settings) -> Path:
    """Résultats du Laboratoire : ceux de cette machine, sinon ceux de référence du dépôt."""
    local = settings.data_dir / "lab"
    if (local / "vae_history.json").exists() or not REFERENCE_LAB.exists():
        return local
    return REFERENCE_LAB


def _lab_samples(settings: Settings, repo: Repository) -> dict:
    lab_dir = _lab_dir(settings)
    vae_samples = {
        "reconstructions": "/lab-media/vae_reconstructions.png",
        "interpolation": "/lab-media/vae_interpolation.png",
    }
    vae_available = all((lab_dir / Path(url).name).exists() for url in vae_samples.values())

    dcgan_samples = {"samples": "/lab-media/dcgan_samples.png"}
    dcgan_available = (lab_dir / "dcgan_samples.png").exists()

    media_root = (settings.data_dir / "media").resolve()
    recent = _diffusion_samples(repo, media_root)
    from storyworld.generative.palette_vae import WEIGHTS

    in_app = _read_json(WEIGHTS.parent / "history.json") or {}
    return {
        "in_app": {
            "palette_vae": {
                "history": in_app.get("palette_vae"),
                "map": "/generative-media/palette_latent_map.png",
            },
            "screentone_dcgan": {
                "history": in_app.get("screentone_dcgan"),
                "samples": "/generative-media/screentone_samples.png",
            },
        },
        "diffusion": {
            "available": bool(recent),
            "provider": settings.image_provider,
            "samples": recent,
        },
        "vae": {
            "available": vae_available,
            "samples": vae_samples if vae_available else {},
            "history": _read_json(lab_dir / "vae_history.json"),
        },
        "dcgan": {
            "available": dcgan_available,
            "samples": dcgan_samples if dcgan_available else {},
            "history": _read_json(lab_dir / "dcgan_history.json"),
        },
    }


def _read_json(path: Path) -> dict | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


@app.get("/api/v1/lab/status")
def lab_status(settings: Annotated[Settings, Depends(get_settings)], repo: Repo):
    return _lab_samples(settings, repo)


@app.post("/api/v1/lab/train/{model}")
def lab_train(
    model: Literal["vae", "dcgan"],
    settings: Annotated[Settings, Depends(get_settings)],
    _user: CurrentUser,
    payload: LabTrainIn | None = None,
):
    payload = payload or LabTrainIn()
    # Démo courte dans un sous-dossier : elle n'écrase jamais l'entraînement complet.
    lab_dir = settings.data_dir / "lab" / "demo"
    lab_dir.mkdir(parents=True, exist_ok=True)

    epochs = max(1, min(payload.epochs, 3))
    limit_batches = max(1, min(payload.limit_batches, 200))
    batch_size = max(4, min(payload.batch_size, 256))
    latent_dim = max(2, min(payload.latent_dim, 128))

    loader = make_fashion_mnist_loader(
        settings.data_dir / "fashion_mnist", batch_size=batch_size
    )
    device = resolve_device("auto")

    if model == "vae":
        vae = VAE(latent_dim=latent_dim)
        history = train_vae(
            vae,
            loader,
            epochs=epochs,
            device=device,
            limit_batches=limit_batches,
            checkpoint_path=lab_dir / "vae.pt",
        )
        samples = save_vae_samples(vae, loader, lab_dir, device)
        history_path = lab_dir / "vae_history.json"
        sample_urls = {
            "reconstructions": "/lab-media/demo/vae_reconstructions.png",
            "interpolation": "/lab-media/demo/vae_interpolation.png",
        }
    else:
        generator = DCGANGenerator(latent_dim=latent_dim)
        discriminator = DCGANDiscriminator()
        history = train_dcgan(
            generator,
            discriminator,
            loader,
            epochs=epochs,
            device=device,
            limit_batches=limit_batches,
            checkpoint_path=lab_dir / "dcgan.pt",
        )
        samples = {"samples": save_dcgan_samples(generator, lab_dir, device)}
        history_path = lab_dir / "dcgan_history.json"
        sample_urls = {"samples": "/lab-media/demo/dcgan_samples.png"}

    history_path.write_text(json.dumps(history, indent=2), encoding="utf-8")
    return {
        "model": model,
        "device": device,
        "history": history,
        "samples": sample_urls,
        "files": {name: str(path) for name, path in samples.items()},
    }
