"""Construction de prompts déterministes pour le LLM."""

from __future__ import annotations

import json

from storyworld.domain.models import (
    CharacterDraft,
    PanelDraft,
    SceneDraft,
    StoryBrief,
    Style,
)

LANGUAGE_NAMES = {"fr": "français", "en": "anglais", "ar": "arabe"}

MODE_RULES = {
    "express": "Mode express : histoire simple et directe, une case par scène.",
    "guide": "Mode guidé : respecte fidèlement chaque paramètre du brief.",
    "educatif": (
        "Mode éducatif : l'histoire explique clairement le concept de l'idée "
        "(définition, exemple concret, morale ou récapitulatif dans la conclusion)."
    ),
    "adaptation": (
        "Mode adaptation : l'IDEE est un texte fourni par l'utilisateur ; adapte-le "
        "fidèlement en BD sans inventer d'intrigue étrangère au texte."
    ),
}

STYLE_GUIDES = {
    "manga": (
        "style manga japonais : encrage noir net et fin, grands yeux expressifs, "
        "trames de points pour les ombres, lignes de vitesse pour l'action, "
        "couleurs posées en aplats"
    ),
    "cartoon": (
        "style cartoon : formes rondes et simplifiées, contours épais réguliers, "
        "couleurs vives et saturées, expressions exagérées"
    ),
    "aquarelle": (
        "style aquarelle : dégradés doux et transparents, contours fins ou absents, "
        "palette pastel, taches de couleur superposées"
    ),
    "comics": (
        "style comics américain : encrage épais et contrasté, ombres noires franches, "
        "trame halftone, cadrages dynamiques, couleurs primaires"
    ),
}

MOOD_GUIDES = {
    "joyeuse": "ambiance joyeuse, lumière chaude, couleurs saturées",
    "mysterieuse": "ambiance mystérieuse, ombres profondes, brume, contre-jour",
    "epique": "ambiance épique, plan large, contre-plongée, ciel dramatique",
    "dramatique": "ambiance dramatique, contrastes forts, cadrage serré",
}


def build_story_prompt(brief: StoryBrief, schema: dict) -> str:
    """Génère le prompt envoyé au LLM pour produire un storyboard structuré."""
    schema_json = json.dumps(schema, indent=2, ensure_ascii=False)
    language = LANGUAGE_NAMES.get(brief.language, brief.language)
    return f"""Tu es un scénariste et storyboarder de bande dessinée primé. Génère un
storyboard en {language}, prêt à être illustré case par case.

IDEE : {brief.idea}
GENRE : {brief.genre}
STYLE VISUEL : {brief.style}
PUBLIC CIBLE : {brief.audience}
AMBIANCE : {brief.mood}
LANGUE : {brief.language}
NOMBRE DE CASES : {brief.panel_count}

Règles de récit :
- {MODE_RULES.get(brief.mode, MODE_RULES["guide"])}
- Arc complet : une accroche dès la case 1, un élément déclencheur, une tension
  ou un obstacle, puis une résolution satisfaisante dans la dernière case.
- debut, developpement, conclusion : une ou deux phrases chacun.
- 1 à 3 personnages, chacun avec un nom mémorable et une silhouette distincte.
- Chaque dialogue : réplique naturelle et vivante, au maximum 120 caractères,
  prononcée par un personnage présent dans la case. Uniquement les paroles : ni
  nom du locuteur, ni guillemets, ni indication de jeu entre parenthèses.

Fiches personnages (cohérence visuelle, très important) :
- "apparence" : genre, âge apparent, morphologie, couleur de peau, coiffure et
  couleur des cheveux, forme du visage, yeux, signes particuliers
  (ex. « fille de 12 ans, mince, peau mate, cheveux noirs bouclés en couettes,
  visage rond, grands yeux marron, taches de rousseur »). Pour un robot ou un
  animal : forme, matière, taille, couleurs exactes.
- "vetements", "couleurs", "attributs_distinctifs" : précis et constants,
  jamais contradictoires avec l'apparence.
- "look_en" : la même fiche visuelle EN ANGLAIS, en 30 mots au plus (genre, âge,
  peau, cheveux, tenue, couleurs, accessoire), pour le modèle de diffusion.

Découpage (mise en scène) :
- Exactement {brief.panel_count} cases au total, numérotées de 1 à {brief.panel_count} dans l'ordre de lecture.
- "cadrage" : varie les plans (plan large d'établissement, plan moyen, gros plan
  sur une émotion, plongée ou contre-plongée pour l'action).
- "description_visuelle" : lieu, moment, lumière, action, expression des visages
  et position de chaque personnage (à gauche ou à droite). Jamais de texte écrit.
- "bulle" : "gauche" ou "droite", le côté où se trouve le personnage qui parle ;
  place ce personnage de ce côté dans la description visuelle.
- Les noms dans "personnages" d'une case doivent exister dans la liste des personnages.
- "visual_en" : la description visuelle de la case EN ANGLAIS, en 40 mots au
  plus (action, lieu, lumière, expressions, position des personnages), sans dialogue.

Contraintes :
- Réponds UNIQUEMENT avec un JSON valide, sans texte avant ni après.
- Respecte le schéma JSON suivant : {schema_json}
- Les images ne doivent JAMAIS contenir de texte : le texte sera ajouté en bulles séparément.
- Contenu adapté au public {brief.audience} : aucune violence explicite ni contenu choquant.
- Laisse vides ou absents : project_id, brief, image_path, portrait_path, status, version, favori, note_ia, moteur, palette, palette_z, trame_seed.
- Langue de sortie : {brief.language}.
""".strip()


def build_image_prompt(
    scene: SceneDraft,
    character: CharacterDraft | list[CharacterDraft],
    style: Style,
    panel_index: int,
    panel: PanelDraft | None = None,
    mood: str = "",
) -> str:
    """Génère le prompt pour l'illustration d'une case (modèle de diffusion).

    Le prompt inclut la description de la scène, la description visuelle de la
    case, la fiche du personnage pour cohérence visuelle, le style artistique,
    et un negative prompt interdisant le texte dans l'image (les bulles sont
    composées séparément).

    ``panel`` permet de transmettre directement la case à illustrer : la
    numérotation peut être globale à l'histoire, donc ``panel_index`` seul ne
    suffit pas à retrouver la bonne case dans une scène.
    """
    style_guide = STYLE_GUIDES.get(style, f"style {style}")

    if panel is None:
        panel = next(
            (item for item in scene.panels if item.numero == panel_index), None
        )
    if panel is None:
        position = min(max(panel_index, 1), len(scene.panels)) - 1
        panel = scene.panels[position]

    numero = panel.numero
    characters = character if isinstance(character, list) else [character]
    present = [c for c in characters if c.name in panel.personnages] or characters[:1]
    sheets = "\n".join(_character_sheet(c) for c in present)
    ambiance = MOOD_GUIDES.get(mood, mood) or scene.ambiance
    side = panel.bulle or "gauche"
    staging = (
        f"- Le personnage qui parle est du côté {side} de l'image ; laisse le quart "
        f"supérieur {side} assez dégagé (ciel, mur, fond simple) : une bulle y sera posée."
        if panel.dialogue.strip()
        else "- Pas de dialogue : la composition peut occuper toute la case."
    )
    return f"""Illustration de bande dessinée, case {numero}.

SCENE : {scene.description}
CASE {numero} : {panel.description_visuelle}
CADRAGE : {panel.cadrage or "plan moyen"}

PERSONNAGES (fiches de référence, à respecter à l'identique) :
{sheets}

STYLE : {style_guide}
AMBIANCE : {ambiance or "fidèle à la scène"}

Règles :
- Respecte exactement la description de la case et le cadrage.
- Chaque personnage correspond à sa fiche : même genre, même visage, même coiffure,
  même couleur de peau, même tenue et mêmes couleurs que dans toutes les autres cases.
{staging}
- Visages expressifs, poses lisibles, décor détaillé en trois plans (avant-plan,
  personnages, arrière-plan), éclairage cohérent avec l'ambiance.
- Pas de texte, pas de bulles, pas de lettres, pas de mots dans l'image : le texte est ajouté séparément en bulles.

Negative prompt : texte, écriture, lettres, mots, bulles de dialogue, sous-titres, watermark, signature, flou, déformation.
""".strip()


def build_svg_prompt(image_prompt: str, size: tuple[int, int]) -> str:
    """Transforme un prompt d'illustration en demande de dessin vectoriel SVG.

    Le modèle doit produire un SVG autonome (formes, aplats, contours) : il
    sera ensuite nettoyé puis rendu en PNG, sans aucune balise de texte.
    """
    width, height = size
    return f"""Tu es illustrateur de bande dessinée. Dessine la case ci-dessous et
réponds UNIQUEMENT avec le code SVG (aucun texte autour, pas de bloc markdown).

ILLUSTRATION DEMANDÉE :
{image_prompt}

QUALITÉ ATTENDUE (illustration professionnelle, pas un pictogramme) :
- Décor riche et détaillé : au moins 60 formes, profondeur en trois plans,
  perspective, éléments de contexte du lieu (architecture, végétation, objets).
  Si la demande impose un fond simple, concentre ce détail sur le personnage.
- Personnages bien proportionnés et reconnaissables : visage complet (yeux avec
  reflets, sourcils, bouche expressive), mains, vêtements avec plis et ombres.
- Lumière : une source cohérente, ombres et reflets en aplats plus sombres et
  plus clairs, dégradés linéaires ou radiaux pour le ciel et les volumes.
- Palette harmonieuse de 6 à 10 couleurs accordée à l'ambiance.

MÉTHODE :
- Commence le SVG par un commentaire <!-- PLAN : ... --> qui fixe la composition :
  ligne d'horizon, position et taille (en pixels) de chaque personnage, source de
  lumière, zone laissée libre pour la bulle. Dessine ensuite en respectant ce plan,
  de l'arrière-plan vers l'avant-plan.
- Vérifie avant de finir : aucun trait isolé ou forme parasite, aucune ligne fine
  décorative qui traverse l'image (pas de rayons ni de lignes de vitesse en fond),
  aucun personnage coupé par erreur, visages complets, aucune lettre ni chiffre.
- Ne dessine QUE les personnages listés dans les fiches de la case.

CONTRAINTES TECHNIQUES :
- Un unique élément racine <svg> avec viewBox="0 0 {width} {height}".
- Illustration vectorielle : chemins <path> courbes, aplats, contours encrés
  d'épaisseur variable, dégradés, motifs simples (trames, hachures) si le style
  le demande.
- Pleine page (full-bleed) : le décor couvre tout le viewBox jusqu'aux bords ;
  aucun cadre, aucune bordure, aucune marge blanche (l'application dessine les
  gouttières de la planche).
- Dessin autonome : aucune image externe, aucune police externe, aucun script,
  aucun lien, aucun filtre coûteux.
- Aucun texte, aucune lettre, aucun mot, aucune bulle de dialogue dans le
  dessin (le texte est ajouté séparément par l'application).
- La composition doit respecter la description de la case.
""".strip()



def _character_sheet(character: CharacterDraft) -> str:
    """Description visuelle normalisée, identique dans toutes les cases (BF-22)."""
    age = f", {character.age}" if character.age else ""
    look = f"{character.apparence} ; " if character.apparence else ""
    return (
        f"- {character.name}{age} : {look}tenue {character.vetements} ; "
        f"couleurs {character.couleurs} ; {character.attributs_distinctifs}"
    )


def build_portrait_prompt(character: CharacterDraft, style: Style) -> str:
    """Portrait de référence d'un personnage (BF-21), sans texte.

    Ce portrait est ensuite joint en image à chaque case où le personnage
    apparaît : il doit donc montrer clairement visage, coiffure et tenue.
    """
    return f"""Fiche de référence (model sheet) d'un personnage de bande dessinée,
{STYLE_GUIDES.get(style, f"style {style}")}.
Personnage seul, en pied, de trois quarts face, pose naturelle et lisible, sur un fond
simple en dégradé clair. Illustration très détaillée du personnage : visage complet
(yeux avec reflets, sourcils, nez, bouche), coiffure dessinée mèche par mèche,
vêtements avec plis, ombres et lumières, proportions réalistes de bande dessinée
(tête ≈ 1/6 de la hauteur pour un adulte, 1/5 pour un enfant).

{_character_sheet(character)}
Personnalité visible dans l'expression : {character.personnalite}

Pas de texte, pas de lettres, pas de bulles dans l'image.""".strip()


def build_story_revision_prompt(story_json: str, brief: StoryBrief) -> str:
    """Seconde passe : le LLM relit son storyboard et le rend publiable."""
    language = LANGUAGE_NAMES.get(brief.language, brief.language)
    return f"""Tu es directeur de collection de bande dessinée. Voici un storyboard JSON
pour un public {brief.audience}, en {language}. Rends-le publiable SANS changer
le nombre de scènes ni de cases, ni les noms des personnages.

Vérifie et corrige :
- dialogues : naturels, vivants, adaptés à l'âge, 120 caractères au plus, prononcés
  par un personnage présent dans la case ; orthographe et ponctuation impeccables ;
- arc narratif : accroche, tension, résolution claire dans la dernière case ;
- "apparence" de chaque personnage : précise (genre, peau, coiffure, visage) et
  jamais contredite par les cases ;
- "description_visuelle" : concrète et dessinable, positions gauche / droite
  cohérentes avec "bulle", aucun texte écrit dans l'image ;
- "cadrage" : varié d'une case à l'autre.

Réponds UNIQUEMENT avec le JSON complet corrigé, même schéma, sans commentaire.

STORYBOARD :
{story_json}""".strip()


def build_review_prompt(story_json: str, language: str) -> str:
    """Prompt de l'assistant de révision (BF-25)."""
    return f"""Tu es éditeur de bande dessinée. Relis ce storyboard JSON et propose au plus
cinq améliorations concrètes : dialogues plus vivants (max 120 caractères) ou
descriptions visuelles plus précises (sans texte dans l'image).
Réponds UNIQUEMENT en JSON : {{"suggestions": [{{"panel_numero": 1,
"champ": "dialogue" | "description_visuelle", "proposition": "...", "raison": "..."}}]}}
Langue des propositions : {language}.

STORYBOARD :
{story_json}""".strip()


# -- Prompts pour les modèles de diffusion (FLUX) ---------------------------------
# L'encodeur de texte T5 de FLUX comprend surtout l'anglais et tronque au-delà
# d'environ 256 jetons : le cadre est en anglais, court, et les descriptions du
# scénario sont reprises telles quelles.

DIFFUSION_STYLES = {
    "manga": "manga style, clean black ink lines, screentone shading, expressive eyes",
    "cartoon": "cartoon style, rounded simple shapes, thick even outlines, vivid flat colors",
    "aquarelle": "watercolor comic style, soft transparent washes, fine lines, pastel palette",
    "comics": "american comic book style, bold inking, strong black shadows, halftone dots",
}

DIFFUSION_MOODS = {
    "joyeuse": "cheerful mood, warm sunny light",
    "mysterieuse": "mysterious mood, deep shadows, mist, backlight",
    "epique": "epic mood, wide shot, low angle, dramatic sky",
    "dramatique": "dramatic mood, strong contrast, tight framing",
}

# « comic » pousse FLUX à lettrer : l'interdiction doit être explicite et répétée.
# FLUX schnell ignore les négations : nommer « speech bubbles » les fait apparaître.
DIFFUSION_BANS = "one single continuous scene, pure artwork with nothing written anywhere, no borders"


def _short_sheet(character: CharacterDraft) -> str:
    if character.look_en:
        return f"{character.name} ({character.look_en})"
    look = f"{character.apparence}, " if character.apparence else ""
    return (
        f"{character.name} ({look}{character.vetements}, {character.couleurs}, "
        f"{character.attributs_distinctifs})"
    )


def palette_clause(palette: list[str] | None) -> str:
    """Palette de couleurs décodée par le VAE de palettes, ajoutée au prompt."""
    if not palette:
        return ""
    from storyworld.generative.palette_vae import describe

    # Noms seuls : un code « #e2cfb9 » serait recopié comme du texte dans l'image.
    return f"Color palette: {', '.join(name.split(' #')[0] for name in describe(palette))}. "


_SHOTS = [  # du plus précis au plus général : « très gros plan » avant « gros plan »
    ("très gros plan", "extreme close-up"), ("gros plan", "close-up"),
    ("plan américain", "medium long shot"), ("plan moyen", "medium shot"),
    ("plan large", "wide shot"), ("plan d'ensemble", "establishing shot"),
    ("contre-plongée", "low angle shot"), ("plongée", "high angle shot"),
]


def shot_en(cadrage: str) -> str:
    """Cadrage en anglais pour FLUX (un mot français risque d'être dessiné en lettres)."""
    text = (cadrage or "").lower()
    return next((english for french, english in _SHOTS if french in text), "medium shot")


def build_diffusion_prompt(
    scene: SceneDraft,
    characters: list[CharacterDraft],
    style: Style,
    panel: PanelDraft,
    mood: str = "",
    palette: list[str] | None = None,
    with_reference: bool = False,
) -> str:
    """Prompt d'une case pour FLUX (texte → image ou image → image)."""
    present = [c for c in characters if c.name in panel.personnages]
    side = "left" if (panel.bulle or "gauche") == "gauche" else "right"
    # Ne pas nommer la bulle : FLUX la dessinerait (vide) dans l'image.
    # Réserve la place de la bulle sans la nommer ni dire « speaking » (FLUX dessinerait une bulle).
    space = (
        f"The upper {side} corner of the image is calm, uncluttered background. "
        if panel.dialogue.strip()
        else ""
    )
    visual = panel.visual_en or panel.description_visuelle
    # Le lieu est déjà dans visual_en ; du français dans le prompt devient du faux lettrage.
    setting = "" if panel.visual_en else f"Setting: {scene.description}. "
    # Sans effectif explicite, FLUX dédouble parfois un personnage (deux robots).
    count = (
        f"Exactly {len(present)} character{'s' if len(present) > 1 else ''}, each shown "
        f"only once, no duplicates. "
        if present
        else ""
    )
    if with_reference and present:
        # Kontext suit mieux une consigne d'édition : sinon il recopie la planche
        # de référence (personnages debout sur fond uni) au lieu de mettre en scène.
        # Sans correspondance image → personnage, FLUX.2 dessine un personnage par référence
        # EN PLUS de ceux de la scène (deux Lina, deux perroquets) : on les désigne par numéro.
        mapping = " ".join(
            f"Reference image {index} shows {_short_sheet(c)}."
            for index, c in enumerate(present, start=1)
        )
        return (
            f"{mapping} (If the references are combined in one picture, read them from left to "
            f"right; any extra reference images are close-ups of these same characters.) "
            f"Draw ONE single full-frame illustration, not a comic page: {visual} {setting}"
            f"Shot: {shot_en(panel.cadrage)}. Give them new poses and expressions that act "
            f"out the scene, in a detailed environment filling the whole frame. Each "
            f"character appears exactly once; never duplicate a character, never merge two, "
            f"and animals keep animal bodies. Keep each face, hair, skin tone, outfit and "
            f"colors identical to its reference. {count}{space}"
            f"{DIFFUSION_STYLES.get(style, style)}, "
            f"{DIFFUSION_MOODS.get(mood, mood or scene.ambiance)}. "
            f"{palette_clause(palette)}{DIFFUSION_BANS}."
        )
    if present:
        cast = "Characters: " + "; ".join(_short_sheet(c) for c in present)
    else:
        cast = "No main character in this panel"
    return (
        f"Wordless comic panel illustration, {DIFFUSION_STYLES.get(style, style)}, "
        f"{DIFFUSION_MOODS.get(mood, mood or scene.ambiance)}. "
        f"Shot: {shot_en(panel.cadrage)}. Scene: {visual} "
        f"{setting}{cast}. {count}{space}{palette_clause(palette)}"
        f"Detailed background, full-bleed illustration, {DIFFUSION_BANS}."
    )


def build_diffusion_portrait_prompt(
    character: CharacterDraft, style: Style, palette: list[str] | None = None
) -> str:
    """Portrait de référence pour FLUX : il sert ensuite d'image d'entrée à Kontext."""
    # Ni « model sheet » ni nom : FLUX y ajoute des étiquettes écrites (« LINA … »).
    look = _short_sheet(character).removeprefix(f"{character.name} (").removesuffix(")")
    return (
        f"Full body illustration of one single character standing alone, three-quarter "
        f"view, centered, plain light grey background, {DIFFUSION_STYLES.get(style, style)}. "
        f"The character: {look}"
        f"{'' if character.look_en else f', {character.age}, {character.personnalite}'}. "
        f"{palette_clause(palette)}{DIFFUSION_BANS}."
    )
