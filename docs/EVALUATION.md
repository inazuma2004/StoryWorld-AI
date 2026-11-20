# Évaluation scientifique — StoryWorld AI

Livrable n° 5 du cahier des charges (§11, §14). Les mesures techniques sont
**automatisées et reproductibles** ; l'évaluation humaine utilise la grille
fournie plus bas et doit être remplie par les évaluateurs.

## 1. Protocole

- **Jeu de tests fixe** : 8 briefs dans `storyworld.evaluation.TEST_SET`, qui
  couvrent les 5 genres, les 4 styles, 3 publics, le français et l'anglais, et
  les 4 modes (guidé, express, éducatif, adaptation). Ils demandent 3 à 5 cases.
- **Commandes** :

  ```powershell
  python -m storyworld.evaluation            # scénario seul
  python -m storyworld.evaluation --images   # parcours complet idée -> PDF
  python -m storyworld.evaluation --mock     # hors ligne (contrôle)
  ```

- **Configuration réelle** : texte `gemini-3.5-flash-lite` (avec modèles de
  secours), images `gemini-svg`, sortie structurée Pydantic, une réparation JSON.
- **Résultats bruts** : `docs/evaluation/results_*.json` (une ligne par brief).

## 2. Résultats techniques (13 novembre 2026)

### Objectifs mesurables du §2.3

| Indicateur | Cible | Mesuré | Statut |
|---|---|---|---|
| Parcours complet idée → PDF | BD de 4 cases sans intervention technique | 8/8 BD produites (3 à 5 cases), PDF généré à chaque fois | ✅ |
| Sorties JSON valides | ≥ 95 % | **100 %** (8/8, texte seul et parcours complet) | ✅ |
| Régénération ciblée | 100 % sans perte du reste | `test_regenerer_une_case_garde_les_autres` : seule la case visée change | ✅ |
| Taux de réussite du parcours | ≥ 90 % | **100 %** (8/8, `full_path_rate = 1.0`) | ✅ |
| Lisibilité de l'export PDF | bulles lisibles et bien placées | composition Pillow, dialogues ≤ 120 caractères (100 % conformes) | ✅ à confirmer par la grille humaine |
| Expérimentations VAE / GAN | reproductibles | graine 42, script CLI, hyperparamètres ci-dessous | ✅ |

### Texte (Gemini, 8 cas)

| Mesure | Résultat |
|---|---|
| JSON valides après validation | 100 % |
| Nombre de cases respecté | 100 % |
| Dialogues non vides et ≤ 120 caractères | 100 % |
| Début et conclusion présents | 100 % |
| Temps moyen du scénario | **4,5 s** (cible : moins d'une minute) |

### Images et application, pipeline v1 sans auto-critique (Gemini + gemini-svg, 8 BD, 32 cases)

| Mesure | Résultat |
|---|---|
| Cases illustrées | 32/32 (taux d'échec 0 %) |
| Portraits de référence | 11/11 (0 % d'échec) |
| Temps moyen par case | **16,0 s** |
| Temps moyen par portrait | 18,5 s |
| Temps pour une BD complète | 94 s en moyenne (45 à 178 s) |

Dans l'interface, le scénario s'affiche après environ 5 s ; en mode guidé,
l'utilisateur le relit avant l'impression. Chaque case apparaît ensuite dès
qu'elle est prête, environ toutes les 16 s, sans attendre la BD entière.

### Pipeline v2 « qualité » (apparence, portraits joints, auto-critique)

Mesures sur `gemini-3.5-flash-lite`, avec les notes de l'auto-critique visuelle
(sur 10, voir l'échelle dans `providers/gemini_svg.py`) :

| Mesure | Résultat |
|---|---|
| Notes des cases, première version → version retenue (13 cases) | **5,9 → 6,5** en moyenne ; 7 cases sur 13 retenues à 7 ou 8 |
| Démo de référence (4 cases + 2 portraits) | cases 6, 6, 5, 8 ; portraits 9 et 5 ; même héroïne reconnaissable dans les 4 cases |
| Temps par case avec redessins | 16 s sans redessin, 35 à 80 s avec un ou deux redessins |
| Cohérence des personnages | même genre, coiffure, tenue et accessoires d'une case à l'autre (contrôle visuel) ; défaut corrigé : héroïne dessinée barbue dans la v1 |

Robustesse : le premier essai de la v2 a fait échouer 4 cases sur 17, à cause
de la limite gratuite de **15 requêtes par minute**. Un régulateur commun
(14 requêtes par minute et par modèle, relance au délai demandé par l'API) a
supprimé ces échecs : 0 échec sur les 16 générations suivantes.

**Limite constatée — quota journalier** : le niveau gratuit autorise **500
requêtes par jour** sur `gemini-3.5-flash-lite`. Avec l'auto-critique, une BD de
4 cases consomme environ 25 à 35 requêtes, soit une quinzaine de BD par jour.
Une fois ce quota épuisé, le modèle de secours `gemini-3.1-flash-lite` dessine
nettement moins bien (notes de 2 à 5 sur 10). Depuis, toute image notée sous
4/10 est refusée et la case passe « à réimprimer » plutôt que d'afficher un
dessin raté. Pour une démonstration, prévoir le quota du jour (réinitialisé
chaque nuit) ou utiliser la planche de démonstration pré-générée.

### Pipeline v3 : diffusion, VAE et GAN dans la génération (14 novembre 2026)

Configuration `auto` : scénario Gemini, portraits FLUX.1 [schnell], cases
FLUX.1 Kontext (portrait en entrée), secours Gemini SVG. Mesures sur une BD
réelle de 4 cases (« Le Secret de l'Atlas », 2 personnages) et sur les essais
de mise au point :

| Mesure | Résultat |
|---|---|
| Scénario (Gemini + relecture) | 16,2 s, descriptions anglaises `visual_en` et `look_en` remplies |
| Portrait FLUX schnell (4 étapes) | 3,9 s par portrait (2 portraits en 17,5 s via l'API) |
| Case FLUX Kontext (16 étapes) | 22 à 31 s |
| Cohérence des personnages | même coiffure, lunettes, salopette et t-shirt rayé dans toutes les cases Kontext, y compris à deux personnages (contrôle visuel) |
| Mise en scène à deux personnages | v1 du prompt : planche de référence recopiée ; v2 (consigne d'édition) : vraie scène (marche au coucher du soleil) |
| Quota GPU gratuit | ≈ 8 générations Kontext avec le token, puis erreurs `null` ; relance anonyme automatique, puis secours. Message détaillé du Space : « 90s requested vs. 0s left » (chaque appel réserve 90 s de GPU ; HF PRO : 40 min par jour) |
| Secours | 2 cases sur 4 servies par Gemini SVG quand le quota FLUX était épuisé, sans erreur pour l'utilisateur |

### Modèles maison (VAE de palettes, DCGAN de trames)

Commande : `python -m storyworld.generative.train` (CPU, graine 42).

| Modèle | Données | Entraînement | Résultat |
|---|---|---|---|
| VAE de palettes (15 → 2 → 15) | 16 000 palettes de 5 couleurs, 4 ambiances | 60 epochs, 37 s | perte 9,62 → 2,13 ; MSE de reconstruction 0,0052 ; les 4 ambiances occupent 4 régions séparées du plan latent (`weights/palette_latent_map.png`) |
| DCGAN de trames (32×32) | 6 000 trames anticrénelées (points, hachures, croisillons, ondulations) | 4 000 itérations, 9,5 min | diversité 0,09 → 0,85 (finale 0,78) ; perte D 0,99 → 0,52, perte G ≈ 3 |

Lecture : le **VAE** organise bien l'espace des palettes (interpolation continue
entre ambiances) ; la palette décodée est injectée dans le prompt de diffusion
et imprimée sur la planche. Le **DCGAN** a d'abord échoué : sur des motifs
binaires 64×64 avec du pointillé aléatoire, il produisait du bruit (diversité
0,17, début de mode collapse). Données simplifiées (motifs plus larges, bords
anticrénelés, sans pointillé) et initialisation N(0 ; 0,02) du papier DCGAN :
trames de hachures variées, sans mode collapse.

### Contrôle hors ligne (mock)

Parcours complet 100 %, environ 1 s par BD (dont le chargement du VAE de palettes). Le nombre de cases n'est respecté qu'à
75 %, ce qui est attendu : le mock renvoie toujours 4 cases. Il sert seulement
à vérifier la chaîne technique.

## 3. Laboratoire VAE / DCGAN (Fashion-MNIST)

Commande : `python -m storyworld.lab.train --model <vae|dcgan> --epochs 15 --seed 42`
(jeu complet : 60 000 images, 938 lots de 64 par epoch, dimension latente 16, Adam ;
lr 1e-3 pour le VAE, 2e-4 et β=(0,5 ; 0,999) pour le DCGAN, CPU : VAE 10 min,
DCGAN 31 min). Moyennes par epoch :

| Epoch | VAE perte totale | VAE MSE | VAE KL | DCGAN perte D | DCGAN perte G | DCGAN diversité |
|---|---|---|---|---|---|---|
| 1 | 274,5 | 0,0286 | 18,8 | 0,52 | 1,90 | 0,455 |
| 2 | 252,4 | 0,0193 | 18,3 | 0,99 | 1,18 | 0,491 |
| 3 | 249,2 | 0,0181 | 18,0 | 1,04 | 1,11 | 0,509 |
| 5 | 246,2 | 0,0169 | 17,7 | 0,94 | 1,16 | 0,496 |
| 10 | 243,6 | 0,0160 | 17,3 | 1,20 | 0,91 | 0,539 |
| 15 | 242,4 | 0,0155 | 17,2 | 1,25 | 0,84 | 0,529 |

Lecture des résultats :

- **VAE** : la MSE de reconstruction passe de 0,0286 à 0,0155 (÷ 1,8) et se
  stabilise après 10 epochs : le modèle a convergé. La KL se stabilise vers 17,
  signe d'un espace latent régularisé ; l'interpolation (`vae_interpolation.png`)
  passe continûment d'un vêtement à l'autre. Reconstructions floues : c'est la
  limite connue du VAE (perte pixel à pixel).
- **DCGAN** : la perte D monte vers 1,25 et la perte G descend vers 0,84 : le
  jeu tend vers l'équilibre (D ne distingue plus facilement le vrai du faux). La
  diversité (écart-type entre 64 échantillons à bruit fixe) reste stable entre
  0,45 et 0,54 sur les 15 epochs : **pas de mode collapse**. Les échantillons
  (`dcgan_samples.png`) montrent des chemises, pantalons, robes et chaussures
  reconnaissables. Lors du premier essai court (3 epochs × 300 lots), la
  diversité était de 0,21 à l'epoch 1, signe d'un début de mode collapse.
- **Diffusion** (préentraînée, via API) : qualité nettement supérieure et
  contrôle par le prompt, sans entraînement local. En contrepartie : quotas,
  latence (≈ 16 s par case) et dépendance au réseau.

Artefacts : `docs/evaluation/vae_reconstructions.png`, `vae_interpolation.png`,
`dcgan_samples.png`, `vae_history.json`, `dcgan_history.json`.

## 4. Grille d'évaluation

Notes de 1 (mauvais) à 5 (excellent), sur deux BD réellement générées le
2026-11-15 avec la même idée (« Une étudiante découvre un robot qui protège les
jardins de Casablanca », aventure, manga, 4 cases) :

- **BD A** : « Le Gardien des Jardins de Casablanca », voie principale
  (Gemini + FLUX.1 schnell / Kontext), planche de démonstration livrée.
- **BD B** : « Le Gardien Secret de Casablanca », voie de secours (Gemini +
  Gemini SVG), quota FLUX épuisé.

### 4.1 Pré-évaluation par l'assistant IA (non humaine)

Notes données par l'assistant de développement après lecture des PDF. Elles
ne remplacent pas l'évaluation humaine ci-dessous.

| Critère | BD A (FLUX) | BD B (SVG) | Observation |
|---|---|---|---|
| Respect du thème et des contraintes | 5 | 5 | idée, genre, style, 4 cases respectés |
| Cohérence narrative entre les scènes | 4 | 4 | début / rencontre / action claire ; histoire courte |
| Qualité et longueur des dialogues | 4 | 4 | répliques courtes et naturelles, un peu simples |
| Correspondance image / description | 5 | 4 | B : la « machine » de la case 2 n'est pas le robot |
| Qualité esthétique des illustrations | 5 | 3 | A : rendu manga détaillé ; B : formes vectorielles simples |
| Cohérence des personnages entre cases | 5 | 4 | A : visage, coiffure, tenue identiques (Kontext) |
| Lisibilité du PDF (bulles, mise en page) | 5 | 5 | bulles hors des visages, texte lisible |
| Facilité d'utilisation (sans aide technique) | — | — | ne peut être jugée que par un utilisateur |

Défaut corrigé pendant cette évaluation : une première version de la case 2 de
la BD A montrait deux robots ; le prompt de diffusion impose désormais le
nombre exact de personnages.

### 4.2 Évaluation humaine (à remplir pendant ou avant la soutenance)

Chaque évaluateur lit les deux PDF, utilise l'application 5 minutes, puis note.

| Critère | É1 A | É1 B | É2 A | É2 B | É3 A | É3 B | Moyenne A | Moyenne B |
|---|---|---|---|---|---|---|---|---|
| Respect du thème et des contraintes | | | | | | | | |
| Cohérence narrative entre les scènes | | | | | | | | |
| Qualité et longueur des dialogues | | | | | | | | |
| Correspondance image / description | | | | | | | | |
| Qualité esthétique des illustrations | | | | | | | | |
| Cohérence des personnages entre cases | | | | | | | | |
| Lisibilité du PDF (bulles, mise en page) | | | | | | | | |
| Facilité d'utilisation (sans aide technique) | | | | | | | | |

Évaluateurs : ............ · Date : ............

## 4 bis. Cohérence des personnages : seuil de ressemblance

**Cause des personnages différents observée le 19 novembre** : les portraits de
référence n'avaient pas été créés (quotas épuisés), et les cases avaient été dessinées
sans référence. Correctif : une case n'est jamais dessinée sans le portrait de chacun
de ses personnages ; s'il ne peut pas être créé, la case attend.

**Seuil de ressemblance.** Pour chaque case, le juge de vision (Cloudflare
mistral-small-3.1, puis Gemini) compare chaque personnage à son portrait et donne une
ressemblance de 0 à 100 (la plus faible des personnages présents). Sous **70**, la case
est réimprimée avec une autre graine (2 fois au plus) et la meilleure image est gardée.
La valeur est affichée dans l'inspecteur (« Ressemblance aux portraits »).

**Essai d'un modèle d'embeddings (mesure, non retenu).** Nous avons d'abord testé une
similarité cosinus entre l'embedding du personnage détouré sur son portrait et des
fenêtres glissantes de la case (ConvNeXt-Tiny ImageNet, torchvision), sur 11
personnages et 22 cases réelles : 46 paires « même personnage », 192 paires « autre BD ».

| Caractéristiques | AUC | Meilleur seuil : bonnes cases acceptées / mauvaises rejetées |
|---|---|---|
| ConvNeXt, dernière couche | 0,713 | 80 % / 57 % |
| ConvNeXt, couche intermédiaire (stage 6) | 0,600 | 89 % / 33 % |
| Histogramme de couleurs HSV | 0,606 | 65 % / 57 % |
| ConvNeXt (stage 4) + couleurs | 0,622 | 78 % / 48 % |

Un réseau entraîné sur des photos (ImageNet) capte surtout le style de dessin, commun
à toutes les BD, et pas l'identité du personnage : séparation insuffisante.

**DINOv2 (ViT-S/14, Meta, auto-supervisé), retenu comme second contrôle.** Même
protocole, mêmes paires :

| Modèle | AUC | Seuil | Bonnes cases acceptées | Mauvaises rejetées |
|---|---|---|---|---|
| ConvNeXt-Tiny (ImageNet) | 0,713 | 0,53 | 80 % | 57 % |
| DINOv2 ViT-S/14 | 0,878 | 0,64 (optimum de Youden) | 89 % | 77 % |
| **DINOv2 ViT-S/14, retenu** | 0,878 | **0,55 (plancher)** | **96 %** | **59 %** |

Le seuil 0,64 refusait des cases correctes à deux personnages (le plus petit
personnage tire la note vers le bas : 0,58 à 0,61 sur des cases vérifiées à l'œil).
DINOv2 sert donc de **plancher** contre les erreurs grossières ; la vérification fine
de l'identité revient au juge de vision (ressemblance ≥ 70 %).

Sur une BD réelle : case redessinée avec les portraits 0,83 à 0,86 ; case dessinée
sans portrait (quota épuisé) 0,61, rejetée. Limite : un personnage de même espèce et de
même couleur (un autre chat roux) peut dépasser le seuil ; c'est pourquoi une case doit
passer **les deux** contrôles (juge de vision ≥ 70 % et DINOv2 ≥ 0,55). Si aucun des 3
essais ne passe, la case n'est pas acceptée : elle attend une réimpression.

## 5. Limites observées

- La cohérence visuelle repose sur des descriptions normalisées. Le style SVG
  géométrique simplifie les personnages, ce qui aide la cohérence mais limite le
  réalisme.
- Le temps par case dépend du quota Gemini : des erreurs 503 ou 429 sont
  possibles aux heures chargées (secours automatique sur un autre modèle).
- Le filtrage de contenu repose sur une liste de mots-clés, pas sur un classifieur.
