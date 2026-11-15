import { useEffect, useState } from "react";
import { getPaletteMap } from "../services/api";
import { MOODS } from "./options";

let mapPromise = null;

const stripes = (palette) =>
  `linear-gradient(90deg, ${palette
    .map((color, i) => `${color} ${i * 20}% ${(i + 1) * 20}%`)
    .join(", ")})`;

/**
 * Carte de l'espace latent 2D du VAE de palettes : chaque cellule est la
 * palette décodée en ce point. Un clic (ou les flèches puis Entrée) déplace
 * la BD dans l'espace latent.
 */
export default function LatentMap({ z, disabled, onPick }) {
  const [map, setMap] = useState(null);
  const [error, setError] = useState(null);
  const [cursor, setCursor] = useState(null);

  useEffect(() => {
    mapPromise ??= getPaletteMap();
    mapPromise.then(setMap).catch((err) => {
      mapPromise = null;
      setError(err.message);
    });
  }, []);

  if (error) return <p className="inspector__meta">Carte latente indisponible : {error}</p>;
  if (!map) return <p className="inspector__meta">Chargement de l'espace latent…</p>;

  const e = map.extent;
  const point = cursor || z || [0, 0];
  const pos = ([x, y]) => ({
    left: `${((x + e) / (2 * e)) * 100}%`,
    top: `${((e - y) / (2 * e)) * 100}%`,
  });
  const clamp = (v) => Math.max(-e, Math.min(e, Math.round(v * 100) / 100));

  const pick = (event) => {
    if (disabled) return;
    const box = event.currentTarget.getBoundingClientRect();
    const x = ((event.clientX - box.left) / box.width) * 2 * e - e;
    const y = e - ((event.clientY - box.top) / box.height) * 2 * e;
    setCursor(null);
    onPick([clamp(x), clamp(y)]);
  };

  const keys = (event) => {
    const step = { ArrowLeft: [-0.25, 0], ArrowRight: [0.25, 0], ArrowUp: [0, 0.25], ArrowDown: [0, -0.25] }[
      event.key
    ];
    if (step) {
      event.preventDefault();
      setCursor([clamp(point[0] + step[0]), clamp(point[1] + step[1])]);
    } else if (event.key === "Enter" && cursor && !disabled) {
      event.preventDefault();
      onPick(cursor);
      setCursor(null);
    }
  };

  const labels = Object.fromEntries(MOODS);

  return (
    <div className="latent">
      <div
        className={disabled ? "latent__map is-disabled" : "latent__map"}
        role="slider"
        tabIndex={disabled ? -1 : 0}
        aria-label="Espace latent du VAE de palettes (flèches pour déplacer, Entrée pour appliquer)"
        aria-valuetext={`z = (${point[0].toFixed(2)} ; ${point[1].toFixed(2)})`}
        aria-disabled={disabled}
        onClick={pick}
        onKeyDown={keys}
      >
        {map.grid.flat().map((palette, i) => (
          <span key={i} className="latent__cell" style={{ background: stripes(palette) }} />
        ))}
        {Object.entries(map.anchors).map(([mood, coords]) => (
          <span key={mood} className="latent__anchor" style={pos(coords)}>
            {labels[mood] || mood}
          </span>
        ))}
        <span className={cursor ? "latent__dot is-pending" : "latent__dot"} style={pos(point)} />
      </div>
      <p className="inspector__meta">
        z = ({point[0].toFixed(2)} ; {point[1].toFixed(2)})
        {cursor && " · Entrée pour appliquer"}
      </p>
    </div>
  );
}
