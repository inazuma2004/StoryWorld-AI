import { useCallback, useEffect, useState } from "react";
import { getLabStatus, mediaUrl, trainLabModel } from "../services/api";
import EngineStatus from "./EngineStatus";

const DEMO_OPTIONS = {
  epochs: 1,
  limit_batches: 10,
  batch_size: 32,
  latent_dim: 16,
};

const METRIC_LABELS = {
  loss: "perte totale",
  reconstruction: "reconstruction",
  kl: "divergence KL",
  d_loss: "perte discriminateur",
  g_loss: "perte générateur",
  mse: "erreur quadratique (MSE)",
  diversity: "diversité des échantillons",
};

export default function LabPanel() {
  const [status, setStatus] = useState(null);
  const [loadingModel, setLoadingModel] = useState(null);
  const [loadingStatus, setLoadingStatus] = useState(true);
  const [error, setError] = useState(null);
  const [cacheKey, setCacheKey] = useState(() => Date.now());
  // Résultat de la dernière démo courte, affiché à côté de l'entraînement complet.
  const [demo, setDemo] = useState({});

  const refresh = useCallback(async () => {
    setLoadingStatus(true);
    try {
      setStatus(await getLabStatus());
      setError(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingStatus(false);
    }
  }, []);

  useEffect(() => {
    let alive = true;
    getLabStatus()
      .then((data) => alive && setStatus(data))
      .catch((err) => alive && setError(err.message))
      .finally(() => alive && setLoadingStatus(false));
    return () => {
      alive = false;
    };
  }, []);

  const handleTrain = async (model) => {
    setError(null);
    setLoadingModel(model);
    try {
      const result = await trainLabModel(model, DEMO_OPTIONS);
      setDemo((current) => ({ ...current, [model]: result.samples }));
      setCacheKey(Date.now());
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingModel(null);
    }
  };

  return (
    <section className="room lab" aria-labelledby="lab-title">
      <header className="room__head lab__head">
        <h2 id="lab-title">Laboratoire IA</h2>
        <button
          type="button"
          className="btn btn--ghost btn--small"
          onClick={refresh}
          disabled={loadingStatus || loadingModel !== null}
        >
          {loadingStatus ? "Actualisation…" : "Actualiser l'état"}
        </button>
      </header>

      <p className="room__lede">
        Les trois familles du module servent à fabriquer chaque BD : la diffusion
        FLUX.1 dessine les cases, un VAE choisit la palette, un DCGAN imprime la
        trame. Plus bas, les mêmes architectures entraînées sur Fashion-MNIST
        servent de banc d'essai pédagogique.
      </p>

      <h3 className="lab__section">État des moteurs</h3>
      <p className="room__lede">
        Chaque tâche a sa chaîne de fournisseurs gratuits : si l'un atteint son quota, il est
        mis en pause et le suivant prend le relais.
      </p>
      <EngineStatus />

      <h3 className="lab__section">Dans la chaîne de génération</h3>
      <div className="lab__grid">
        <article className="lab-card">
          <header className="lab-card__head">
            <h3>Diffusion FLUX.1</h3>
            <span className="tag">cases et portraits</span>
          </header>
          <p className="lab-card__desc">
            FLUX.1 [schnell] (texte → image, 4 étapes) dessine les portraits. FLUX.1
            Kontext (image → image) part du portrait, l'encode dans l'espace latent de
            son VAE et le débruite vers la scène : même personnage dans chaque case.
          </p>
          <LabImages
            available={status?.diffusion?.available}
            images={(status?.diffusion?.samples || []).slice(0, 2).map((url, i) => [`Case récente ${i + 1}`, url])}
            cacheKey={cacheKey}
          />
        </article>
        <article className="lab-card">
          <header className="lab-card__head">
            <h3>VAE de palettes</h3>
            <span className="tag">espace latent 2D</span>
          </header>
          <p className="lab-card__desc">
            Chaque palette (5 couleurs) est encodée en un point du plan. Chaque
            ambiance occupe une région ; la palette décodée est injectée dans le
            prompt de diffusion. Déplacez la BD dans ce plan depuis l'onglet Planche.
          </p>
          <LabImages
            available={Boolean(status?.in_app?.palette_vae?.history)}
            images={[["Carte latente décodée", status?.in_app?.palette_vae?.map]]}
            cacheKey={cacheKey}
          />
          <Metrics history={status?.in_app?.palette_vae?.history} keys={["loss"]} />
        </article>
        <article className="lab-card">
          <header className="lab-card__head">
            <h3>DCGAN de trames</h3>
            <span className="tag">textures d'impression</span>
          </header>
          <p className="lab-card__desc">
            Générateur entraîné contre un discriminateur sur des trames d'imprimerie
            (points, hachures, ondulations). Un vecteur z par BD donne la trame de la
            couverture et du PDF.
          </p>
          <LabImages
            available={Boolean(status?.in_app?.screentone_dcgan?.history)}
            images={[["Trames générées", status?.in_app?.screentone_dcgan?.samples]]}
            cacheKey={cacheKey}
          />
          <Metrics history={status?.in_app?.screentone_dcgan?.history} keys={["d_loss", "g_loss", "diversity"]} />
        </article>
      </div>

      <h3 className="lab__section">Banc d'essai Fashion-MNIST</h3>

      {error && (
        <div className="error" role="alert">
          <strong>Le laboratoire est indisponible.</strong>
          <span>{error}</span>
        </div>
      )}

      <div className="lab__grid">
        <article className="lab-card">
          <header className="lab-card__head">
            <h3>VAE</h3>
            <span className="tag">reconstruction</span>
          </header>
          <p className="lab-card__desc">
            En haut, les images originales ; en bas, leurs reconstructions. La
            frise du bas interpole deux vecteurs latents.
          </p>
          <LabImages
            available={status?.vae?.available}
            images={[
              ["Reconstructions (15 epochs)", status?.vae?.samples?.reconstructions],
              ["Interpolation latente", status?.vae?.samples?.interpolation],
            ]}
            cacheKey={cacheKey}
          />
          {demo.vae && (
            <LabImages
              available
              images={[["Démo courte : 1 epoch, 10 lots", demo.vae.reconstructions]]}
              cacheKey={cacheKey}
            />
          )}
          <Metrics history={status?.vae?.history} keys={["loss", "reconstruction", "kl", "mse"]} />
          <button
            type="button"
            className="btn btn--primary btn--small"
            onClick={() => handleTrain("vae")}
            disabled={loadingModel !== null}
          >
            {loadingModel === "vae" ? "Entraînement du VAE…" : "Entraîner le VAE (démo)"}
          </button>
        </article>

        <article className="lab-card">
          <header className="lab-card__head">
            <h3>DCGAN</h3>
            <span className="tag">génération</span>
          </header>
          <p className="lab-card__desc">
            Échantillons du générateur après 15 epochs : vêtements variés et
            reconnaissables, diversité stable (pas de mode collapse). Un
            entraînement court reste bruité.
          </p>
          <LabImages
            available={status?.dcgan?.available}
            images={[["Échantillons générés (15 epochs)", status?.dcgan?.samples?.samples]]}
            cacheKey={cacheKey}
          />
          {demo.dcgan && (
            <LabImages
              available
              images={[["Démo courte : 1 epoch, 10 lots", demo.dcgan.samples]]}
              cacheKey={cacheKey}
            />
          )}
          <Metrics history={status?.dcgan?.history} keys={["d_loss", "g_loss", "diversity"]} />
          <button
            type="button"
            className="btn btn--primary btn--small"
            onClick={() => handleTrain("dcgan")}
            disabled={loadingModel !== null}
          >
            {loadingModel === "dcgan"
              ? "Entraînement du DCGAN…"
              : "Entraîner le DCGAN (démo)"}
          </button>
        </article>

      </div>

      <section className="tool-box" aria-labelledby="compare-title">
        <h3 id="compare-title">Comparaison VAE / GAN / diffusion</h3>
        <table className="compare">
          <thead>
            <tr>
              <th scope="col">Critère</th>
              <th scope="col">VAE</th>
              <th scope="col">DCGAN</th>
              <th scope="col">Diffusion</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">Principe</th>
              <td>Encodeur/décodeur + espace latent régularisé (KL)</td>
              <td>Générateur contre discriminateur</td>
              <td>Débruitage itératif guidé par le texte</td>
            </tr>
            <tr>
              <th scope="row">Qualité visuelle</th>
              <td>Floue mais fidèle (MSE faible)</td>
              <td>Nette mais instable</td>
              <td>Élevée, contrôlable par prompt</td>
            </tr>
            <tr>
              <th scope="row">Stabilité</th>
              <td>Stable (une seule perte)</td>
              <td>Fragile : mode collapse si la diversité chute</td>
              <td>Stable (modèle préentraîné)</td>
            </tr>
            <tr>
              <th scope="row">Coût dans le projet</th>
              <td>Entraînement CPU en minutes</td>
              <td>Entraînement CPU en minutes</td>
              <td>API hébergée, quotas</td>
            </tr>
            <tr>
              <th scope="row">Rôle dans StoryWorld</th>
              <td>Palette de chaque BD (espace latent 2D)</td>
              <td>Trame de couverture et de planche</td>
              <td>Portraits et cases (FLUX.1 schnell et Kontext)</td>
            </tr>
          </tbody>
        </table>
      </section>

      <aside className="notice">
        <strong>Démo courte</strong>
        <p>
          Les boutons « Entraîner (démo) » lancent 1 epoch sur 10 lots, sur CPU, à côté
          des résultats complets (15 epochs sur les 60 000 images), qu'ils ne remplacent
          pas. Entraînement complet en ligne de commande :
        </p>
        <code>python -m storyworld.lab.train --model vae --epochs 15 --output-dir data/lab</code>
      </aside>
    </section>
  );
}

function LabImages({ available, images, cacheKey }) {
  if (!available) {
    return (
      <div className="panel__placeholder lab-placeholder">
        <span className="halftone" aria-hidden="true" />
        <span>Aucun artefact disponible.</span>
        <span className="panel__placeholder-hint">Lancez une démo pour générer les images.</span>
      </div>
    );
  }
  return (
    <div className={images.length > 2 ? "lab-images lab-images--grid" : "lab-images"}>
      {images.map(([label, url]) =>
        url ? (
          <figure key={label}>
            <img src={`${mediaUrl(url)}?v=${cacheKey}`} alt={label} loading="lazy" />
            <figcaption>{label}</figcaption>
          </figure>
        ) : null,
      )}
    </div>
  );
}

function Metrics({ history, keys }) {
  if (!history) return null;
  const values = keys.filter(
    (key) => Array.isArray(history[key]) && history[key].length > 0,
  );

  if (values.length === 0) return null;
  return (
    <dl className="lab-metrics">
      {values.map((key) => (
        <div key={key}>
          <dt>{METRIC_LABELS[key] || key}</dt>
          <dd>
            {history[key][history[key].length - 1].toFixed(3)}
            <Sparkline values={history[key]} label={METRIC_LABELS[key] || key} />
          </dd>
        </div>
      ))}
    </dl>
  );
}

/** Courbe d'apprentissage avec axes : min / max mesurés et nombre de points. */
/** Moyennes par paquets : une courbe par lot (14 000 points) devient lisible. */
function smooth(values, buckets = 100) {
  if (values.length <= buckets * 2) return values;
  const size = values.length / buckets;
  return Array.from({ length: buckets }, (_, b) => {
    const slice = values.slice(Math.floor(b * size), Math.floor((b + 1) * size));
    return slice.reduce((sum, v) => sum + v, 0) / slice.length;
  });
}

function Sparkline({ values, label }) {
  if (values.length < 2) return null;
  const curve = smooth(values);
  const min = Math.min(...curve);
  const max = Math.max(...curve);
  const span = max - min || 1;
  const points = curve
    .map((value, i) => `${(i / (curve.length - 1)) * 200},${58 - ((value - min) / span) * 54}`)
    .join(" ");
  return (
    <figure className="curve">
      <svg viewBox="0 0 200 60" preserveAspectRatio="none" role="img" aria-label={`${label} : de ${values[0].toFixed(3)} à ${values[values.length - 1].toFixed(3)} sur ${values.length} mesures`}>
        <line x1="0" y1="58" x2="200" y2="58" className="curve__axis" />
        <polyline points={points} />
      </svg>
      <figcaption>
        <span>max {max.toFixed(2)}</span>
        <span>{values.length} mesures</span>
        <span>min {min.toFixed(2)}</span>
      </figcaption>
    </figure>
  );
}
