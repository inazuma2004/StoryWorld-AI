# Architecture — StoryWorld AI

Document de référence pour comprendre le fonctionnement interne et modifier le
projet sans casser ses contrats.

## 1. Vue d'ensemble

```
┌──────────────────────────┐        HTTP JSON        ┌───────────────────────────┐
│  Frontend React 19       │ ──────────────────────► │  API FastAPI              │
│  Vite, port 5173         │ ◄────────────────────── │  port 8000                │
└──────────────────────────┘   /media, /lab-media    └─────────────┬─────────────┘
                                                                   │
                          ┌────────────────────────────────────────┼──────────────────────┐
                          │                                        │                      │
                  ┌───────▼────────┐                    ┌──────────▼────────┐   ┌─────────▼────────┐
                  │ StoryGenerator │                    │ Composer/Exporter │   │ Lab VAE / DCGAN  │
                  │ texte→images   │                    │ planches, PDF, ZIP│   │ Fashion-MNIST    │
                  └───┬────────┬───┘                    └──────────┬────────┘   └─────────┬────────┘
                      │        │                                   │                      │
             ┌────────▼──┐ ┌───▼────────────┐              ┌───────▼───────┐      ┌───────▼───────┐
             │ TextProvider│ │ ImageProvider │              │ Pillow +      │      │ PyTorch       │
             │ mock/gemini │ │ mock/hf/...   │              │ ReportLab     │      │ checkpoints   │
             │ /ollama     │ │ gemini-svg    │              └───────────────┘      └───────────────┘
             └─────────────┘ └───────────────┘
                      │
             ┌────────▼─────────┐
             │ SQLite (SQLAlchemy)│
             │ data/api.db        │
             └────────────────────┘
```

Le backend est **synchrone** : les endpoints FastAPI sont des `def`, exécutés
dans le threadpool. Cela permet d'utiliser l'API sync de Playwright pour le
rendu SVG sans conflit de boucle asyncio.

## 2. Couches

| Couche | Dossier | Rôle |
|---|---|---|
| Domaine | `domain/` | modèles Pydantic (`StoryBrief`, `StoryDraft`, `PanelDraft`) et validation narrative |
| Providers | `providers/` | implémentations interchangeables texte/image + `registry.py` |
| Services | `services/` | orchestration, prompts, cache, SVG, composition, export |
| Stockage | `storage/` | moteur SQLAlchemy, modèles ORM, `Repository` |
| API | `api/main.py` | routes, dépendances, médias, exports |
| Lab | `lab/` | VAE et DCGAN PyTorch (expérimental) |
| Frontend | `frontend/src/` | React, formulaire, planche, laboratoire |

## 3. Flux de génération

Le parcours est découpé en étapes relançables, pilotées par l'interface :

1. `POST /api/v1/generate` avec le brief (`idea, genre, style, audience,
   language, panel_count, mode, mood, author, with_images`) :
   1. `_check_safe(idea)` (filtre de contenu, HTTP 400) ;
   2. `build_story_prompt` (mode, ambiance, structure début / développement /
      conclusion, nombre exact de cases) ;
   3. `text_provider.generate_json(prompt, StoryDraft)`, puis validation
      Pydantic et réparation JSON ;
   4. `repair_story` : renumérotation, dialogues coupés à 120 caractères ;
   4 bis. relecture : une seconde passe du LLM corrige dialogues, arc et cohérence
      (`build_story_revision_prompt`), rejetée si la structure change ;
   5. `story.brief = brief`, `repository.save_project` → `project_id` ;
   6. si `with_images=true` (API, tests, CLI) : portraits puis toutes les cases.
      L'interface envoie `false` et enchaîne les étapes 2 et 3.
2. `POST /projects/{id}/portraits` : un portrait de référence par personnage
   (`build_portrait_prompt`), une seule fois (BF-21).
3. `POST /projects/{id}/panels/{n}/generate?new_version=` : illustre une case.
   `new_version=true` incrémente `panel.version`, ce qui contourne le cache et
   enregistre une version du projet. Prompt : fiches de **tous** les
   personnages présents, ambiance et style ; portrait joint si le provider
   accepte `reference` (Gemini image native).
4. `validate_story` ne bloque plus rien : ses problèmes sont renvoyés dans
   `warnings` et affichés dans l'inspecteur. Une histoire générée n'est jamais
   perdue.
5. Chaque appel génératif est journalisé dans `generations` (cible, prompt,
   modèle, graine = version, durée, statut) ; `GET /api/v1/stats` agrège ces
   données (temps moyen, taux d'échec).
6. Erreurs : provider texte en **502**, provider non configuré en **503**,
   quota d'images atteint en **429**. Une illustration qui échoue passe en
   `status="error"` sans faire échouer le reste.

### Qualité de génération (gemini-svg)

1. **Fiches** : `CharacterDraft.apparence` (genre, morphologie, peau, coiffure,
   visage) est reprise mot pour mot dans chaque prompt (`_character_sheet`).
2. **Portraits joints** : le portrait de chaque personnage présent (3 au plus)
   est transmis en image au modèle multimodal (`reference=[bytes…]`).
3. **Mise en scène** : `PanelDraft.cadrage` et `PanelDraft.bulle` (côté du
   locuteur). Le prompt d'image place le locuteur de ce côté et dégage le quart
   supérieur pour la bulle ; l'interface et le PDF posent la bulle du même côté.
4. **Planifier avant de dessiner** : le SVG commence par un commentaire de plan
   (horizon, positions, lumière, zone de bulle).
5. **Auto-critique par vision** : après le rendu PNG, le même modèle note
   l'image sur 10 (fidélité, conformité aux portraits, qualité, défauts). Sous
   le seuil (`gemini_svg_critic_threshold`, 7 par défaut), il redessine jusqu'à deux fois
   avec la liste des défauts, et la meilleure version est gardée. Les notes
   sont journalisées (`generations.params.critic_scores`) et stockées dans
   `PanelDraft.note_ia`.
6. **Quota** : `providers/rate_limit.py` régule tous les appels Gemini (texte,
   SVG, image) à 14 requêtes par minute et par modèle, sous la limite gratuite
   de 15, et relance une erreur 429 / 503 après le délai demandé par l'API.
   Les messages d'erreur de quota sont traduits pour l'utilisateur.
7. **Parallélisme** : l'interface imprime deux cases à la fois. La route
   `/panels/{n}/generate` relit le projet et ne remplace que sa case, sous
   verrou (`_SAVE_LOCK`), pour ne perdre aucune image.

### Diffusion, VAE et GAN (pipeline v3)

```
brief ──▶ scénario (Gemini → Ollama → secours) + visual_en / look_en
      ──▶ VAE de palettes : z = centre de l'ambiance + écart(titre) ──▶ palette (5 couleurs)
      ──▶ portraits : FLUX.1 schnell (prompt anglais + palette)
      ──▶ cases : FLUX.1 Kontext (portraits composés en une image + consigne d'édition)
              └─ si quota GPU épuisé : relance anonyme, puis case « à réimprimer »
      ──▶ PDF : fond = texture du DCGAN (z = trame_seed) teintée par la palette
```

- `ImageGenerator` construit deux prompts : le prompt détaillé français (SVG) et
  `build_diffusion_prompt` (anglais court, T5 de FLUX). Un provider
  `prompt_format = "diffusion"` reçoit le second ; `FallbackImageProvider`
  route le bon prompt vers chaque moteur.
- Graine de case : `numero × 100 + version` (une nouvelle version change l'image).
- `panel.moteur` et le journal `generations` (modèle, étapes, graine, guidage)
  gardent la trace du moteur réel.
- Routes : `GET /api/v1/engines`, `GET /api/v1/generative/palette-map`,
  `POST /projects/{id}/palette`, `POST /projects/{id}/trame`,
  `GET /projects/{id}/trame.png`, `GET /generative-media/{nom}`.

## 4. Contrats des providers

```python
class TextProvider(Protocol):
    def generate_json(self, prompt: str, schema: type[T], *, timeout: float = 60.0) -> dict: ...

class ImageProvider(Protocol):
    def generate(self, prompt: str, *, size: tuple[int, int] = (1024, 1024), seed: int | None = None) -> bytes: ...

class ProviderError(RuntimeError): ...
```

`registry.py` est le seul endroit qui connaît les noms de providers :

| `text_provider` | `image_provider` |
|---|---|
| `mock`, `gemini`, `ollama` | `mock`, `hf`, `pollinations`, `gemini`, `gemini-svg` |

## 5. Provider texte Gemini

- Sortie structurée : `GenerateContentConfig(response_mime_type="application/json",
  response_schema=StoryDraft)`.
- Chaîne de modèles : modèle configuré puis `fallback_models`
  (`gemini-3.1-flash-lite`, `gemini-flash-lite-latest` par défaut).
- Sur 503 / quota / timeout / réponse non JSON, le modèle suivant est essayé.
  La réponse est réparée par `services/json_repair.py` si elle contient du
  markdown ou du texte parasite.
- Client construit avec `HttpOptions(timeout=..., retry_options=attempts=1)` pour
  éviter les retries silencieux très longs.
- `gemini-3.5-flash-lite` est le modèle par défaut car les modèles « flash »
  pleins (`gemini-3.8-flash`, `gemini-3.7-flash`, `gemini-3.5-flash`) ont
  répondu 503 lors des tests réels.

## 6. Provider image `gemini-svg`

Voie recommandée quand le quota d'images natives est épuisé.

```
prompt d'illustration
      │
      ▼
build_svg_prompt()  ── consignes : SVG autonome, viewBox, aucun texte
      │
      ▼
Gemini texte (modèle SVG configurable, 2 tentatives par modèle)
      │
      ▼
extract_svg()  ── bloc <svg> complet ou réparation d'une réponse tronquée
      │
      ▼
sanitize_svg() ── supprime script/style/foreignObject/image/use/a,
      │            attributs on*, href/src, références http(s)
      ▼
render_svg_to_png() ── Chromium headless, JS désactivé, réseau bloqué
      │
      ▼
PNG normalisé (Pillow) → data/media/panels/gemini-svg/<hash>.png
```

Points importants :

- `repair_svg()` coupe après la dernière balise complète et referme les éléments
  ouverts. Une réponse tronquée reste donc exploitable.
- Le provider retente une fois par modèle avec une consigne de SVG plus court et
  une température plus basse.
- Le rendu échoue proprement en `ProviderError` (SVG illisible, Chromium absent).
- `playwright install chromium` est requis sur la machine et dans l'image Docker.

## 7. Cache des illustrations

`ImageGenerator` calcule `sha256(prompt)[:16]` et écrit
`data/media/panels/<provider>/<hash>.png`. Le sous-dossier par provider évite
qu'une image `mock` soit réutilisée après passage à `gemini-svg`. Les images sont
normalisées en PNG RVB via Pillow (JPEG Pollinations accepté).

## 8. Stockage et données

```
data/
  api.db                 SQLite : projects, project_versions, generations, exports, assets
  media/panels/<provider>/<hash>.png
  media/portraits/<provider>/<hash>.png
  media/demo/            copie de la planche de démonstration
  exports/<project_id>/page_N.png, story.pdf, images.zip
  lab/                   vae.pt, dcgan.pt, *_history.json, grilles PNG
  fashion_mnist/         dataset téléchargé par le lab
```

- `projects.story_json` contient le `StoryDraft` complet validé par Pydantic :
  brief, structure, personnages (âge, portrait), scènes (ambiance), cases
  (version, favori, chemin d'image), favori du projet.
- `project_versions` : état précédent à chaque modification (pas pour le
  remplissage initial des images), restaurable.
- `generations` : journal des appels génératifs. `exports` : journal des PDF et ZIP.
- Les chemins disque ne sortent jamais de l'API : `_story_out` les convertit en
  `/media/...`, et `_story_in` refait la conversion inverse en refusant tout
  chemin hors du dossier médias.

## 9. Surface API

| Méthode | Route | Rôle |
|---|---|---|
| `GET` | `/health` | sonde de vie |
| `GET` | `/api/v1/projects` | bibliothèque (favori, couverture, nombre de cases, style) |
| `POST` | `/api/v1/projects` | enregistre une histoire fournie |
| `GET` / `PUT` / `DELETE` | `/api/v1/projects/{id}` | lire, modifier (avec version), supprimer |
| `POST` | `/api/v1/projects/{id}/duplicate` | dupliquer |
| `GET` | `/api/v1/projects/{id}/versions` | historique |
| `POST` | `/api/v1/projects/{id}/versions/{vid}/restore` | restaurer une version |
| `POST` | `/api/v1/generate` | scénario (+ images si `with_images`) |
| `POST` | `/api/v1/projects/{id}/portraits` | portraits de référence |
| `POST` | `/api/v1/projects/{id}/panels/{n}/generate` | illustrer ou régénérer une case |
| `POST` | `/api/v1/projects/{id}/review` | suggestions de l'assistant de révision |
| `POST` | `/api/v1/demo` | charger la planche de démonstration |
| `GET` | `/api/v1/stats` | statistiques de génération |
| `GET` | `/api/v1/projects/{id}/export/pdf` | PDF (couverture + planches) |
| `GET` | `/api/v1/projects/{id}/export/images` | ZIP des cases |
| `GET` | `/media/{path}` | images générées (anti-traversée de répertoire) |
| `GET` | `/lab-media/{path}` | artefacts du laboratoire |
| `GET` | `/api/v1/lab/status` | VAE, DCGAN, échantillons de diffusion récents |
| `POST` | `/api/v1/lab/train/{vae\|dcgan}` | entraînement court borné |

Les médias sont servis par `FileResponse` avec `_serve_file`, qui résout le
chemin et refuse tout fichier hors du dossier racine. **Ne pas** remettre de
`app.mount(StaticFiles(...))` à l'import : les tests injectent un `data_dir`
temporaire.

## 10. Composition et export

- `Composer` découpe les cases en planches A4, 4 cases par page, dessine les
  cadres et les bulles de dialogue avec Pillow.
- `Exporter.export_pdf` produit une première page texte (titre, synopsis,
  distribution, découpage) puis les planches, via ReportLab.
- `Exporter.export_png_zip` archive les cases avec des noms stables.
- Les noms de fichiers sont nettoyés par `_safe_filename`.

## 11. Frontend

- `App.jsx` : bandeau, onglets Créer / Bibliothèque / Laboratoire, pipeline
  d'impression (scénario → validation → portraits → cases une par une),
  ticket d'étapes, épreuve vierge.
- `StoryForm.jsx` : bon de commande (mode, idée, genre, style, public, ambiance,
  langue, nombre de cases, auteur), démo.
- `StoryViewer.jsx` : brouillon local et actions (enregistrer, réimprimer,
  déplacer, réviser, restaurer), bascule Lecture / Atelier, exports.
- `Proof.jsx` : feuille d'épreuve (repères, barre CMJN, couverture,
  distribution) et planche en grille 6 colonnes, bulles posées sur les images,
  animation d'impression CMJN à l'arrivée de chaque case.
- `Inspector.jsx` : onglets Case, Planche, Révision, Historique.
- `Library.jsx` : étagère de couvertures. `LabPanel.jsx` : tableau de bord du lab.
- `Icon.jsx` : pictos SVG maison. `options.js` : ambiances partagées.
- `index.css` : tokens. `App.css` : design system « atelier d'impression ».
  Responsive 1180 / 960 / 640 px, `prefers-reduced-motion` coupe l'animation
  d'impression.

## 12. Configuration

Toutes les variables sont préfixées `STORYWORLD_` et lues depuis `.env`.
Voir `.env.example` et le tableau du `README.md`.

## 13. Stratégie de test

- `tests/conftest.py` fournit un `TestClient` avec base SQLite temporaire,
  `data_dir` temporaire et providers `mock`, via `dependency_overrides` sur
  `get_repository` et `get_settings`.
- Aucun test ne lit `.env` ni n'appelle le réseau : les clients Gemini sont
  injectés (`MagicMock`), les renderers SVG aussi.
- Couverture : providers (mock, Gemini texte/image/SVG, HF, Pollinations,
  Ollama), services (prompts, cache, SVG, composition, export), API (génération,
  projets, exports, lab), stockage, validation.
- Le laboratoire est testé avec un `DataLoader` synthétique pour éviter
  Fashion-MNIST.

## 14. Décisions (ADR condensés)

1. **Sortie structurée plutôt que parsing libre** — le schéma Pydantic est
   transmis à Gemini, ce qui réduit les réponses invalides ; `json_repair` reste
   un filet de sécurité.
2. **Chaîne de fallback de modèles** — les modèles Gemini gratuits sont
   instables (503/429) ; essayer plusieurs modèles évite un échec global.
3. **`gemini-svg` plutôt que l'image native** — le quota image de la clé free
   tier est épuisé (429 sur tous les modèles image) ; dessiner un SVG avec un
   modèle texte reste possible.
4. **SVG assaini + Chromium sandboxé** — le LLM produit du contenu non fiable ;
   le rendu se fait sans JS ni réseau.
5. **Cache par provider** — changer de moteur ne doit pas réutiliser les images
   d'un autre moteur.
6. **Médias servis dynamiquement** — permet l'injection d'un `data_dir` de test
   et évite les effets de bord à l'import.
7. **Une case en erreur n'annule pas la planche** — l'utilisateur garde le
   scénario et les dialogues, et peut relancer.
8. **UI « atelier d'impression »** — le sujet (BD imprimée) dicte la palette
   CMJN, le papier, les ombres franches et les bulles, plutôt qu'un kit SaaS.

## 15. Limites connues

- Les modèles image natifs Gemini restent soumis au quota du compte.
- Pollinations anonyme renvoie des 402/503 intermittents.
- Le rendu SVG par Chromium coûte ~1 s par case et nécessite Playwright.
- Le laboratoire VAE/DCGAN est pédagogique : 28×28, noir et blanc, non intégré
  aux illustrations.
- Pas d'authentification : l'API est prévue pour un usage local/démo.
