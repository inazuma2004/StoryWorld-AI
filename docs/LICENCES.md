# Fiche de provenance et de licences — StoryWorld AI

Livrable n° 7 du cahier des charges (§14), conformité (§6) et éthique (§16).

## Modèles génératifs

| Modèle / service | Usage dans le projet | Provenance | Conditions |
|---|---|---|---|
| Gemini `gemini-3.5-flash-lite` (secours `gemini-3.1-flash-lite`, `gemini-flash-lite-latest`) | Scénario, dialogues, révision, illustrations SVG (`gemini-svg`) | API Google AI Studio | [Conditions Gemini API](https://ai.google.dev/gemini-api/terms) ; quotas du niveau gratuit. Les contenus générés appartiennent à l'utilisateur, sous réserve de la politique d'usage interdit de Google. |
| Gemini `gemini-3.1-flash-image` | Illustrations natives (option `gemini`) | API Google AI Studio | Mêmes conditions ; images marquées SynthID par Google. |
| Modèles de diffusion Hugging Face (option `hf`) | Illustrations | Hugging Face Inference API | Licence propre à chaque modèle (ex. CreativeML OpenRAIL-M pour Stable Diffusion) ; à vérifier avant usage. |
| Pollinations (option `pollinations`) | Illustrations | pollinations.ai | Service gratuit, sans garantie ; modèles open source sous-jacents (Flux, SD). |
| Ollama (option `ollama`, ex. `llama3.2:1b`) | Scénario hors ligne | Modèle local | Llama 3.2 Community License. |
| VAE et DCGAN | Laboratoire pédagogique | **Entraînés localement par le binôme**, code dans `src/storyworld/lab/` | Code du projet. |

Aucun LLM ni modèle de diffusion n'est entraîné depuis zéro (hors périmètre, §3.2).

## Jeux de données

| Dataset | Usage | Licence |
|---|---|---|
| Fashion-MNIST (Zalando Research), 70 000 images 28×28 | Entraînement VAE / DCGAN | MIT — <https://github.com/zalandoresearch/fashion-mnist> |
| Jeu de tests d'évaluation (`storyworld.evaluation.TEST_SET`) | Mesures techniques | Rédigé par le binôme. *Le Petit Poucet* (Perrault, 1697) est dans le domaine public. |

## Bibliothèques principales

| Bibliothèque | Licence |
|---|---|
| FastAPI, Pydantic, SQLAlchemy, Uvicorn, httpx | MIT / BSD |
| Pillow | MIT-CMU (HPND) |
| ReportLab | BSD |
| Playwright (rendu SVG → PNG) | Apache 2.0 |
| PyTorch, torchvision | BSD-3-Clause |
| google-genai | Apache 2.0 |
| React, Vite | MIT |
| Polices Bricolage Grotesque, Instrument Sans (Google Fonts) | SIL Open Font License 1.1 |
| Polices des bulles : Arial (police système Windows, non redistribuée) ou DejaVu Sans (Linux / Docker) | Licence système / Bitstream Vera |

## Engagements éthiques appliqués

- **Mention IA** : l'interface, le pied de page et chaque page du PDF indiquent
  « Scénario et illustrations générés par IA ».
- **Pas de reproduction d'œuvres protégées** : les prompts ne citent ni artiste
  ni personnage protégé ; le mode *adaptation* ne traite que le texte fourni par
  l'utilisateur.
- **Filtrage** : `storyworld.domain.safety` refuse les idées, dialogues et
  suggestions contenant des termes violents, sexuels ou haineux ; le prompt
  impose un contenu adapté au public cible.
- **Données personnelles** : aucun compte, aucune donnée personnelle collectée ;
  tout reste dans la base SQLite locale. Pas de partage public.
- **Secrets** : la clé API vit uniquement dans `.env` (non versionné).
- **Limites annoncées** : cohérence visuelle non garantie, biais possibles des
  modèles (rappel affiché sous chaque planche).
