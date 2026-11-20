import { useEffect, useState } from "react";
import { getEngines, resumeEngines } from "../services/api";

const ROWS = [
  ["text", "Scénario"],
  ["image", "Images"],
  ["judge", "Juge de vision"],
];

const LABELS = {
  groq: "Groq · gpt-oss-120b",
  cloudflare: "Cloudflare Workers AI",
  gemini: "Google Gemini",
  ollama: "Ollama (local)",
  secours: "Scénario de secours",
  nvidia: "NVIDIA NIM · FLUX.1 dev",
  pollinations: "Pollinations · FLUX.2 klein",
  flux: "Hugging Face · FLUX Kontext",
  "juge-nvidia": "NVIDIA · Nemotron VL",
  "juge-groq": "Groq · Qwen 3.8",
  "juge-cloudflare": "Cloudflare · Mistral Small",
  "juge-gemini": "Google Gemini",
};

function until(iso) {
  return new Date(iso).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
}

/** Moteurs de chaque chaîne, dans l'ordre, avec ceux en pause (quota atteint). */
export default function EngineStatus() {
  const [engines, setEngines] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    getEngines().then(setEngines, (err) => setError(err.message));
  }, []);

  if (error) return <p className="alert">{error}</p>;
  if (!engines) return <p className="engines__wait">Lecture de l'état des moteurs…</p>;
  const paused = engines.paused || {};
  const resume = async () => {
    try {
      await resumeEngines();
      setEngines(await getEngines());
    } catch (err) {
      setError(err.message);
    }
  };
  return (
    <div className="engines">
      {ROWS.map(([key, label]) => (
        <div key={key} className="engines__row">
          <span className="engines__label">{label}</span>
          <ol className="engines__chain">
            {(engines[key] || []).length === 0 && <li>désactivé</li>}
            {(engines[key] || []).map((name) => (
              <li key={name} className={paused[name] ? "is-paused" : ""}>
                {LABELS[name] || name}
                {paused[name] && <small> · en pause jusqu'à {until(paused[name].until)}</small>}
              </li>
            ))}
          </ol>
        </div>
      ))}
      {Object.keys(paused).length > 0 && (
        <p className="engines__note">
          Un moteur en pause est sauté jusqu'à l'heure indiquée (quota atteint).{" "}
          <button type="button" className="btn btn--link" onClick={resume}>
            Réessayer maintenant
          </button>
        </p>
      )}
      {engines.identity && (
        <div className="engines__row">
          <span className="engines__label">Ressemblance</span>
          <ol className="engines__chain">
            <li>{engines.identity}</li>
          </ol>
        </div>
      )}
    </div>
  );
}
