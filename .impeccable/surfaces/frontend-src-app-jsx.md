---
version: 1
slug: "frontend-src-app-jsx"
primary_target: "frontend/src/App.jsx"
related_targets: ["frontend/src/components/StoryViewer.jsx","frontend/src/components/Library.jsx","frontend/src/components/LabPanel.jsx"]
---

# Surface : atelier StoryWorld AI (frontend/src/App.jsx)

Mode : Operate. Public : créateur sans compétence ; jury de soutenance en projection (hypothèse).
Tâche : idée → scénario validé → planche illustrée case par case → édition ciblée → PDF.
Contraintes : React 19 sans librairie UI, tokens de index.css, interface en français,
WCAG AA, prefers-reduced-motion, 390 / 768 / 1440.

## Direction contract

THESIS: L'écran est une épreuve d'imprimerie posée sur la table de l'atelier : la planche BD,
au format page, occupe le centre ; tout le reste (bon de commande, inspecteur) la sert.
Refus du gabarit « formulaire à gauche + cartes empilées à droite ».

OWN-WORLD: papier `--paper` sur table, feuille d'épreuve `--card` avec repères de coupe et
croix de repérage aux coins, barre de contrôle CMJN en tête de feuille, gouttières encre,
bulles blanches cernées d'encre posées sur les images, ombres franches décalées (monde
neobrutaliste d'impression choisi par AGENTS.md), pictos SVG à trait unique 2px.

STORY: le visiteur comprend que l'IA écrit puis imprime la BD sous ses yeux, croit qu'il
garde la main (chaque case se corrige seule), et exporte un PDF lisible.

FIRST VIEWPORT: sans planche : bon de commande (≈360px) à gauche, épreuve vierge à cases
fantômes à droite. Avec planche : la feuille d'épreuve pleine largeur utile, titre en
bandeau de couverture, cases en grille BD ; bascule Lecture / Atelier en haut à droite de
la feuille ; en Atelier, inspecteur ancré à droite (bas d'écran sur mobile). Action
primaire : « Générer la planche », puis « Télécharger le PDF ».

FORM: planche BD comme épreuve d'atelier, sélection de case + inspecteur ; signature :
chaque case arrive « imprimée » — passes cyan, magenta, jaune en léger défaut de repérage
qui se recalent sur le noir, balayage de haut en bas. Concept roll skipped (no seed) — disclosed to the user: the world is pinned by the AGENTS.md brand commitment « atelier d'impression (encre, papier, CMJN, ombres franches) » ; the surface concept was chosen by the agent from its own plan after the user declined the questions and said « compléter le projet de A à Z » — it is not user-pinned.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
