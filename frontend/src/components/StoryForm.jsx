import { useEffect, useState } from "react";
import Icon from "./Icon";
import { MOODS } from "./options";

const GENRES = [
  ["aventure", "Aventure"],
  ["fantastique", "Fantastique"],
  ["science-fiction", "Science-fiction"],
  ["comedie", "Comédie"],
  ["educatif", "Éducatif"],
];

const STYLES = [
  ["comics", "Comics", "magenta"],
  ["manga", "Manga", "ink"],
  ["cartoon", "Cartoon", "yellow"],
  ["aquarelle", "Aquarelle", "cyan"],
];

const AUDIENCES = [
  ["enfant", "Enfant"],
  ["adolescent", "Adolescent"],
  ["adulte", "Adulte"],
];

const LANGUAGES = [
  ["fr", "Français"],
  ["en", "English"],
  ["ar", "العربية"],
];

const MODES = [
  ["guide", "Guidé", "Vous validez le scénario avant les illustrations."],
  ["express", "Express", "Tout est généré d'un trait."],
  ["educatif", "Éducatif", "Explique un concept (réseaux, climat…)."],
  ["adaptation", "Adaptation", "Adapte un texte que vous collez."],
];

const IDEA_PRESETS = [
  "Un robot jardinier fait refleurir les jardins de Casablanca",
  "Une pirate des étoiles cherche la dernière boussole",
  "Le chat détective de Fès enquête sur un tapis volé",
];

export default function StoryForm({ onSubmit, onDemo, onClose, busy, progress, error, hasStory }) {
  const [idea, setIdea] = useState("");
  const [genre, setGenre] = useState("aventure");
  const [style, setStyle] = useState("comics");
  const [audience, setAudience] = useState("enfant");
  const [language, setLanguage] = useState("fr");
  const [panelCount, setPanelCount] = useState(4);
  const [mode, setMode] = useState("guide");
  const [mood, setMood] = useState("joyeuse");
  const [author, setAuthor] = useState("");
  const [elapsed, setElapsed] = useState(0);
  const [localError, setLocalError] = useState(null);
  const loading = busy;
  const maxLength = mode === "adaptation" ? 4000 : 600;

  useEffect(() => {
    if (!loading) return undefined;
    const started = Date.now();
    const id = setInterval(() => setElapsed(Math.round((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(id);
  }, [loading]);

  const handleSubmit = (event) => {
    event.preventDefault();
    const trimmed = idea.trim();
    if (!trimmed) {
      setLocalError("Décrivez une idée avant de lancer la génération.");
      return;
    }
    setLocalError(null);
    setElapsed(0);
    onSubmit({
      idea: trimmed,
      genre,
      style,
      audience,
      language,
      panel_count: panelCount,
      mode,
      mood,
      author: author.trim(),
    });
  };
  const shownError = localError || error;

  const changePanelCount = (delta) => {
    setPanelCount((value) => Math.max(1, Math.min(12, value + delta)));
  };

  return (
    <section className="brief" aria-labelledby="brief-title">
      <div className="brief__head">
        <h2 id="brief-title">{hasStory ? "Nouvelle planche" : "Bon de commande"}</h2>
        {onClose && (
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Replier le bon de commande">
            <Icon name="close" />
          </button>
        )}
      </div>

      <form onSubmit={handleSubmit} className="brief__form" noValidate>
        <fieldset className="field fieldset">
          <legend>Mode de création</legend>
          <div className="choices">
            {MODES.map(([value, label, hint]) => (
              <label key={value} className="choice" title={hint}>
                <input
                  type="radio"
                  name="mode"
                  value={value}
                  checked={mode === value}
                  onChange={() => setMode(value)}
                />
                <span>{label}</span>
              </label>
            ))}
          </div>
          <p className="field__help">{MODES.find(([value]) => value === mode)[2]}</p>
        </fieldset>

        <div className="field">
          <label htmlFor="idea">
            {mode === "adaptation" ? "Texte à adapter" : "Idée de départ"}
          </label>
          <textarea
            id="idea"
            rows={mode === "adaptation" ? 8 : 3}
            placeholder="Ex. un robot jardinier qui fait refleurir les jardins de Casablanca"
            value={idea}
            onChange={(event) => setIdea(event.target.value)}
            maxLength={maxLength}
            aria-describedby="idea-help"
          />
          <p id="idea-help" className="field__help">
            {idea.trim().length}/{maxLength} — un lieu, un personnage, un enjeu.
          </p>
          <div className="presets" aria-label="Idées d'exemple">
            {IDEA_PRESETS.map((preset) => (
              <button
                key={preset}
                type="button"
                className="preset"
                onClick={() => setIdea(preset)}
              >
                {preset}
              </button>
            ))}
          </div>
        </div>

        <fieldset className="field fieldset">
          <legend>Genre</legend>
          <div className="choices">
            {GENRES.map(([value, label]) => (
              <label key={value} className="choice">
                <input
                  type="radio"
                  name="genre"
                  value={value}
                  checked={genre === value}
                  onChange={() => setGenre(value)}
                />
                <span>{label}</span>
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset className="field fieldset">
          <legend>Style visuel</legend>
          <div className="choices">
            {STYLES.map(([value, label, tone]) => (
              <label key={value} className="choice choice--style">
                <input
                  type="radio"
                  name="style"
                  value={value}
                  checked={style === value}
                  onChange={() => setStyle(value)}
                />
                <span>
                  <i className={`swatch swatch--${tone}`} aria-hidden="true" />
                  {label}
                </span>
              </label>
            ))}
          </div>
        </fieldset>

        <div className="field-row">
          <div className="field">
            <label htmlFor="audience">Public</label>
            <select
              id="audience"
              value={audience}
              onChange={(event) => setAudience(event.target.value)}
            >
              {AUDIENCES.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="mood">Ambiance</label>
            <select id="mood" value={mood} onChange={(event) => setMood(event.target.value)}>
              {MOODS.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="language">Langue</label>
            <select
              id="language"
              value={language}
              onChange={(event) => setLanguage(event.target.value)}
            >
              {LANGUAGES.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="field">
          <span className="field__label" id="panel-count-label">
            Nombre de cases
          </span>
          <div className="stepper" role="group" aria-labelledby="panel-count-label">
            <button
              type="button"
              onClick={() => changePanelCount(-1)}
              disabled={panelCount <= 1 || loading}
              aria-label="Retirer une case"
            >
              −
            </button>
            <output aria-live="polite">{panelCount}</output>
            <button
              type="button"
              onClick={() => changePanelCount(1)}
              disabled={panelCount >= 12 || loading}
              aria-label="Ajouter une case"
            >
              +
            </button>
            <span className="stepper__hint">1 à 12 cases</span>
          </div>
        </div>

        <div className="field">
          <label htmlFor="author">Auteur (page de couverture)</label>
          <input
            id="author"
            className="input"
            value={author}
            maxLength={120}
            onChange={(event) => setAuthor(event.target.value)}
            placeholder="Votre nom"
          />
        </div>

        <button type="submit" className="btn btn--primary" disabled={loading}>
          {loading ? (
            <>
              <span className="dots" aria-hidden="true">
                <i />
                <i />
                <i />
              </span>
              Génération… {elapsed}s
            </>
          ) : (
            "Générer la planche"
          )}
        </button>

        {loading && (
          <p className="status" role="status">
            {progress || "Génération en cours…"}
          </p>
        )}

        <button type="button" className="btn btn--link" onClick={onDemo} disabled={loading}>
          <Icon name="book" /> Ou ouvrir la planche de démonstration
        </button>

        {shownError && (
          <div className="error" role="alert" aria-live="assertive">
            <strong>La génération n'a pas abouti.</strong>
            <span>{shownError}</span>
            <span className="error__hint">
              Vérifiez que l'API est démarrée, puis relancez.
            </span>
          </div>
        )}
      </form>
    </section>
  );
}
