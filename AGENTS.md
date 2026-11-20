# AGENTS.md — StoryWorld AI

Guide de travail pour les agents (humains ou IA) qui reprennent ce dépôt.
Lire aussi [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) et
[`docs/STATE.md`](docs/STATE.md).

## Le projet en une phrase

StoryWorld AI transforme une idée en bande dessinée : scénario structuré,
personnages, cases illustrées, bulles de dialogue, puis export PDF et ZIP.
Interface React + Vite, API FastAPI, stockage SQLite.

## Démarrage rapide (Windows / PowerShell)

```powershell
python -m venv --system-site-packages .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e ".[dev,lab]" --no-deps
playwright install chromium
Copy-Item .env.example .env
```

Backend :

```powershell
.\.venv\Scripts\python.exe -m uvicorn storyworld.api.main:app --port 8000
```

Frontend :

```powershell
npm --prefix frontend install
npm --prefix frontend run dev -- --port 5173 --strictPort
```

Ouvrir <http://localhost:5173>. `start.bat` lance les deux fenêtres.

## Commandes de vérification

```powershell
.\.venv\Scripts\python.exe -m pytest tests/ -q
ruff check src tests
npm --prefix frontend run build
```

Ne jamais annoncer « terminé » sans avoir exécuté ces trois commandes et cité
leur sortie réelle.

## Règles du dépôt

1. **Aucun secret versionné.** La clé Gemini vit uniquement dans `.env`
   (gitignoré). `.env.example` ne contient que des valeurs vides. Si une clé a
   fuité dans un fichier ou un commit, la considérer comme compromise et la
   révoquer.
2. **Ne pas supprimer les fichiers non suivis** (`Dockerfile`, `Makefile`,
   `docker-compose.yml`, `start.bat`, `launch-claude.bat`, `projet_plan.md`,
   `StoryWorld_AI_proposition_projet.md`) : ils appartiennent à l'utilisateur.
3. **Tests isolés.** Les tests ne doivent jamais lire `.env` ni appeler un
   provider réel. Utiliser la fixture `client` de `tests/conftest.py` et
   `Settings(_env_file=None, text_provider="mock", image_provider="mock", ...)`.
4. **Pas de montage `StaticFiles` à l'import.** Les médias sont servis par des
   routes `FileResponse` qui dépendent de `get_settings()` ; cela permet aux
   tests d'utiliser un `data_dir` temporaire.
5. **PowerShell** : `&&` n'existe pas, utiliser `;`. Les avertissements git sur
   stderr sont normaux.
6. **Playwright sync** ne doit pas être appelé depuis une boucle asyncio déjà
   active. Les endpoints de génération sont des `def` synchrones (threadpool),
   ce qui rend l'appel sûr.
7. **Sécurité SVG.** Tout SVG généré passe par `sanitize_svg` (scripts,
   `foreignObject`, `image`, `use`, liens, gestionnaires d'événements,
   références réseau supprimés) avant rendu Chromium avec JavaScript désactivé
   et réseau bloqué.

## Carte du code

```
src/storyworld/
  config.py                 Settings pydantic (env STORYWORLD_*)
  api/main.py               routes FastAPI, dépendances, médias, exports
  domain/models.py          StoryBrief (mode, ambiance, auteur), StoryDraft, Review
  domain/validation.py      validate_story (avertissements) + repair_story
  domain/safety.py          filtre de contenu (mots-clés)
  demo/                     planche de démonstration pré-générée + build
  evaluation.py             évaluation sur jeu de tests fixe
  providers/base.py         Protocols TextProvider / ImageProvider, ProviderError
  providers/registry.py     sélection des providers depuis Settings
  providers/mock.py         providers déterministes hors ligne
  providers/gemini.py       texte Gemini (sortie structurée + fallback)
  providers/gemini_image.py image native Gemini (quota)
  providers/gemini_svg.py   image via SVG généré puis rasterisé
  providers/ollama.py       texte Ollama local
  providers/hf.py           image Hugging Face
  providers/pollinations.py image Pollinations
  services/story_generator.py scénario, portraits, une case (generate_panel)
  services/prompt_builder.py  prompts scénario / image / SVG
  services/svg_renderer.py    extraction, réparation, assainissement, rendu PNG
  services/image_generator.py cache disque par hash de prompt
  services/composer.py        planches A4 + bulles
  services/exporter.py        PDF et ZIP
  storage/                    SQLAlchemy + Repository
  providers/flux_space.py   diffusion FLUX.1 schnell / Kontext (Spaces HF, Gradio REST)
  providers/fallback.py     chaînes de secours texte et image (mode « auto »)
  generative/palette_vae.py VAE de palettes : espace latent 2D -> palette de la BD
  generative/screentone_gan.py DCGAN de trames : couverture et fond du PDF
  generative/weights/       poids livrés (réentraîner : python -m storyworld.generative.train)
  lab/                        VAE / DCGAN Fashion-MNIST (banc d'essai du Laboratoire)
frontend/src/
  App.jsx                   onglets, pipeline d'impression, ticket d'étapes
  components/StoryForm.jsx  bon de commande (brief)
  components/StoryViewer.jsx brouillon + actions, Lecture / Atelier
  components/Proof.jsx      feuille d'épreuve, planche, animation d'impression
  components/Inspector.jsx  onglets Case / Planche / Révision / Historique
  components/Library.jsx    étagère de couvertures
  components/LabPanel.jsx   tableau de bord VAE / DCGAN / diffusion
  components/Icon.jsx       pictos SVG maison
  services/api.js           client HTTP + URLs médias/exports
  index.css                 tokens, reset, texture papier
  App.css                   design system « atelier d'impression »
tests/
  conftest.py               client isolé (SQLite + médias + mock)
  unit/                     providers, services, API, config, SVG, lab
```

## Providers

| Type | Valeur `Settings` | Notes |
|---|---|---|
| Texte | `auto` | **voie recommandée** : Groq gpt-oss-120b → Cloudflare → Gemini → Ollama → scénario de secours (chaque moteur si configuré) |
| Texte | `mock` | déterministe, hors ligne, pour tests/démo |
| Texte | `gemini` | `response_schema` Pydantic + chaîne de fallback |
| Texte | `ollama` | instance locale, sortie structurée |
| Image | `mock` | aplats Pillow, hors ligne |
| Image | `auto` | **voie recommandée** : NVIDIA FLUX.1 dev (texte → image seul) → Pollinations FLUX.2 klein (portraits en entrée) → Cloudflare → FLUX Spaces HF ; sans quota, la case attend |
| Image | `flux` | FLUX.1 schnell (portraits) et Kontext (cases, portrait en entrée), Spaces HF |
| Image | `cloudflare` | FLUX.1 schnell + FLUX.2 klein (jusqu'à 4 portraits de référence < 512 px), Workers AI |
| Image | `gemini-svg` | SVG généré puis PNG ; retiré de `auto` (qualité insuffisante) |
| Image | `gemini` | image native, souvent bloquée par le quota free tier |
| Image | `hf` | Hugging Face Inference |
| Image | `pollinations` | anonyme, quotas 402 intermittents |

Modèles texte par défaut : `gemini-3.5-flash-lite`, secours
`gemini-3.1-flash-lite`, `gemini-flash-lite-latest`. Les modèles « flash »
pleins peuvent renvoyer 503 (forte demande).

## Pièges connus

- Une réponse LLM peut être tronquée : `extract_svg` + `repair_svg` referment
  les balises, et le provider retente une fois avec un SVG plus court.
- Une case peut échouer sans faire échouer l'histoire : son `status` passe à
  `error`, l'API renvoie quand même la planche et le frontend affiche un
  placeholder.
- `GET /api/v1/generate` n'existe pas : la génération est un `POST`.
- L'interface appelle `POST /generate` avec `with_images=false`, puis
  `POST /projects/{id}/print` (portraits + cases dans un fil du serveur, 2 cases en
  parallèle ; `only_pending` pour les cases en attente) et suit `GET /print` toutes les
  2 s. L'impression continue si l'onglet est fermé ; rouvrir la BD reprend le suivi.
  `/panels/{n}/generate` reste pour « Réimprimer cette case seule ». `new_version=true`
  contourne le cache et crée une version ; le remplissage initial n'en crée pas.
- `validate_story` ne renvoie plus de 422 : ses problèmes sont des
  `warnings`. Une histoire générée n'est jamais perdue.
- Les modèles de diffusion (`prompt_format = "diffusion"`) reçoivent un prompt
  anglais court (`build_diffusion_prompt`) : `ImageGenerator` le transmet en
  `diffusion_prompt` aux chaînes de secours. Ne jamais nommer la bulle dans ce
  prompt (FLUX la dessine vide). Pour Kontext, formuler une consigne d'édition,
  sinon il recopie la planche de référence.
- Le quota ZeroGPU du token HF s'épuise vite : `flux_space` repasse en anonyme
  pour le reste de la journée (`_token_exhausted_on`) ; ensuite la case passe en
  `error` avec `panel.erreur` (message affiché). Une erreur Gradio `data: null`
  signifie en général « quota ».
- **Comptes** : `get_repository` renvoie un `Repository` filtré sur le
  propriétaire connecté (`for_owner`) ; un projet d'un autre compte répond 404.
  Le jeton vient de `Authorization: Bearer` ou de `?access_token=` (liens PDF,
  ZIP, trame ouverts par le navigateur). `/media/*` reste public (noms en hash).
  Les tests passent par la fixture `client`, déjà connectée.
- Cloudflare : FLUX.1 schnell refuse le champ `seed` (HTTP 400) ; seul klein
  le reçoit. Un jeton sans permission « Workers AI » renvoie 401 « Authentication error ».
- **Prompt de diffusion** : uniquement de l'anglais. Tout mot français (description de
  scène, cadrage), tout code couleur hexadécimal ou les mots « speech bubbles » /
  « speaking » finissent dessinés comme du faux lettrage (FLUX schnell ignore les
  négations). Le cadrage passe par `shot_en`, la palette par des noms de couleurs.
- **Arabe** : Pillow est sans libraqm ; `services/arabic.visual` applique les formes
  liées et l'ordre droite-à-gauche (stdlib `unicodedata`). Tout texte dessiné ou
  mesuré dans `composer`/`exporter` passe par `visual`.
- **Planches** : `Composer._split_pages` répartit les cases (5 -> 3 + 2) ; 1-2 cases en
  bandes pleine largeur, dernière case isolée sur sa ligne en pleine largeur.
- **Juge visuel** (`services/panel_judge.py`) : chaque portrait et chaque case passe
  par un modèle de vision (Cloudflare mistral-small-3.1, puis Gemini). Texte parasite,
  image vide ou découpée, personnage différent ou fusionné : réimpression avec une
  autre graine (`attempt`), 2 fois au plus, et la meilleure image est gardée. Le juge
  reçoit la fiche des personnages, pas seulement leur nom. Désactivé en mode mock.
- **Jamais de case sans portrait** : `_illustrate` crée les portraits manquants, sinon
  la case passe en `error` (« Portrait de référence indisponible »). La route d'une case
  recopie les portraits créés à la volée dans le projet relu sous `_SAVE_LOCK`.
- **Seuil de ressemblance** (`panel_similarity_threshold`, 70) : le juge renvoie
  `similarity` 0-100 ; sous le seuil, réimpression. Stocké dans `panel.ressemblance`.
- **Juge** : compte chaque personnage (`counts` : 2 = dédoublé, `extra` > 0 = intrus) et
  signale la fusion (`merged` : tortue avec la casquette du garçon). Une note 1-4 est
  bloquante comme un personnage faux (2 relances, puis la case attend) ; 5-6 n'a droit
  qu'à 1 relance. Juge et DINOv2 tournent en parallèle ; l'impression traite 3 cases à
  la fois. Groq Qwen n'est pas juge principal : ~5 300 tokens par case pour 8 000/min.
- **Personnages d'une case** : `cast_from_description` ajoute tout personnage nommé dans
  `visual_en`/description (au scénario et au moment de dessiner). Sans lui, le modèle
  reçoit un portrait de moins que la scène n'en montre et dédouble un personnage.
- **Prompt avec références** : chaque portrait est désigné par son numéro (« Reference
  image 1 shows… ») et l'image demandée est « ONE single full-frame illustration » ;
  sans cela FLUX.2 klein dédouble les personnages ou découpe l'image en mini-cases.
- **Mémoire des quotas** (`providers/quota.py`) : un moteur qui répond « quota » est mis
  en pause (limite par minute : 2 min ; quota journalier : minuit UTC) et sauté par les
  chaînes texte, image et juge. État exposé par `GET /api/v1/engines` (`paused`) ;
  `POST /api/v1/engines/resume` lève les pauses (« Réessayer maintenant »). Les
  tests la remettent à zéro (fixture `_quota_vierge`).
- **NVIDIA** : l'API d'essai de Kontext n'accepte que des images d'exemple ; FLUX.1 dev
  sert donc au texte → image seul (`references = False` : sauté si la case a des
  portraits). Pas de champ `seed` (422).
- **Pollinations** (`pollinations_flux.py`) : portraits envoyés sur media.pollinations.ai
  (cache par empreinte), modèle `klein`, plusieurs références séparées par des virgules.
  Kontext pro n'accepte qu'une référence.
- **Groq** : 8 000 tokens/min ; `max_tokens` du scénario limité à 4 500.
- **DINOv2** (`services/identity.py`) : second contrôle d'identité, similarité cosinus
  personnage détouré / fenêtres de la case, plancher 0,55 (AUC 0,878 ; 0,64 refusait
  1 bonne case sur 5 à deux personnages). Chargé par
  `torch.hub` au premier usage (~85 Mo, Internet une fois, puis cache). Jamais chargé en
  mode mock. ~5 s par contrôle sur CPU.
- **Image jamais acceptée si elle échoue** au juge ou à DINOv2 après 3 essais
  (`RejectedImage`) : la case attend. Exception : un portrait imparfait est gardé.
- **`flux_space`** : avec des portraits, plus de repli sur schnell (il ne voit pas les
  références) ; l'erreur remonte et la case attend.
- **Références FLUX.2 klein** : avec 1 ou 2 personnages, un gros plan du visage
  (`head_crop`) est joint à chaque portrait en pied (4 références au plus).
- **Portraits** : jamais « model sheet » ni le nom dans le prompt (FLUX écrit des
  étiquettes). Le cache d'images garde le moteur dans un `.json` voisin du PNG.
- Gemini gratuit peut être saturé (10 à 150 s, 503) : c'est pourquoi le texte passe
  d'abord par Cloudflare. La relecture du scénario n'est faite que par Gemini.
- `palette_vae` et `screentone_gan` importent torch : les importer à
  l'intérieur des fonctions côté API pour garder un démarrage rapide.
- `gemini-svg` fait une auto-critique par vision (jusqu'à 2 redessins sous 7/10, relances sur 429/503) :
  les tests du provider qui comptent les appels passent `critic_retries=0`.
- Tout appel Gemini passe par `rate_limit.call_with_quota` (15 req/min/modèle
  en free tier) ; les tests neutralisent l'attente via la fixture `_no_quota_wait`.
- Les cases s'impriment en parallèle : toute route qui modifie une case doit
  relire le projet et ne remplacer que sa case sous `_SAVE_LOCK`.
- Pas de kicker / surtitre au-dessus des titres, ni de bordure latérale
  colorée : règles du design system (voir `.impeccable/`).
- Les URLs médias sont relatives (`/media/...`) ; le frontend les préfixe avec
  `VITE_API_BASE` (défaut `http://localhost:8000`).
- Le laboratoire VAE/DCGAN est expérimental et n'alimente pas les cases.

## Style de code

- Python 3.13, `from __future__ import annotations`, ruff ligne 100.
- Docstrings et commentaires en français, identifiants en anglais.
- Pydantic v2, pas de `dict` non typé dans les nouveaux modèles publics.
- Frontend : React 19, composants fonctionnels, pas de librairie UI.
- UI : direction « atelier d'impression » (encre, papier, CMJN, ombres
  franches). Réutiliser les tokens de `index.css` plutôt que des couleurs en
  dur.
