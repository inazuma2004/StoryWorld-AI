"""Modèles génératifs maison utilisés dans la génération des BD.

- ``palette_vae`` : VAE dont l'espace latent 2D organise les palettes de couleurs
  par ambiance ; la palette décodée est injectée dans le prompt de diffusion.
- ``screentone_gan`` : DCGAN qui génère les trames BD (points, hachures) des
  couvertures et des fonds de planche.

Les poids entraînés sont livrés dans ``weights/`` (quelques Mo) ; la commande
``python -m storyworld.generative.train`` les réentraîne en quelques minutes sur CPU.
"""
