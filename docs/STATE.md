# État du projet — StoryWorld AI

Dernière mise à jour : 14 novembre 2026.

## 1. Où en est le projet

Le cahier des charges v2 est **couvert intégralement** (BF-01 à BF-31, besoins
non fonctionnels, livrables) : voir [CONFORMITE.md](CONFORMITE.md).

- Création guidée : 4 modes, ambiance, auteur ; scénario structuré avec début,
  développement et conclusion.
- Parcours par étapes : scénario → validation → portraits → impression case
  par case.
- Éditeur : modes Lecture et Atelier, inspecteur (Case, Planche, Révision,
  Historique), réimpression d'une seule case, réorganisation, favoris,
  contrôle du style et de l'ambiance.
- Bibliothèque (étagère de couvertures), historique des versions, duplication.
- Export PDF (couverture, auteur, mention IA) et ZIP.
- Démo pré-générée réelle, filtre de sécurité, quota d'images par projet.
- Laboratoire VAE / DCGAN / diffusion avec courbes et métrique de mode collapse.
- Évaluation automatisée et rapport.
- Comptes utilisateurs (15 novembre) : inscription, connexion, bibliothèque
  personnelle, migration automatique des anciennes bases.
- Limites levées (20 novembre) : juge qui compte les personnages et détecte les fusions,
  note 1-4 bloquante, juge ∥ DINOv2 et 3 cases en parallèle (BD de 4 cases ≈ 2 min 30
  au lieu de 3 à 6 min), solde Pollinations dans `preflight` (lien d'autorisation fourni).
- Finalisation (20 novembre) : impression des cases sur le serveur (survit à la
  fermeture de l'onglet), « Réessayer maintenant », cause des cases en attente
  expliquée, personnages d'une case déduits de sa description, références numérotées
  dans le prompt (fin des personnages dédoublés). Vérifié : scénario normal réel par
  l'interface, scénario « quotas épuisés » puis « quotas revenus » (banc simulé), tous
  les boutons (19 étapes + entraînements du Laboratoire).
- Connecteurs gratuits multiples (20 novembre) : Groq (scénario 8 s), NVIDIA (portraits
  FLUX.1 dev, juge Nemotron VL), Pollinations (cases FLUX.2 klein avec 1 à 3 portraits),
  mémoire des quotas, état des moteurs dans le Laboratoire, `python -m storyworld.preflight`,
  bouton « Réimprimer les cases en attente ». Testés en réel : BD de 4 cases, 2
  personnages identiques dans chaque case. Non retenus : NVIDIA Kontext (images
  d'exemple seulement), ModelScope (401, compte Alibaba Cloud à lier).
- Robustesse de la cohérence (20 novembre) : DINOv2 en second contrôle (AUC 0,878,
  seuil 0,64), case refusée si aucun essai ne passe, plus de repli sans référence sur
  Hugging Face, portraits garantis avant chaque case.
- Connecteurs spécialisés (19 novembre) : texte Cloudflare gpt-oss-120b (~35 s, Gemini
  gratuit saturé à 10-150 s), juge visuel Cloudflare mistral-small-3.1 avec réimpression
  automatique, gros plans de visage en référence, portraits sans étiquette, dialogues
  nettoyés (nom du locuteur, didascalies). BD réelles de 4 à 6 cases en 90 à 110 s,
  personnages cohérents (fillette + chien, 3 personnages, comics anglais).
- Vérification complète (16 novembre) : 23 options du formulaire, 35 combinaisons
  simulées, planches 1 à 12 cases (écran et PDF), 5 vraies BD (4 styles, 4 modes,
  fr/en/ar, 3 à 6 cases) toutes en FLUX ; arabe lisible dans la planche et le PDF ;
  prompts de diffusion sans faux lettrage.
- Qualité constante (15 novembre) : plus de secours SVG dans la chaîne `auto`.
- **Diffusion, VAE et GAN dans la génération** (14 novembre) : cases et
  portraits par diffusion FLUX.1 (schnell et Kontext, portrait en entrée),
  palette de chaque BD par un VAE maison (carte latente 2D dans l'inspecteur),
  trame de couverture et de PDF par un DCGAN maison. Mode `auto` : aucun
  moteur unique n'est bloquant.

## 2. Vérifications

| Vérification | Résultat |
|---|---|
| `python -m pytest tests/ -q` | **139 passed** |
| `ruff check src tests` | All checks passed |
| `npm --prefix frontend run build` | built |
| `npx oxlint src` (frontend) | 0 avertissement |
| `impeccable detect` (serveur de dev) | 2 constats assumés (police Instrument Sans, fond papier : direction « atelier d'impression ») ; contrastes corrigés |
| Parcours Playwright complet (mock + données réelles + BD FLUX réelle) | OK, 0 erreur console, pas de débordement à 390 / 768 / 1440 px ; carte latente, trame et badges de moteur vérifiés |
| Laboratoire Fashion-MNIST (15 epochs, jeu complet) | VAE MSE 0,0155 ; DCGAN diversité 0,53, pas de mode collapse |
| Évaluation réelle Gemini (8 cas) | JSON 100 %, parcours idée → PDF 100 %, 4,5 s par scénario, 16 s par case |

Résultats détaillés : [EVALUATION.md](EVALUATION.md). Captures de revue :
`.impeccable/review/`.

### Qualité de génération (pipeline v2)

Fiche d'apparence, portraits joints en image, relecture du scénario,
auto-critique visuelle (seuil 7, deux redessins, refus sous 4), régulateur de
quota. Détails et mesures : EVALUATION.md, section « Pipeline v2 ».

**Attention, quota** : 500 requêtes par jour sur `gemini-3.5-flash-lite`
(environ 15 BD). Le quota a été épuisé le 13 novembre par les évaluations ; il
se réinitialise chaque nuit.

## 3. Configuration locale

`.env` (non versionné) : `STORYWORLD_TEXT_PROVIDER=auto`,
`STORYWORLD_IMAGE_PROVIDER=auto`, clé Gemini et token Hugging Face renseignés.

## 4. Blocages externes connus

| Blocage | Détail | Contournement |
|---|---|---|
| Quota images Gemini | 429 sur les modèles image natifs (free tier) | diffusion FLUX (`auto`) |
| Quota ZeroGPU (FLUX) | ≈ 8 cases Kontext par jour avec le token gratuit, puis quelques-unes en anonyme | la case attend (« Réimprimer ») ; Cloudflare ou HF PRO pour plus |
| HF Inference Providers | 402 : plus de crédits gratuits pour les comptes gratuits | Spaces officiels FLUX via Gradio |
| Pollinations anonyme | 1 image / 45 s, modèle photoréaliste avec filigrane | non utilisé |
| Modèles flash pleins | 503 « high demand » | chaîne flash-lite de secours |
| Hugging Face | routeur 401 sans token | `hf_token` valide |

## 5. Points à surveiller

- Le rendu SVG dépend de Chromium : `playwright install chromium` après toute
  réinstallation du venv.
- `torch` et `torchvision` sont dans l'extra `[lab]` et dans `requirements.txt`.
- La démo se régénère avec `python -m storyworld.demo.build`, ce qui remplace
  `src/storyworld/demo/assets/`.
- Ne pas committer `.env` ni `data/`.

## 6. Reste à faire (hors code)

1. Cloudflare Workers AI configuré et testé en réel le 2026-11-15 : BD complète
   de 4 cases en 53 s, toutes en FLUX.2 klein avec les portraits en référence
   (personnages identiques d'une case à l'autre). Le jeton doit avoir la
   permission « Workers AI » (le modèle « Edit Cloudflare Workers » ne suffit
   pas). Quota : 10 000 neurons par jour, remis à zéro à 00:00 UTC. La démo a été régénérée le 2026-11-15 en FLUX (4 cases Kontext, cohérence
   des personnages vérifiée à l'œil).
2. Grille d'évaluation : pré-évaluation IA faite (EVALUATION.md §4.1) ; les
   notes humaines (§4.2) restent à recueillir auprès de 2 ou 3 évaluateurs.
3. Vidéo muette enregistrée le 2026-11-15 (`docs/video/demo_storyworld.webm`,
   67 s, hors dépôt Git). Pour une version commentée, la refaire en direct
   avec le scénario de RAPPORT.md §8.
4. Le port 8000 peut être occupé par un autre projet local : `start.bat`
   échoue alors côté API. Libérer le port avant la soutenance.

## 7. Fichiers non suivis à préserver

`Dockerfile`, `Makefile`, `docker-compose.yml`, `start.bat`, `launch-claude.bat`,
`projet_plan.md`, `StoryWorld_AI_proposition_projet.md` appartiennent à
l'utilisateur. Ils ne doivent pas être supprimés lors d'un nettoyage.
