# Rapport de projet — StoryWorld AI

*Plateforme de création de bandes dessinées par IA générative.*
EMSI Casablanca · 5e année IIR, spécialité IAD · module « IA générative textuelle
et visuelle » · 2026–2027.
Binôme : Lamzouri Ishak, Amrani Ismail · Encadrant : Hicham Bouchtib.

## 1. Problématique et résultat

> Comment permettre à un utilisateur sans expertise artistique de transformer une
> idée en récit visuel cohérent, personnalisable et exportable ?

StoryWorld AI répond par une chaîne complète : **idée → scénario structuré
(LLM) → validation → portraits et illustrations case par case → édition ciblée
→ planche composée (Pillow) → PDF**. Toutes les exigences du cahier des charges
(BF-01 à BF-31) sont implémentées ; la correspondance exigence par exigence est
dans [CONFORMITE.md](CONFORMITE.md). Sur 8 cas de test réels, 100 % des
parcours aboutissent à un PDF ([EVALUATION.md](EVALUATION.md)).

## 2. Architecture

```
React 19 + Vite (atelier, bibliothèque, laboratoire)
        │ HTTP JSON
FastAPI (routes synchrones, threadpool)
        ├── StoryGenerator ── TextProvider  auto : Gemini → Ollama → secours
        │                  ├─ ImageProvider auto : diffusion FLUX.1 (Cloudflare → HF)
        │                  ├─ VAE de palettes (palette de chaque BD, prompt de diffusion)
        │                  └─ DCGAN de trames (couverture et fond du PDF)
        ├── validation + réparation (Pydantic, repair_json, repair_story)
        ├── filtre de sécurité (domain/safety.py)
        ├── Composer (Pillow) / Exporter (ReportLab)
        └── Repository SQLite : projects, project_versions, generations, exports, assets
```

- **Pattern adaptateur** : les modèles sont isolés derrière deux interfaces
  (`TextProvider.generate_json`, `ImageProvider.generate`). On change de modèle
  par une variable d'environnement (`STORYWORLD_TEXT_PROVIDER`, `STORYWORLD_IMAGE_PROVIDER`).
- **Génération découplée** : `POST /generate` produit le scénario (sauvegardé
  immédiatement). L'interface demande ensuite les portraits, puis chaque case
  une par une : aperçu progressif, et chaque étape est relançable sans perte.
- **Historique** : chaque modification enregistre l'état précédent dans
  `project_versions`. Chaque appel génératif est journalisé dans `generations`
  (prompt, modèle, graine, durée, statut), ce qui alimente l'évaluation.

Détails techniques : [ARCHITECTURE.md](ARCHITECTURE.md).

## 3. Modèles génératifs et rôles

Les trois familles du module (diffusion, VAE, GAN) participent à **chaque** BD :

| Modèle | Rôle dans la génération | Choix et justification |
|---|---|---|
| **Diffusion FLUX.1 [schnell]** (Black Forest Labs, Space Hugging Face) | Portraits de référence (texte → image, 4 étapes de débruitage) | Modèle de diffusion latente distillé, licence Apache 2.0, ≈ 4 s par image sur les GPU partagés gratuits (ZeroGPU). |
| **Diffusion FLUX.1 Kontext [dev]** | Chaque case (image + texte → image) | Le portrait du ou des personnages présents est encodé par le VAE de FLUX puis débruité vers la nouvelle scène : même visage, coiffure et tenue d'une case à l'autre (BF-22). Prompt en consigne d'édition pour forcer une vraie mise en scène. ≈ 25 s par case. |
| **VAE de palettes** (maison, `generative/palette_vae.py`) | Palette de couleurs de la BD | Espace latent 2D appris sur des palettes d'harmonie par ambiance. Le centre de l'ambiance donne la palette de départ ; l'utilisateur déplace la BD sur la carte latente. La palette décodée est injectée dans le prompt de diffusion de chaque case et imprimée sur la planche. |
| **DCGAN de trames** (maison, `generative/screentone_gan.py`) | Trame d'impression de la couverture et du PDF | Générateur entraîné contre un discriminateur sur des trames d'imprimerie (points, hachures, ondulations). Un vecteur z par BD, teinté avec la palette du VAE. |
| LLM Gemini `gemini-3.5-flash-lite` | Scénario, personnages, dialogues, descriptions anglaises pour la diffusion, révision | Sortie structurée native (`response_schema` Pydantic), 4,5 s par scénario. |
| `gemini-svg` (LLM qui dessine en SVG puis s'auto-évalue) | Moteur optionnel (`IMAGE_PROVIDER=gemini-svg`), retiré de la chaîne `auto` pour garder une qualité constante | Le SVG est assaini puis rendu en PNG par Chromium sans JavaScript ni réseau. |
| VAE et DCGAN Fashion-MNIST | Banc d'essai du Laboratoire | Mêmes architectures sur un jeu de référence, pour comparer reconstruction et génération adversariale. |

**Sans blocage** : en mode `auto`, si un moteur échoue (quota, panne, réseau),
le suivant prend le relais : texte Gemini → Ollama local → scénario de secours ;
images FLUX (Cloudflare si configuré, compte Hugging Face, puis anonyme). Sans
quota, la case attend au lieu d'être dessinée en SVG (qualité constante). Chaque case
affiche le moteur qui l'a imprimée.

**Choix de conception central** : les images sont générées **sans texte** ; les
dialogues sont posés ensuite en bulles par Pillow. Cela évite le texte illisible
des modèles d'image et rend chaque dialogue modifiable sans regénérer l'image.

## 4. Contrôle de la génération

1. Prompt système imposant le schéma JSON, le nombre exact de cases, des
   dialogues de 120 caractères au plus, le début, le développement et la
   conclusion, et un contenu adapté au public.
2. Validation Pydantic champ par champ ; en cas d'échec, une réparation JSON
   (`repair_json_object`), puis bascule sur un modèle de secours.
3. **Relecture automatique** : une seconde passe du LLM améliore dialogues,
   arc narratif et cohérence ; rejetée si elle change la structure.
4. `repair_story` : renumérotation des cases et coupe des dialogues trop longs,
   pour ne jamais perdre une histoire pour un détail de forme.
5. `validate_story` : les problèmes restants deviennent des **avertissements**
   affichés dans l'inspecteur (personnage inconnu, conclusion absente…).
6. Filtre de sécurité sur l'idée, les dialogues modifiés et les suggestions de
   l'assistant.

### Contrôle de la génération visuelle (cohérence et qualité)

Constat de départ : avec des fiches limitées aux vêtements, le modèle
changeait le genre ou le visage d'un personnage d'une case à l'autre (une
héroïne dessinée barbue dans une case). Quatre mécanismes y répondent :

1. **Fiche d'apparence physique** (genre, morphologie, peau, coiffure, visage),
   reprise mot pour mot dans chaque prompt.
2. **Portraits de référence joints en image** : le modèle multimodal voit le
   portrait de chaque personnage présent avant de dessiner la case.
3. **Mise en scène dirigée** : cadrage varié par case, locuteur placé du côté
   de sa bulle, zone supérieure dégagée pour la bulle.
4. **Auto-critique par vision** : le même modèle note chaque illustration sur
   10 (fidélité, conformité aux portraits, qualité, défauts). Sous 7, il la
   redessine jusqu'à deux fois avec la liste des défauts, et la meilleure version est
   gardée. La note est stockée par case et affichée dans l'inspecteur.

## 5. Expérimentations

Résumé (détails et tableaux dans [EVALUATION.md](EVALUATION.md)) :

- **Texte** : 100 % de JSON valides, de cases conformes et de structure
  début/conclusion, 4,5 s par scénario.
- **Images** : 32/32 cases et 11/11 portraits générés, 16 s par case.
- **Application** : 8/8 parcours idée → PDF, 94 s par BD de 3 à 5 cases.
- **VAE Fashion-MNIST** (15 epochs, jeu complet) : MSE de 0,029 à 0,0155,
  convergence après 10 epochs, interpolation continue.
- **DCGAN Fashion-MNIST** (15 epochs) : diversité stable entre 0,45 et 0,54,
  pas de mode collapse ; vêtements reconnaissables.
- **Diffusion FLUX** : portrait en 3,9 s (schnell), case en 22 à 30 s (Kontext) ;
  personnage reconnaissable d'une case à l'autre, y compris à deux personnages.
- **VAE de palettes** et **DCGAN de trames** : voir EVALUATION.md, section
  « Modèles maison ».

## 6. Coûts

| Poste | Coût |
|---|---|
| Texte (scénario) | Groq, gpt-oss-120b : gratuit, 1 000 requêtes/jour, ≈ 8 s par scénario. Relais : Cloudflare (≈ 200 neurons), Gemini, Ollama local. |
| Portraits | NVIDIA NIM, FLUX.1 dev : essai gratuit (≈ 40 requêtes/min), ≈ 5 s. |
| Cases | Pollinations, FLUX.2 klein avec les portraits en entrée : ≈ 0,005 pollen par image, ≈ 11 s. Relais : Cloudflare klein, Hugging Face Kontext. |
| Juge visuel | Cloudflare mistral-small-3.1 : ≈ 30 neurons par image (3 à 10 s) ; Gemini en relais. Une BD de 4 cases ≈ 1 000 neurons au total, soit ≈ 10 BD par jour avec les 10 000 neurons gratuits. |
| Limitation | Cache disque par hash du prompt, `max_images_per_project = 60` (HTTP 429 au-delà), modèles « flash-lite ». |
| Quota gratuit | 15 requêtes par minute et 500 par jour sur `gemini-3.5-flash-lite` : environ 25 à 35 requêtes par BD avec l'auto-critique, soit une quinzaine de BD par jour. Régulateur intégré pour ne jamais dépasser la limite par minute. |
| Diffusion FLUX | Gratuit via les Spaces Hugging Face (ZeroGPU) : chaque appel réserve 90 s de GPU, soit environ 8 cases Kontext par jour avec un compte gratuit ; au-delà, les cases attendent le quota suivant. Option gratuite plus large : Cloudflare Workers AI (10 000 neurons par jour, ≈ 80 cases FLUX.2 klein avec portraits de référence). HF PRO : 40 min de GPU par jour. |
| VAE et DCGAN maison | Entraînés une fois sur CPU (VAE : quelques secondes ; DCGAN : quelques minutes), poids livrés dans `generative/weights/` (≈ 4 Mo). Inférence instantanée. |
| Démo hors ligne | Projet pré-généré embarqué (`storyworld/demo/assets`), 0 appel. |
| Laboratoire | CPU local, quelques minutes, pas de GPU nécessaire. |

## 7. Limites

- La cohérence visuelle est forte avec FLUX Kontext (portrait en entrée), mais
  pas garantie : un accessoire peut varier.
- Sans quota FLUX, les cases attendent une réimpression : la qualité est
  constante, mais une BD peut rester incomplète jusqu'au lendemain.
- Le quota GPU gratuit de FLUX est la limite principale : quelques BD par jour.
- Le DCGAN de trames apprend des motifs synthétiques : son rôle est décoratif,
  la qualité du dessin vient de la diffusion.
- Le service dépend des quotas et de la disponibilité de Gemini, d'où la démo
  pré-générée. Quand le quota journalier du modèle principal est épuisé, le
  modèle de secours dessine moins bien : les images notées sous 4/10 sont alors
  refusées (case « à réimprimer »).
- Le filtre de contenu est une liste de mots-clés, pas un modèle de modération.
- Il n'y a ni comptes ni partage : application locale mono-utilisateur, hors
  périmètre.
- L'évaluation humaine reste à conduire avec la grille fournie.

## 8. Scénario de soutenance (§10 du cahier des charges, environ 6 min)

1. **Onglet Créer**, mode *Guidé*. Saisir « Une étudiante découvre un robot qui
   protège les jardins de Casablanca », genre Aventure, style Manga, 4 cases,
   auteur, puis *Générer la planche*.
2. Le scénario apparaît en environ 5 s. Montrer le ticket d'étapes et la
   structure début / développement / conclusion (onglet *Planche*).
3. Modifier un dialogue, *Enregistrer*, puis *Valider et imprimer*.
4. Les portraits de référence sont générés (distribution), puis chaque case
   **s'imprime** sous les yeux du jury (passes CMJN qui se recalent).
5. Cliquer la case 3 : l'inspecteur indique le moteur (« FLUX.1-Kontext-dev,
   modèle de diffusion »). Modifier son dialogue, puis *Réimprimer cette case
   seule*. Les autres cases ne bougent pas (version 2).
5 bis. Onglet *Planche* : cliquer un autre point de la **carte latente du VAE**
   (palette décodée en direct), *Nouvelle trame* (nouveau z du DCGAN), puis
   *Réimprimer avec cette palette*.
6. Onglet *Révision* : accepter une suggestion de l'assistant. Onglet
   *Historique* : montrer la version précédente.
7. Mode *Lecture*, puis *Télécharger le PDF* : couverture, auteur, mention IA,
   bulles lisibles.
8. **Bibliothèque** : étagère de couvertures, dupliquer, marquer en favori.
9. **Laboratoire IA** : section « Dans la chaîne de génération » (FLUX, carte
   latente du VAE, trames du DCGAN, courbes), puis banc d'essai Fashion-MNIST.

En cas de réseau ou de quota indisponible : *Ouvrir la planche de démonstration*.

## 9. Livrables

| N° | Livrable | Emplacement |
|---|---|---|
| 1 | Application web fonctionnelle | `src/`, `frontend/`, `start.bat` |
| 2 | Code versionné et installation | dépôt Git, [README.md](../README.md), `requirements.txt` |
| 3 | Jeu de démonstration préchargé | `src/storyworld/demo/assets/` |
| 4 | Rapport | ce document |
| 5 | Grille d'évaluation et résultats | [EVALUATION.md](EVALUATION.md), `docs/evaluation/` |
| 6 | Démonstration | scénario ci-dessus ; vidéo muette de 67 s : `docs/video/demo_storyworld.webm` (hors dépôt Git, 24 Mo) |
| 7 | Fiche de provenance et licences | [LICENCES.md](LICENCES.md) |
