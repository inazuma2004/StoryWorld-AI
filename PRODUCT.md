# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Créateur sans compétence artistique** (source : cahier des charges §4) : saisit une
  idée, choisit genre, style, langue, public ; valide et modifie le scénario ; régénère
  une case ; exporte la BD.
- **Enseignant / formateur** (§4) : mode éducatif pour illustrer un concept en classe.
- **Jury de soutenance** — *hypothèse non confirmée par l'utilisateur* : public prioritaire
  de cette version ; la démo est projetée et doit dérouler le scénario §10 en quelques minutes.

## Product Purpose

StoryWorld AI transforme une idée en bande dessinée courte (3 à 12 cases) : scénario
structuré, personnages, illustrations, bulles, export PDF et images. Projet de 5e année
EMSI (module IA générative textuelle et visuelle), binôme Lamzouri Ishak / Amrani Ismail,
encadrant Hicham Bouchtib. Succès = critères d'acceptation §15 du cahier des charges.

## Positioning

Chaîne complète idée → planche imprimable, où chaque case reste éditable et
régénérable seule, avec un laboratoire VAE / DCGAN qui explique les modèles génératifs.

## Operating Context

Application locale (FastAPI + React) lancée sur un portable, souvent projetée au
vidéoprojecteur pendant la soutenance (*hypothèse*). Lecture possible sur mobile.
Génération réelle via Gemini (quotas) ; démo pré-générée si réseau ou quota absent.

## Capabilities and Constraints

- Voir `docs/CONFORMITE.md` (BF-01 à BF-31) et `docs/ARCHITECTURE.md`.
- Interface en français (*hypothèse*) ; histoires générables en fr / en / ar.
- React 19 + Vite, aucune librairie UI ; tokens dans `frontend/src/index.css`.

## Brand Commitments

- Nom : StoryWorld AI.
- Direction visuelle imposée par `AGENTS.md` : « atelier d'impression » (encre, papier,
  CMJN, ombres franches). Réutiliser les tokens existants.
- Mention obligatoire « généré par IA » et limites annoncées (cahier des charges §16).

## Evidence on Hand

- Démo réelle : `src/storyworld/demo/assets/` (« Le Gardien des Jardins de Casa »).
- Mesures : `docs/evaluation/` (JSON valides 100 %, parcours complet 100 % sur 8 cas).
- Aucun témoignage ni utilisateur réel : ne pas en inventer.

## Product Principles

1. La planche est le produit : tout le reste la sert.
2. Rien ne se perd : chaque étape est relançable, chaque modification versionnée.
3. Honnêteté sur l'IA : générée, limitée, mesurée.
4. Une démo doit réussir même sans réseau.

## Accessibility & Inclusion

WCAG 2.2 AA visé : contraste suffisant au vidéoprojecteur, navigation clavier,
`prefers-reduced-motion` respecté.
