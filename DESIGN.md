---
name: StoryWorld AI
description: Atelier d'impression où une idée devient une planche de BD éditable case par case.
colors:
  ink: "#14110f"
  ink-soft: "#4a423b"
  ink-mute: "#675d52"
  paper: "#f2ecdd"
  paper-deep: "#e5dcc7"
  card: "#fbf7ec"
  bubble-white: "#ffffff"
  magenta: "#bd2658"
  cyan: "#187f96"
  yellow: "#f0b429"
typography:
  display:
    fontFamily: "Bricolage Grotesque, Segoe UI, system-ui, sans-serif"
    fontSize: "clamp(2rem, 4.4vw, 3.6rem)"
    fontWeight: 800
    lineHeight: 0.98
    letterSpacing: "-0.035em"
  headline:
    fontFamily: "Bricolage Grotesque, Segoe UI, system-ui, sans-serif"
    fontSize: "clamp(2rem, 3.4vw, 3rem)"
    fontWeight: 800
    lineHeight: 1.02
    letterSpacing: "-0.035em"
  title:
    fontFamily: "Bricolage Grotesque, Segoe UI, system-ui, sans-serif"
    fontSize: "1.5rem"
    fontWeight: 800
    lineHeight: 1.02
    letterSpacing: "-0.02em"
  body:
    fontFamily: "Instrument Sans, Segoe UI, system-ui, sans-serif"
    fontSize: "17px"
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: "Instrument Sans, Segoe UI, system-ui, sans-serif"
    fontSize: "0.82rem"
    fontWeight: 700
    lineHeight: 1.3
  caption:
    fontFamily: "Instrument Sans, Segoe UI, system-ui, sans-serif"
    fontSize: "0.78rem"
    fontWeight: 400
    lineHeight: 1.4
rounded:
  edge: "3px"
  bubble: "18px"
  pill: "999px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "20px"
  gutter: "clamp(16px, 3vw, 40px)"
components:
  button-primary:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
    rounded: "{rounded.edge}"
    padding: "9px 16px"
    height: "42px"
  button-ghost:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    rounded: "{rounded.edge}"
    padding: "9px 16px"
    height: "42px"
  button-ghost-hover:
    backgroundColor: "{colors.yellow}"
  icon-button:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    rounded: "{rounded.edge}"
    size: "40px"
  input:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    rounded: "{rounded.edge}"
    padding: "9px 11px"
  chip:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    rounded: "{rounded.pill}"
    padding: "6px 12px"
  chip-selected:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
  tab-active:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.edge}"
    padding: "8px 14px"
  panel:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    rounded: "{rounded.edge}"
    padding: "20px"
  speech-bubble:
    backgroundColor: "{colors.bubble-white}"
    textColor: "{colors.ink}"
    rounded: "{rounded.bubble}"
    padding: "8px 12px"
  panel-number:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
    padding: "2px 6px"
---

# Design System: StoryWorld AI

## Overview

**Creative North Star: "L'épreuve sur la table de l'atelier"**

L'écran est une table d'imprimeur : un papier crème pointillé (trame de 22px) sur lequel on pose des feuilles, des fiches et des tickets cernés d'encre. La planche BD est l'épreuve, au centre ; le bon de commande, l'inspecteur, l'étagère de la bibliothèque et les fiches du laboratoire sont des objets d'atelier qui la servent. Chaque objet a un trait d'encre de 2px, des coins presque vifs et une ombre franche décalée, comme un carton posé de travers sous une lampe.

La couleur vient de l'imprimerie, pas d'une marque : le noir d'encre porte la structure et les actions, les trois primaires CMJN (cyan, magenta, jaune) sont des encres d'accent, chacune avec un rôle fixe. Le vocabulaire graphique est emprunté au métier : croix de repérage aux coins de la feuille, barre de contrôle CMJN en tête, gouttières noires entre les cases, trame de points, et une animation signature où chaque case « s'imprime » en passes décalées qui se recalent.

La densité est celle d'un outil : beaucoup de petits contrôles nets (0.78 à 0.92rem, graisse 700), une grande titraille display seulement pour le titre de planche et les en-têtes de salle.

**Key Characteristics:**
- Trait d'encre 2px partout, coins de 3px, ombres décalées sans flou.
- Papier `paper` pour la table, `card` pour les feuilles posées dessus.
- CMJN en accents à rôles fixes ; le noir d'encre pour l'action primaire.
- Bricolage Grotesque 800 pour titrer, Instrument Sans pour tout le reste.
- Motifs d'imprimerie fonctionnels : repères, barre CMJN, trame, gouttières.

## Colors

Une palette d'imprimerie : encre et papier pour la structure, trois encres CMJN en accents dont chacune a un emploi précis.

### Primary
- **Noir d'encre** (`ink`) : texte, traits de 2px, fonds des boutons primaires, onglets et segments actifs, bandeau supérieur, gouttières de la planche, ombres décalées. C'est la couleur d'action et de structure.

### Secondary
- **Magenta de presse** (`magenta`) : ombre décalée du bouton primaire, pastille « AI » du logotype, byline sous le titre, cibles de suggestions, courbes du laboratoire, états d'erreur (bordure, fond mélangé à 8 %), mentions « non enregistré » en pointillé, couleur du curseur.

### Tertiary
- **Jaune de presse** (`yellow`) : survol des boutons secondaires et icônes, case sélectionnée (anneau intérieur de 6px), étape en cours, bandeau de validation (`gate`), barre d'enregistrement de l'inspecteur, ombre de l'onglet actif, sélection de texte.
- **Cyan de presse** (`cyan`) : anneau de focus clavier (3px, décalé de 2px), avis informatifs (bordure, fond à 9 %), messages de l'inspecteur. Jamais en texte courant (contraste trop juste).

### Neutral
- **Papier de table** (`paper`) : fond de page sous la trame de points, fond des cases vides et des fiches de personnage.
- **Papier fort** (`paper-deep`) : rayures de la jauge, filets légers des listes et tableaux, survol des puces, texte du bandeau inactif.
- **Feuille d'épreuve** (`card`) : surface de tout objet posé (feuille, panneaux, champs, boutons secondaires).
- **Blanc de bulle** (`bubble-white`) : uniquement les bulles de dialogue et leur queue.
- **Encre diluée** (`ink-soft`) : texte secondaire, synopsis, aides.
- **Encre grise** (`ink-mute`) : métadonnées, compteurs, pointillés des préréglages.

### Named Rules
**La règle des encres assignées.** Chaque encre CMJN garde son emploi : magenta pour l'action et l'alerte, jaune pour l'état et la sélection, cyan pour le focus et l'information. On n'échange pas les rôles pour varier.

**La règle du papier posé.** Un objet interactif ou un panneau vit sur `card` ; la table reste `paper`. Pas d'autre fond de surface.

**La règle des teintes mélangées.** Les fonds teintés se fabriquent par `color-mix` d'une encre avec `card` ou `paper` (8 à 40 %), jamais par une nouvelle valeur en dur.

## Typography

**Display Font:** Bricolage Grotesque (repli Segoe UI, system-ui), axe optique 12–96, graisses 400–800
**Body Font:** Instrument Sans (repli Segoe UI, system-ui), graisses 400–700, italique disponible

**Character:** Un grotesque expressif et serré en 800 pour les titres, comme une titraille de couverture ; un sans net et neutre pour l'outil. Les chiffres (compteurs, numéros de case, métriques) sont en `tabular-nums`.

### Hierarchy
- **Display** (800, clamp(2rem, 4.4vw, 3.6rem), 0.98) : titre de planche dans le bandeau de couverture, éditable sur place.
- **Headline** (800, clamp(2rem, 3.4vw, 3rem), 1.02) : en-têtes de salle (Bibliothèque, Laboratoire) et accroche de l'épreuve vierge.
- **Title** (800, 1.3 à 1.6rem) : en-têtes de panneaux (bon de commande 1.6rem, fiche labo 1.5rem, inspecteur 1.3rem) ; aussi les valeurs chiffrées (stepper 1.5rem, métriques 1.25rem).
- **Body** (400, 17px, 1.55) : texte courant ; synopsis à 1.02rem limité à 68ch, paragraphes d'introduction à 46–72ch.
- **Label** (700, 0.82–0.92rem) : libellés de champs, boutons, onglets, étapes. Pas de capitales forcées.
- **Caption** (400–700, 0.74–0.8rem) : aides, métadonnées, mentions IA, colophon.

### Named Rules
**La règle de la titraille unique.** Bricolage Grotesque ne sert qu'aux titres, numéros de case et chiffres mis en avant ; tout texte d'interface est en Instrument Sans.

## Layout

Bandeau noir pleine largeur, puis un plan de travail centré de 1680px maximum avec une gouttière latérale `gutter` (16 à 40px). Sans planche : grille à deux colonnes, bon de commande collant de 300 à 360px à gauche, épreuve vierge à droite. Avec planche : barre d'outils (exports à gauche, bascule Lecture / Atelier à droite), puis la feuille ; en mode Atelier, un inspecteur collant de 300 à 340px à droite ; en mode Lecture, la feuille est centrée à 980px maximum.

La planche est une grille BD de 6 colonnes sur fond d'encre, gouttières clamp(8px, 1.1vw, 14px) ; les cases occupent 2, 3, 4 ou 6 colonnes, hauteur minimale clamp(180px, 22vw, 320px) (500px pour une case pleine largeur). Bibliothèque : étagère en `auto-fill` de couvertures 3:4 de 190px minimum. Laboratoire : fiches en `auto-fit` de 270px minimum.

Rythme d'espacement : pas réguliers de 4, 8, 12, 16 et 20px pour les contrôles et panneaux, 22–28px entre blocs de salle.

Adaptation : sous 1180px l'inspecteur passe sous la feuille ; sous 960px le bon de commande et l'épreuve vierge s'empilent ; sous 640px la planche passe à une colonne de cases carrées, l'étagère à deux colonnes et l'ombre de la feuille se réduit à 5px.

## Elevation & Depth

La profondeur est structurelle et franche : des ombres décalées pleines, sans flou ni transparence, qui disent « objet posé sur la table ». Plus l'objet est important, plus le décalage est grand. L'interaction se joue sur ce décalage : un bouton primaire se soulève au survol (ombre agrandie, translation de -1px) et s'enfonce au clic (ombre réduite, translation de +2px).

### Shadow Vocabulary
- **Feuille** (`box-shadow: 8px 8px 0 var(--ink)`) : feuille d'épreuve et épreuve vierge ; 5px sous 640px.
- **Panneau** (`box-shadow: var(--shadow)` = 5px 5px 0 encre) : bon de commande, inspecteur, fiches labo, couvertures de livre.
- **Contrôle** (`box-shadow: var(--shadow-soft)` = 3px 3px 0 encre) : boutons secondaires, bascule segmentée, bandeau de validation.
- **Action** (`box-shadow: 3px 3px 0 var(--magenta)`) : bouton primaire ; 5px au survol, 1px à l'appui.
- **Repère** (`box-shadow: 3px 3px 0 var(--yellow)`) : onglet actif du bandeau.
- **Bulle** (`box-shadow: 2px 2px 0 var(--ink)`) : bulles de dialogue.

### Named Rules
**La règle de l'ombre franche.** Toute ombre est un décalage plein `x y 0` d'une encre de la palette. Aucun flou, aucune ombre grise diffuse.

**La règle du désactivé à plat.** Un contrôle désactivé perd son ombre et passe à 45 % d'opacité.

## Shapes

Coins presque vifs de 3px (`edge`) sur tous les rectangles : panneaux, champs, boutons, onglets. La feuille d'épreuve et les cases n'ont aucun arrondi. Deux exceptions de forme, chacune à un emploi : la pilule (`pill`) pour les puces de choix et étiquettes, l'arrondi de 18px (`bubble`) pour les bulles de dialogue, avec leur queue biaisée à 38°. Les numéros d'étape sont des disques cernés de 22px ; les croix de repérage sont des cercles barrés de 22px.

Les bordures sont des traits d'encre de 2px (1.5px pour les petits éléments, 3px pour le filet sous le titre de couverture et sous les en-têtes de salle). Le pointillé signale le provisoire ou l'éditable : préréglages, mention « non enregistré », titre éditable au survol, emplacement vide.

## Components

### Buttons
Tactiles et lourds, comme des touches de presse.
- **Shape :** coins de 3px, trait d'encre 2px, hauteur minimale 42px (34px en petit).
- **Primary :** fond encre, texte papier, ombre magenta 3px ; pictogramme à gauche. Survol : soulevé, ombre 5px ; appui : enfoncé, ombre 1px. Transition 140ms ease-out.
- **Ghost :** fond `card`, texte encre, ombre encre 3px ; survol en fond jaune.
- **Link :** texte `ink-soft` souligné 2px (décalage 4px), magenta au survol.
- **Icon button :** carré de 40px (32px sur l'étagère), fond `card`, jaune au survol ou à l'état actif.

### Chips
- **Style :** pilule, trait 2px, fond `card`, 0.86rem en 600 ; peut porter une pastille de couleur CMJN de 10px.
- **State :** sélectionnée en fond encre, texte papier ; survol en `paper-deep`. Les préréglages d'idée sont des étiquettes en pointillé gris qui deviennent pleines au survol.

### Cards / Containers
- **Corner Style :** 3px.
- **Background :** `card`.
- **Shadow Strategy :** ombre Panneau (5px) pour les panneaux principaux ; aucune ombre pour les tickets et boîtes secondaires.
- **Border :** trait d'encre 2px ; l'en-tête est séparé par un filet de 2px.
- **Internal Padding :** 16 à 20px.

### Inputs / Fields
- **Style :** trait d'encre 2px, fond `card`, coins 3px, 0.95rem ; libellé en 700 au-dessus, compteur en `tabular-nums` à droite.
- **Focus :** anneau cyan de 3px décalé de 2px (global).
- **Error / Disabled :** désactivé à 60 % d'opacité ; erreurs dans un encadré magenta à fond mélangé.

### Navigation
- **Bandeau :** fond encre, logotype Bricolage 800 avec pastille « AI » magenta inclinée de -4°. Onglets en texte `paper-deep` 700 ; survol par un cadre 2px ; onglet actif sur fond papier avec ombre jaune 3px.
- **Bascule segmentée :** segments séparés par des traits d'encre, segment actif en fond encre.
- **Onglets d'inspecteur :** grille de 4 onglets de 44px, actif en fond encre.
- **Ticket d'étapes :** disques numérotés ; fait en encre pleine, en cours en jaune, à venir en gris.

### Feuille d'épreuve (signature)
Feuille `card` sans arrondi, ombre de 8px, croix de repérage aux quatre coins, barre de contrôle CMJN (six pavés 18×10px) au-dessus du titre display, byline magenta, synopsis, jauge d'impression rayée. Les cases sont posées dans une grille d'encre ; chaque case porte son numéro en pavé d'encre en bas à droite. Sélection : anneau intérieur jaune de 6px cerné d'encre ; focus : anneau intérieur cyan de 4px.

### Bulle de dialogue
Blanc de bulle, trait d'encre 2px, arrondi 18px, ombre encre 2px, 600 à clamp(0.78rem, 0.95vw, 0.92rem), au plus 34ch. Posée sur l'image en haut à gauche, à droite sur les cases paires ou selon le choix de l'utilisateur ; la queue suit le côté.

### Impression d'une case (signature de mouvement)
L'image arrive en passe noire balayée de haut en bas (clip-path), puis trois copies teintées cyan, magenta et jaune décalées de 5 à 10px se superposent en multiplication et se recalent, sous une trame qui s'efface ; 1600ms. Pendant la génération, une bande de rouleau CMJN balaie la case vide en boucle (1200ms). Tout est neutralisé par `prefers-reduced-motion`.

### Étagère de la bibliothèque
Couvertures 3:4 cernées, ombre 5px, titre display sur un dégradé d'encre en pied ; une planche d'encre de 12px sous chaque rangée. Survol : la couverture se lève de 6px et pivote de -1° (200ms).

## Do's and Don'ts

### Do:
- **Do** cerner chaque objet posé d'un trait d'encre de 2px et lui donner des coins de 3px.
- **Do** exprimer la profondeur par un décalage plein `x y 0` : 8px pour la feuille, 5px pour les panneaux, 3px pour les contrôles.
- **Do** garder chaque encre à son rôle : magenta action et alerte, jaune état et sélection, cyan focus et information.
- **Do** réutiliser les variables de `index.css` et fabriquer les teintes par `color-mix` avec `card` ou `paper`.
- **Do** dessiner les pictogrammes en SVG 20×20, trait unique de 2px, extrémités carrées, angles en onglet.
- **Do** garder les motifs d'imprimerie fonctionnels : repères et barre CMJN sur la feuille, trame sur les emplacements vides, pointillé pour le provisoire.
- **Do** neutraliser toute animation sous `prefers-reduced-motion`.

### Don't:
- **Don't** utiliser d'ombre floue ou grise : l'ombre est toujours une encre pleine décalée.
- **Don't** arrondir au-delà de 3px hors des puces (pilule) et des bulles (18px).
- **Don't** poser du texte courant en cyan ou en jaune sur papier : contraste insuffisant.
- **Don't** introduire une couleur hors palette ni un dégradé décoratif ; le seul dégradé est le voile d'encre sous les titres de couverture et la bande du rouleau.
- **Don't** utiliser Bricolage Grotesque pour les libellés ou le texte d'interface.
- **Don't** recourir à des caractères ou emojis comme icônes.
