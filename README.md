# StoryWorld AI

Plateforme de création de bandes dessinées par IA générative : à partir d'une
idée, l'application produit un scénario structuré, des illustrations par case,
des bulles de dialogue, puis exporte le résultat en PDF et en images.

Interface et contenus en français.

## Diffusion, VAE et GAN dans la génération

Chaque BD est fabriquée par les trois familles de modèles du module :

| Modèle | Ce qu'il produit |
|---|---|
| **Diffusion FLUX.1 [schnell]** | les portraits de référence (texte → image) |
| **Diffusion FLUX.1 Kontext** | chaque case, à partir du portrait des personnages présents (image → image) : même héros d'une case à l'autre |
| **VAE de palettes** (maison) | la palette de la BD : un point de son espace latent 2D, déplaçable sur une carte ; la palette décodée entre dans le prompt de diffusion |
| **DCGAN de trames** (maison) | la trame d'impression de la couverture et du PDF, teintée avec la palette |

Aucun blocage si un service manque : en mode `auto`, le texte passe de Gemini à
Ollama puis à un scénario de secours, et les images passent par FLUX (Cloudflare si
configuré, puis Spaces Hugging Face). Sans quota FLUX, une case n'est pas
dessinée en SVG : elle attend et se réimprime d'un clic (qualité constante).

**Mêmes personnages dans toutes les cases** : portraits de référence obligatoires,
puis double contrôle de chaque case (juge de vision ≥ 70 % et similarité DINOv2 ≥ 0,64).
Au premier lancement, DINOv2 (~85 Mo) est téléchargé une fois via `torch.hub`.

**Connecteurs gratuits, un par tâche** (chaîne de relais, moteur épuisé mis en pause) :

| Tâche | Chaîne |
|---|---|
| Scénario | Groq gpt-oss-120b → Cloudflare → Gemini → Ollama → secours |
| Portraits | NVIDIA FLUX.1 dev → Pollinations → Cloudflare → Hugging Face |
| Cases (portraits en entrée) | Pollinations FLUX.2 klein → Cloudflare klein → Hugging Face Kontext |
| Juge de vision | NVIDIA Nemotron VL → Groq Qwen → Cloudflare Mistral → Gemini |
| Ressemblance | DINOv2 (local) |

Avant une démonstration : `python -m storyworld.preflight` vérifie chaque moteur sans
consommer de quota d'images. L'état des moteurs est aussi affiché dans le Laboratoire.

**Comptes** : chaque utilisateur crée un compte (email + mot de passe haché en
scrypt) et ne voit que ses BD. Le premier compte créé récupère les BD existantes.

## Fonctionnalités

Conformité exigence par exigence : [`docs/CONFORMITE.md`](docs/CONFORMITE.md).

- **Création guidée** : 4 modes (guidé, express, éducatif, adaptation d'un texte),
  5 genres, 4 styles, 3 publics, 4 ambiances, langue fr / en / ar, 1 à 12 cases.
- **Scénario structuré** : titre, synopsis, début / développement / conclusion,
  fiches personnages (âge, tenue, couleurs, attributs), scènes et cases. JSON
  validé par Pydantic, une réparation automatique, modèles de secours.
- **Impression case par case** : portraits de référence, puis les cases
  s'impriment deux par deux et apparaissent dès qu'elles sont prêtes
  (animation d'impression CMJN).
- **Génération haut de gamme** : fiche d'apparence physique par personnage,
  portraits de référence joints en image à chaque case, cadrage et côté du
  locuteur cohérents avec la bulle, direction artistique par style, et
  **auto-critique par vision** (le modèle note chaque illustration sur 10 et la
  redessine si elle est faible).
- **Édition ciblée** : modifier titre, synopsis, structure, dialogues et
  descriptions ; réorganiser les cases ; réimprimer une seule case ; changer
  style ou ambiance sans réécrire le texte ; assistant de révision
  (accepter / refuser).
- **Bibliothèque** : reprise, duplication, favoris, suppression, historique des
  versions et restauration.
- **Export** : PDF (couverture, auteur, mention « généré par IA », planches avec
  bulles) et ZIP des cases.
- **Démo pré-générée** utilisable sans réseau ni quota.
- **Laboratoire IA** : VAE et DCGAN (Fashion-MNIST), courbes, diversité
  (mode collapse), comparaison avec la diffusion.
- **Sécurité** : filtre de contenu, SVG assaini, clé API dans `.env`, quota
  d'images par projet.
- **Providers interchangeables** : texte `auto` | `mock` | `gemini` | `ollama` ;
  images `auto` | `flux` | `gemini-svg` | `mock` | `gemini` | `hf` | `pollinations`.

## Architecture

```
src/storyworld/
  api/main.py            API FastAPI (génération, médias, exports)
  domain/                modèles Pydantic, validation narrative
  providers/             providers texte/image, chaînes de secours, registre
  generative/            VAE de palettes + DCGAN de trames (poids dans weights/)
  services/              orchestration, prompts, cache, composition, export
  storage/               SQLite + SQLAlchemy
frontend/                React + Vite
tests/                   unitaires, intégration, API
```

## Installation

Prérequis : **Python 3.13**, **Node.js 20 ou plus**, Git, et Internet au premier
lancement (DINOv2, ~85 Mo, est téléchargé une seule fois).

**Clés API** : elles ne sont jamais sur GitHub. Recevez le fichier `.env` de l'équipe
par un canal privé et placez-le à la racine du projet (à la place de la copie de
`.env.example` ci-dessous). Sans clés, l'application fonctionne mais en moteurs de
secours. Vérification : `python -m storyworld.preflight`.

```powershell
python -m venv --system-site-packages .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt   # versions figées (reproductibilité)
pip install -e ".[dev,lab]" --no-deps
playwright install chromium
Copy-Item .env.example .env
```

`playwright install chromium` est nécessaire au provider `gemini-svg` (rendu des
illustrations vectorielles). Les providers `mock` fonctionnent sans navigateur.

## Lancement

Backend (port 8000) :

```powershell
.\.venv\Scripts\python.exe -m uvicorn storyworld.api.main:app --port 8000
```

Frontend (port 5173) :

```powershell
npm --prefix frontend install
npm --prefix frontend run dev
```

Ouvrir <http://localhost:5173>. Sous Windows, `start.bat` lance les deux
services dans deux fenêtres.

## Interface

Direction « atelier d'impression » : la planche est une épreuve posée sur la
table, avec ses repères de coupe et sa barre CMJN.

- **Créer** : un bon de commande (brief), un ticket d'étapes (Idée → Scénario
  → Personnages → Impression → Édition → Export) et la planche au centre. Les
  bulles sont posées sur les illustrations, comme dans le PDF.
- **Mode Lecture** pour présenter la planche ; **mode Atelier** pour cliquer une
  case et l'éditer dans l'inspecteur (onglets Case, Planche, Révision, Historique).
- **Bibliothèque** : étagère de couvertures.
- **Laboratoire IA** : tableau de bord VAE / DCGAN / diffusion.

Navigation clavier, contraste AA, `prefers-reduced-motion` et responsive
390 / 768 / 1440 px vérifiés avec Playwright.

## Documentation interne

- [`AGENTS.md`](AGENTS.md) — guide de reprise pour les agents.
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — flux, providers, sécurité.
- [`docs/STATE.md`](docs/STATE.md) — état vérifié, blocages, prochaines étapes.
- [`docs/RAPPORT.md`](docs/RAPPORT.md) — rapport : architecture, modèles, expériences, coûts, limites, scénario de soutenance.
- [`docs/EVALUATION.md`](docs/EVALUATION.md) — protocole, résultats mesurés, grille humaine.
- [`docs/CONFORMITE.md`](docs/CONFORMITE.md) — matrice cahier des charges → code → preuve.
- [`docs/LICENCES.md`](docs/LICENCES.md) — provenance et licences des modèles et données.

## Configuration

Les variables sont lues depuis `.env` avec le préfixe `STORYWORLD_`
(voir `.env.example`). Par défaut, tout fonctionne hors ligne avec les
providers `mock`.

| Variable | Valeurs | Défaut |
|---|---|---|
| `STORYWORLD_TEXT_PROVIDER` | `auto`, `mock`, `gemini`, `ollama` | `mock` |
| `STORYWORLD_IMAGE_PROVIDER` | `auto`, `flux`, `gemini-svg`, `mock`, `hf`, `pollinations`, `gemini` | `mock` |
| `STORYWORLD_GEMINI_API_KEY` | clé Gemini (Google AI Studio) | vide |
| `STORYWORLD_GEMINI_TEXT_MODEL` | modèle textuel Gemini | `gemini-3.5-flash-lite` |
| `STORYWORLD_GEMINI_IMAGE_MODEL` | modèle image Gemini | `gemini-3.1-flash-image` |
| `STORYWORLD_GEMINI_SVG_MODEL` | modèle SVG Gemini | `gemini-3.5-flash-lite` |
| `STORYWORLD_GEMINI_TIMEOUT` | timeout API texte/svg (s) | `60` |
| `STORYWORLD_GEMINI_IMAGE_TIMEOUT` | timeout API image (s) | `120` |
| `STORYWORLD_HF_TOKEN` | token Hugging Face (quota GPU de FLUX) | vide |
| `STORYWORLD_FLUX_KONTEXT_STEPS` | étapes de débruitage de Kontext | `16` |
| `STORYWORLD_CLOUDFLARE_ACCOUNT_ID` | compte Cloudflare (FLUX.1 schnell + FLUX.2 klein, 10 000 neurons/jour gratuits) | vide |
| `STORYWORLD_CLOUDFLARE_API_TOKEN` | jeton API Cloudflare, permission « Workers AI » | vide |
| `STORYWORLD_GROQ_API_KEY` | Groq (gratuit) : scénario gpt-oss-120b, juge Qwen | vide |
| `STORYWORLD_NVIDIA_API_KEY` | NVIDIA NIM (essai gratuit) : portraits FLUX.1 dev, juge Nemotron VL | vide |
| `STORYWORLD_POLLINATIONS_TOKEN` | Pollinations (clé `sk_`) : cases FLUX.2 klein avec portraits | vide |
| `STORYWORLD_FLUX_KONTEXT_GUIDANCE` | guidage de Kontext | `2.5` |
| `STORYWORLD_POLLINATIONS_TOKEN` | token optionnel Pollinations | vide |
| `STORYWORLD_OLLAMA_BASE_URL` | URL Ollama | `http://localhost:11434` |
| `STORYWORLD_OLLAMA_MODEL` | modèle Ollama | `llama3.2:1b` |
| `STORYWORLD_OLLAMA_TIMEOUT` | délai max par génération (s) | `180` |
| `STORYWORLD_DATA_DIR` | dossier de données | `data` |
| `STORYWORLD_MAX_IMAGES_PER_PROJECT` | images max par projet (quota) | `60` |
| `STORYWORLD_MAX_DIALOGUE_CHARS` | longueur max d'un dialogue | `120` |
| `STORYWORLD_GEMINI_SVG_CRITIC_RETRIES` | redessins après auto-critique (0 = désactivée) | `2` |
| `STORYWORLD_GEMINI_SVG_CRITIC_THRESHOLD` | note minimale acceptée sans redessin | `7` |
| `STORYWORLD_GEMINI_SVG_MIN_SCORE` | note sous laquelle une image est refusée | `4` |
| `STORYWORLD_STORY_REVISION` | seconde passe de relecture du scénario | `true` |

Aucun secret ne doit être commité : seul `.env.example` est versionné.

## Tests et qualité

```powershell
.\.venv\Scripts\python.exe -m pytest tests/ -q
ruff check src tests
npm --prefix frontend run build
```

L'interface est vérifiée avec Playwright sur le parcours complet : scénario
guidé, impression case par case, édition, réimpression d'une case, révision,
historique, PDF, bibliothèque, laboratoire, démo ; aucun débordement à 390,
768 et 1440 px.

## Évaluation et démo

```powershell
python -m storyworld.evaluation --images   # 8 cas réels, parcours idée -> PDF
python -m storyworld.demo.build            # régénère la planche de démonstration
```

Résultats du 13 novembre 2026 (Gemini + gemini-svg) : 100 % de JSON valides,
100 % de parcours complets, 4,5 s par scénario, 16 s par case. Détails dans
[`docs/EVALUATION.md`](docs/EVALUATION.md).

## Laboratoire IA (VAE / DCGAN)

La section « Dans la chaîne de génération » du Laboratoire montre les modèles
utilisés par l'application (FLUX, carte latente du VAE de palettes, trames du
DCGAN, courbes d'entraînement). Les poids maison sont livrés ; pour les
réentraîner (CPU, quelques minutes) :

```powershell
.\.venv\Scripts\python.exe -m storyworld.generative.train
```

Le banc d'essai compare aussi deux modèles entraînés localement sur
Fashion-MNIST (images 28×28, noir et blanc) :

- **VAE** : reconstructions (originales en haut, reconstruites en bas) et
  interpolation linéaire entre deux vecteurs latents ;
- **DCGAN** : échantillons produits par le générateur après entraînement.

Ce banc d'essai illustre l'encodeur/décodeur et le jeu générateur/discriminateur
sur un jeu de référence.

Entraînement complet en ligne de commande (CPU, quelques minutes) :

```powershell
.\.venv\Scripts\python.exe -m storyworld.lab.train --model vae --epochs 10 --output-dir data/lab
.\.venv\Scripts\python.exe -m storyworld.lab.train --model dcgan --epochs 10 --output-dir data/lab
```

Options utiles : `--epochs`, `--batch-size`, `--limit-batches` (smoke test),
`--latent-dim`, `--device auto|cpu|cuda`, `--data-dir`, `--output-dir`.

Les artefacts sont écrits dans `data/lab/` (`vae.pt`, `dcgan.pt`,
`vae_history.json`, `dcgan_history.json`, grilles PNG) puis servis par l'API
sur `/lab-media/`. Endpoints :

| Méthode | Route | Rôle |
|---|---|---|
| `GET` | `/api/v1/lab/status` | disponibilité des artefacts + historiques |
| `POST` | `/api/v1/lab/train/{vae\|dcgan}` | entraînement court (démo, borné) |

Le bouton « Entraîner (démo) » lance 1 epoch sur 10 lots dans `data/lab/demo/`
(sans toucher aux résultats complets) : il vérifie le
pipeline, pas la qualité visuelle. Un entraînement complet sur GPU (Colab,
Kaggle) donne de meilleurs résultats ; `--device auto` sélectionne CUDA s'il
est disponible.

## Limites connues

- **Quota GPU gratuit de FLUX sur Hugging Face** (ZeroGPU) : chaque appel réserve
  90 s de GPU ; un compte gratuit en obtient quelques minutes par jour (≈ 8 cases
  Kontext), puis le quota anonyme prend le relais. Au-delà, les cases attendent
  (« Réimprimer » plus tard). Pour une vraie capacité gratuite, renseigner
  un compte **Cloudflare Workers AI** (≈ 80 cases FLUX.2 klein par jour). Le
  badge de chaque case indique son moteur.
- **Quota gratuit Gemini** : 15 requêtes par minute (régulées automatiquement)
  et 500 par jour sur `gemini-3.5-flash-lite`, soit une quinzaine de BD par jour
  avec l'auto-critique. Le jour d'une démonstration, ne pas lancer
  d'évaluation ; la planche de démonstration ne consomme aucun quota.

- Les providers réels nécessitent une clé API (Gemini, Hugging Face) ou une
  instance Ollama locale ; Pollinations peut appliquer des quotas anonymes.
- Le quota d'images natives Gemini est souvent épuisé sur le free tier. Dans ce
  cas, utiliser `STORYWORLD_IMAGE_PROVIDER=gemini-svg` : le modèle texte dessine
  un SVG, nettoyé puis rasterisé en PNG. C'est la voie recommandée.
- Les modèles Gemini « flash » pleins peuvent renvoyer 503 (forte demande) ; le
  provider bascule automatiquement sur `gemini-3.5-flash-lite` puis les modèles
  de secours.
- Une case dont l'illustration échoue n'annule pas la planche : elle s'affiche
  avec un placeholder et le dialogue reste disponible.
- Le provider `mock` produit des aplats de couleur : il sert aux tests et aux
  démonstrations hors ligne, pas à un rendu artistique.
