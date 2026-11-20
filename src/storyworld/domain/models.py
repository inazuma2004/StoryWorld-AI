"""Modèles de domaine : structures de données du projet StoryWorld AI."""

from typing import Literal

from pydantic import BaseModel, Field

Genre = Literal["aventure", "fantastique", "science-fiction", "comedie", "educatif"]
Style = Literal["manga", "cartoon", "aquarelle", "comics"]
Audience = Literal["enfant", "adolescent", "adulte"]
Language = Literal["fr", "en", "ar"]
Mode = Literal["express", "guide", "educatif", "adaptation"]
Mood = Literal["joyeuse", "mysterieuse", "epique", "dramatique"]
PanelStatus = Literal["pending", "generated", "error"]


class StoryBrief(BaseModel):
    idea: str = Field(min_length=1)
    genre: Genre
    style: Style
    audience: Audience
    language: Language
    panel_count: int = Field(ge=1, le=12)
    mode: Mode = "guide"
    mood: Mood = "joyeuse"
    author: str = ""


class CharacterDraft(BaseModel):
    name: str = Field(min_length=1)
    age: str = ""
    # Apparence physique stable (genre, morphologie, peau, cheveux, visage) :
    # reprise mot pour mot dans chaque prompt d'image pour la cohérence (BF-22).
    apparence: str = ""
    role: str = Field(min_length=1)
    personnalite: str = Field(min_length=1)
    vetements: str = Field(min_length=1)
    couleurs: str = Field(min_length=1)
    attributs_distinctifs: str = Field(min_length=1)
    # Même fiche en anglais, courte : l'encodeur de texte de FLUX (T5) lit l'anglais.
    look_en: str = ""
    portrait_path: str | None = None


class PanelDraft(BaseModel):
    numero: int = Field(ge=1)
    description_visuelle: str = Field(min_length=1)
    cadrage: str = ""
    dialogue: str
    personnages: list[str] = Field(default_factory=list)
    status: PanelStatus = "pending"
    image_path: str | None = None
    version: int = 1
    favori: bool = False
    # Côté du personnage qui parle : place la bulle et le locuteur dans l'image.
    bulle: Literal["gauche", "droite"] | None = None
    # Note /10 donnée par l'auto-critique visuelle (gemini-svg), si disponible.
    note_ia: int | None = None
    # Description de la case en anglais pour le modèle de diffusion.
    visual_en: str = ""
    # Moteur qui a produit l'image (ex. « FLUX.1-Kontext-dev », « gemini-svg »).
    moteur: str = ""
    # Raison du dernier échec d'illustration (ex. quota FLUX épuisé), vide sinon.
    erreur: str = ""
    # Ressemblance des personnages à leur portrait de référence (0-100), mesurée par le juge.
    ressemblance: int | None = None
    # Similarité DINOv2 (cosinus) entre les personnages de la case et leurs portraits.
    identite: float | None = None


class SceneDraft(BaseModel):
    numero: int = Field(ge=1)
    description: str = Field(min_length=1)
    ambiance: str = ""
    panels: list[PanelDraft] = Field(min_length=1)


class StoryDraft(BaseModel):
    title: str = Field(min_length=1)
    synopsis: str = Field(min_length=1)
    debut: str = ""
    developpement: str = ""
    conclusion: str = ""
    characters: list[CharacterDraft] = Field(min_length=1)
    scenes: list[SceneDraft] = Field(min_length=1)
    project_id: str | None = None
    brief: StoryBrief | None = None
    favori: bool = False
    # Point choisi dans l'espace latent 2D du VAE de palettes, et palette décodée.
    palette_z: list[float] | None = None
    palette: list[str] = Field(default_factory=list)
    # Graine du vecteur de bruit du DCGAN de trames (fond de couverture et de planche).
    trame_seed: int | None = None

    def panels(self) -> list[PanelDraft]:
        """Cases dans l'ordre de lecture."""
        return [panel for scene in self.scenes for panel in scene.panels]


class Suggestion(BaseModel):
    """Proposition de l'assistant de révision (BF-25)."""

    panel_numero: int = Field(ge=1)
    champ: Literal["dialogue", "description_visuelle"]
    proposition: str = Field(min_length=1)
    raison: str = ""


class Review(BaseModel):
    suggestions: list[Suggestion] = Field(default_factory=list)
