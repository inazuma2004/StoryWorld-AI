# Matrice de conformité au cahier des charges v2

Chaque exigence du *Cahier_des_charges_StoryWorld_AI_v2.pdf* est reliée à son
implémentation et à sa preuve (test automatisé ou vérification manuelle).
Mesures chiffrées : voir [EVALUATION.md](EVALUATION.md).

## 5.1 Assistant de création

| ID | Exigence | Implémentation | Preuve |
|---|---|---|---|
| BF-01 (M) | Idée en texte libre | `StoryForm` champ « Idée de départ » | `test_api_generation` |
| BF-02 (M) | Genre (5 valeurs) | `Genre` dans `domain/models.py` | `test_prompt_builder` |
| BF-03 (M) | Langue fr / en (+ ar) | `Language`, consigne de langue dans le prompt | évaluation (cas anglais) |
| BF-04 (M) | Nombre de cases, style visuel | stepper 1–12, 4 styles | `test_image_prompt_varie_selon_style` |
| BF-05 (S) | Public cible | `Audience`, contrainte de contenu dans le prompt | `test_prompt_builder` |

## 5.2 Génération du scénario

| ID | Exigence | Implémentation | Preuve |
|---|---|---|---|
| BF-06 (M) | Titre, résumé, personnages, début / développement / conclusion | champs `debut`, `developpement`, `conclusion` de `StoryDraft` | `test_generation_texte_seul_puis_case_par_case` |
| BF-07 (M) | Scènes et cases | `SceneDraft` / `PanelDraft` | évaluation : nombre de cases respecté |
| BF-08 (M) | Dialogue court séparé de la description | `dialogue` / `description_visuelle` | évaluation |
| BF-09 (M) | JSON validé Pydantic + 1 réparation | `response_schema` Gemini, `repair_json_object`, `repair_story` | `test_json_repair`, `test_gemini_provider` |
| BF-10 (S) | Longueur des dialogues, début et conclusion | `validate_story` (avertissements), coupe à 120 car. | `test_validation`, `test_repair_story_coupe_et_renumerote` |

## 5.3 Génération d'illustrations

| ID | Exigence | Implémentation | Preuve |
|---|---|---|---|
| BF-11 (M) | Une image par case, sans texte | `build_image_prompt` + negative prompt ; SVG assaini sans `<text>` | `test_image_prompt`, `test_svg_renderer` |
| BF-12 (M) | Prompt = scène + style + fiche personnage | fiches de **tous** les personnages présents dans la case | `test_image_prompt` |
| BF-13 (M) | Progression + relance | illustration case par case (« case k sur n »), bouton « Régénérer » | `ui_check` Playwright |
| BF-14 (S) | Cache + limite d'images par projet | cache SHA-256 du prompt ; `max_images_per_project` (HTTP 429) | `test_quota_images`, `test_story_generator_uses_image_cache` |

## 5.4 Éditeur de BD et export

| ID | Exigence | Implémentation | Preuve |
|---|---|---|---|
| BF-15 (M) | Prévisualiser, modifier le texte | titre, synopsis, structure, dialogues, descriptions éditables + `PUT /projects/{id}` | `test_modifier_dialogue_puis_restaurer_version` |
| BF-16 (M) | Régénérer une seule case | `POST /projects/{id}/panels/{n}/generate` (version + 1, cache contourné) | `test_regenerer_une_case_garde_les_autres` |
| BF-17 (M) | Réorganiser, composer pages et bulles (Pillow) | boutons ↑ ↓, renumérotation ; `Composer` | `test_composer` |
| BF-18 (M) | Export PDF et images | `/export/pdf`, `/export/images` | `test_api_export`, `test_export_pdf_apres_edition` |
| BF-19 (S) | Couverture (titre, auteur) | champ Auteur, page de couverture du PDF | `test_exporter` |

## 5.5 Fonctionnalités différenciantes

| ID | Exigence | Implémentation | Preuve |
|---|---|---|---|
| BF-20 (S) | Fiche personnage complète (dont âge fictif) | `CharacterDraft.age` … `attributs_distinctifs` | évaluation |
| BF-21 (S) | Portrait de référence réutilisé | `POST /projects/{id}/portraits`, portrait joint aux cases | `test_generation_texte_seul_puis_case_par_case` |
| BF-22 (S) | Cohérence : image de référence si possible, description normalisée | fiche d'apparence physique reprise partout ; portraits joints en image à chaque case (`gemini-svg` multimodal et `gemini` natif) ; auto-critique qui vérifie la conformité aux portraits | `test_generation_quality`, `test_gemini_svg_joint_les_portraits_de_reference` |
| BF-23 (S) | Modes express, guidé, éducatif, adaptation | `Mode` + `MODE_RULES` ; guidé = validation du scénario avant images | `test_generation_texte_seul_puis_case_par_case` |
| BF-24 (S) | Ambiance et style modifiables sans réécrire | `Mood` ; « Appliquer et réillustrer » garde le texte | `ui_check` |
| BF-25 (C) | Assistant de révision accepter / refuser | `POST /projects/{id}/review`, boutons Accepter / Refuser | `test_revision_propose_des_suggestions` |
| BF-26 (S) | Bibliothèque : reprise, duplication, versions, favoris | onglet Bibliothèque, table `project_versions`, favoris projet et case | `test_dupliquer_et_supprimer`, `test_modifier_dialogue_puis_restaurer_version` |
| BF-27 (S) | Interface par étapes | `Steps` : Idée → Scénario → Personnages → Illustrations → Édition → Export | `ui_check` |
| BF-28 (S) | Démo préchargée | `POST /api/v1/demo`, assets réels dans `storyworld/demo/assets` | `test_demo_prechargee` |

### Modèles génératifs dans la chaîne (ajout du 14 novembre)

| Modèle | Où dans le code | Effet visible |
|---|---|---|
| Diffusion FLUX.1 schnell | `providers/flux_space.py` | portraits de référence |
| Diffusion FLUX.1 Kontext | `providers/flux_space.py` | chaque case, à partir des portraits (BF-22) ; badge du moteur sur la case |
| VAE de palettes | `generative/palette_vae.py` | palette de la BD, carte latente cliquable (onglet Planche), nuancier du PDF |
| DCGAN de trames | `generative/screentone_gan.py` | trame de la couverture et du fond du PDF, bouton « Nouvelle trame » |
| Chaînes de secours | `providers/fallback.py` | aucun blocage si Gemini ou FLUX est indisponible |

## 5.6 Laboratoire IA

| ID | Exigence | Implémentation | Preuve |
|---|---|---|---|
| BF-29 (S) | VAE : reconstruction, interpolation | `lab/models.py`, `save_vae_samples` ; MSE suivie | `test_lab_train` |
| BF-30 (S) | DCGAN : suivi par epoch, mode collapse | `history["diversity"]` par epoch (bruit fixe) | `test_lab_train` |
| BF-31 (S) | Comparaison VAE / GAN / diffusion avec échantillons et courbes | onglet Laboratoire : 3 cartes, courbes SVG, tableau comparatif | `ui_check` |

## Besoins non fonctionnels (§6)

| Catégorie | Réponse |
|---|---|
| Performance | scénario Gemini ≈ 4,5 s en moyenne ; cases illustrées une par une avec aperçu immédiat ; temps par case journalisé (`/api/v1/stats`) |
| Fiabilité | une case en échec n'arrête rien ; chaque étape relançable ; chaque modification sauvegardée avec version précédente |
| Modularité | Protocols `TextProvider` / `ImageProvider` (pattern adaptateur), 3 providers texte, 5 image |
| Utilisabilité | parcours par étapes, messages d'erreur explicites en français |
| Sécurité | clé dans `.env` ; validation Pydantic des entrées ; `domain/safety.py` ; SVG assaini, Chromium sans JS ni réseau |
| Reproductibilité | `requirements.txt` figé ; graine 42 au laboratoire ; graine = version de case pour les images |
| Maintenabilité | Git ; tests sur validation JSON et export ; README d'installation |
| Coût | cache, quota d'images par projet, démo pré-générée, modèles « flash-lite » |
| Conformité | [LICENCES.md](LICENCES.md) |

## Modèle de données (§9)

| Entité | Stockage |
|---|---|
| Project | table `projects` (+ brief complet dans `story_json` : idée, genre, langue, style, public, mode, ambiance, auteur) |
| Character, Scene, Panel | `story_json` validé par `StoryDraft` (ordre, ambiance, version, favori, chemins d'image et de portrait) |
| Generation | table `generations` : cible, prompt, modèle, paramètres, graine, durée, statut |
| Export | table `exports` : format, chemin, date |
| Historique | table `project_versions` |

Choix assumé : personnages, scènes et cases restent un document JSON validé
par Pydantic plutôt que trois tables, car ils sont toujours lus et écrits
ensemble ; cela garde l'édition atomique et l'historique simple.

## Écarts assumés

- **Interface React** au lieu de Streamlit : alternative prévue au §8.2.
- **Illustrations `gemini-svg`** : le LLM dessine en SVG vectoriel, faute de
  quota gratuit suffisant pour la diffusion. Les providers de diffusion
  (`hf`, `pollinations`, `gemini` image native) restent disponibles par simple
  configuration, conformément au pattern adaptateur.
- **Évaluation humaine** : la grille est fournie dans EVALUATION.md ; les notes
  doivent être remplies par les évaluateurs lors des tests utilisateurs.
