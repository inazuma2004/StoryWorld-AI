import { trameUrl } from "../services/api";
import Icon from "./Icon";
import LatentMap from "./LatentMap";
import { MOODS } from "./options";

const STYLES = [
  ["comics", "Comics"],
  ["manga", "Manga"],
  ["cartoon", "Cartoon"],
  ["aquarelle", "Aquarelle"],
];

const TABS = [
  ["case", "Case"],
  ["planche", "Planche"],
  ["revision", "Révision"],
  ["historique", "Historique"],
];

/** Inspecteur du mode Atelier : édition ciblée sans quitter la planche. */
export default function Inspector(props) {
  const { tab, onTab, busy, dirty, working, error, actions } = props;

  return (
    <aside className="inspector" aria-label="Inspecteur">
      <div className="inspector__tabs" role="tablist" aria-label="Sections de l'inspecteur">
        {TABS.map(([key, label]) => (
          <button
            key={key}
            type="button"
            role="tab"
            id={`tab-${key}`}
            aria-selected={tab === key}
            aria-controls="inspector-panel"
            onClick={() => onTab(key)}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="inspector__body" role="tabpanel" id="inspector-panel" aria-labelledby={`tab-${tab}`}>
        {tab === "case" && <CaseTab {...props} />}
        {tab === "planche" && <PlancheTab {...props} />}
        {tab === "revision" && <RevisionTab {...props} />}
        {tab === "historique" && <HistoryTab {...props} />}
      </div>

      {(working || error) && (
        <p className={error ? "inspector__msg is-error" : "inspector__msg"} role={error ? "alert" : "status"}>
          {error || working}
        </p>
      )}

      {dirty && (
        <div className="inspector__save">
          <button type="button" className="btn btn--primary" onClick={actions.save} disabled={busy}>
            <Icon name="check" /> Enregistrer
          </button>
          <button type="button" className="btn btn--ghost" onClick={actions.discard} disabled={busy}>
            Annuler
          </button>
        </div>
      )}
    </aside>
  );
}

function CaseTab({ panels, selectedIndex, busy, editPanel, actions, onClose }) {
  const panel = panels[selectedIndex];
  if (!panel) {
    return (
      <p className="inspector__hint">
        Cliquez sur une case de la planche pour modifier son dialogue, sa description ou la
        réimprimer seule.
      </p>
    );
  }
  const cast = panel.personnages.join(", ");
  return (
    <div className="inspector__stack">
      <div className="inspector__head">
        <h3>
          Case {panel.numero}
          {panel.version > 1 && <small> · version {panel.version}</small>}
          {panel.note_ia != null && <small> · note IA {panel.note_ia}/10</small>}
        </h3>
        <button type="button" className="icon-btn" onClick={onClose} aria-label="Désélectionner la case">
          <Icon name="close" />
        </button>
      </div>
      <label className="field">
        <span className="field__label">
          Dialogue <small>{panel.dialogue.length}/120</small>
        </span>
        <textarea
          rows={3}
          maxLength={120}
          value={panel.dialogue}
          disabled={busy}
          onChange={(event) => editPanel(selectedIndex, "dialogue", event.target.value)}
        />
      </label>
      <label className="field">
        <span className="field__label">Description visuelle (sans texte dans l'image)</span>
        <textarea
          rows={5}
          value={panel.description_visuelle}
          disabled={busy}
          onChange={(event) => editPanel(selectedIndex, "description_visuelle", event.target.value)}
        />
      </label>
      {cast && <p className="inspector__meta">Personnages : {cast}</p>}
      {panel.moteur && (
        <p className="inspector__meta">
          Imprimée par <strong>{panel.moteur}</strong>
          {panel.moteur.startsWith("FLUX") ? " (modèle de diffusion)" : ""}
        </p>
      )}
      {panel.ressemblance != null && (
        <p className="inspector__meta">
          Ressemblance aux portraits : <strong>{panel.ressemblance} %</strong> (seuil 70 % ; en
          dessous, la case est réimprimée)
        </p>
      )}
      {panel.identite != null && (
        <p className="inspector__meta">
          Similarité DINOv2 : <strong>{panel.identite.toFixed(2)}</strong> (plancher 0,55)
        </p>
      )}
      {panel.moteur === "gemini-svg" && (
        <p className="inspector__meta">
          Case dessinée par le moteur de secours (quota de diffusion épuisé à ce moment-là).
          Réimprimez-la pour la confier de nouveau à FLUX.
        </p>
      )}
      <div className="field">
        <span className="field__label" id="bubble-pos">Position de la bulle</span>
        <div className="segmented segmented--inline" role="group" aria-labelledby="bubble-pos">
          {[
            [null, "Auto"],
            ["gauche", "Gauche"],
            ["droite", "Droite"],
          ].map(([value, label]) => (
            <button
              key={label}
              type="button"
              aria-pressed={(panel.bulle ?? null) === value}
              onClick={() => editPanel(selectedIndex, "bulle", value)}
              disabled={busy}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      <button
        type="button"
        className="btn btn--primary btn--block"
        onClick={() => actions.regenerate(panel.numero)}
        disabled={busy}
      >
        <Icon name="redo" /> Réimprimer cette case seule
      </button>
      <div className="inspector__row">
        <button
          type="button"
          className="icon-btn"
          onClick={() => actions.move(selectedIndex, -1)}
          disabled={busy || selectedIndex === 0}
          aria-label="Avancer la case"
          title="Avancer la case"
        >
          <Icon name="up" />
        </button>
        <button
          type="button"
          className="icon-btn"
          onClick={() => actions.move(selectedIndex, 1)}
          disabled={busy || selectedIndex === panels.length - 1}
          aria-label="Reculer la case"
          title="Reculer la case"
        >
          <Icon name="down" />
        </button>
        <button
          type="button"
          className={panel.favori ? "icon-btn is-on" : "icon-btn"}
          aria-pressed={panel.favori}
          onClick={() => editPanel(selectedIndex, "favori", !panel.favori)}
          disabled={busy}
          aria-label="Case favorite"
          title="Case favorite"
        >
          <Icon name="star" filled={panel.favori} />
        </button>
      </div>
    </div>
  );
}

function PlancheTab({ draft, busy, edit, actions }) {
  // Cases refusées ou bloquées par un quota : réimprimables seules, sans toucher aux autres.
  const pending = draft.scenes
    .flatMap((scene) => scene.panels)
    .filter((panel) => panel.status === "error" || !panel.image_url).length;
  const text = (field, label, rows = 2) => (
    <label className="field" key={field}>
      <span className="field__label">{label}</span>
      <textarea
        rows={rows}
        value={draft[field] || ""}
        disabled={busy}
        onChange={(event) => edit((next) => (next[field] = event.target.value))}
      />
    </label>
  );
  return (
    <div className="inspector__stack">
      <div className="inspector__head">
        <h3>Planche</h3>
        <button
          type="button"
          className={draft.favori ? "icon-btn is-on" : "icon-btn"}
          aria-pressed={Boolean(draft.favori)}
          onClick={() => edit((next) => (next.favori = !next.favori))}
          disabled={busy}
          aria-label="Projet favori"
          title="Projet favori"
        >
          <Icon name="star" filled={draft.favori} />
        </button>
      </div>
      {text("synopsis", "Synopsis", 3)}
      {text("debut", "Début")}
      {text("developpement", "Développement")}
      {text("conclusion", "Conclusion")}
      {draft.brief && (
        <fieldset className="inspector__fieldset">
          <legend>Contrôle créatif</legend>
          <div className="field-row">
            <label className="field">
              <span className="field__label">Style</span>
              <select
                value={draft.brief.style}
                disabled={busy}
                onChange={(event) => edit((next) => (next.brief.style = event.target.value))}
              >
                {STYLES.map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span className="field__label">Ambiance</span>
              <select
                value={draft.brief.mood}
                disabled={busy}
                onChange={(event) => edit((next) => (next.brief.mood = event.target.value))}
              >
                {MOODS.map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {pending > 0 && (
            <button
              type="button"
              className="btn btn--primary btn--block"
              onClick={actions.reprintPending}
              disabled={busy}
            >
              <Icon name="redo" /> Réimprimer les {pending} case{pending > 1 ? "s" : ""} en attente
            </button>
          )}
          <button type="button" className="btn btn--ghost btn--block" onClick={actions.restyle} disabled={busy}>
            <Icon name="redo" /> Réimprimer toutes les cases (texte conservé)
          </button>
        </fieldset>
      )}
      {draft.project_id && (
        <fieldset className="inspector__fieldset">
          <legend>Palette · VAE</legend>
          <p className="inspector__meta">
            Chaque point du plan est une palette décodée par le VAE. Celle de la BD est
            ajoutée au prompt de diffusion de chaque case.
          </p>
          <LatentMap z={draft.palette_z} disabled={busy} onPick={actions.palette} />
          {draft.palette?.length > 0 && (
            <div className="palette" aria-label="Palette de la BD">
              {draft.palette.map((color) => (
                <span key={color} className="palette__chip" style={{ background: color }} title={color} />
              ))}
            </div>
          )}
          <button type="button" className="btn btn--ghost btn--block" onClick={actions.restyle} disabled={busy}>
            <Icon name="redo" /> Réimprimer avec cette palette
          </button>
        </fieldset>
      )}
      {draft.project_id && (
        <fieldset className="inspector__fieldset">
          <legend>Trame · DCGAN</legend>
          {trameUrl(draft) ? (
            <>
              <img
                className="trame-preview"
                src={trameUrl(draft, 480, 160)}
                alt="Trame générée par le DCGAN pour cette BD"
                width={480}
                height={160}
              />
              <p className="inspector__meta">
                Texture produite par le générateur du DCGAN à partir du bruit z n°
                {draft.trame_seed}, teintée avec la palette : fond de la couverture et du PDF.
              </p>
            </>
          ) : (
            <p className="inspector__meta">
              Cette BD n'a pas encore de trame : le DCGAN en génère une à partir d'un bruit z.
            </p>
          )}
          <button type="button" className="btn btn--ghost btn--block" onClick={actions.trame} disabled={busy}>
            <Icon name="redo" /> {draft.trame_seed != null ? "Nouvelle trame (nouveau z)" : "Générer la trame"}
          </button>
        </fieldset>
      )}
      {draft.warnings?.length > 0 && (
        <div className="inspector__warn" role="note">
          <strong>À vérifier</strong>
          <ul>
            {draft.warnings.map((warning) => (
              <li key={`${warning.code}-${warning.panel_index}`}>{warning.message}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function RevisionTab({ review, busy, actions }) {
  return (
    <div className="inspector__stack">
      <div className="inspector__head">
        <h3>Assistant de révision</h3>
      </div>
      <p className="inspector__hint">
        L'IA relit dialogues et descriptions et propose des corrections. Rien n'est appliqué
        sans votre accord.
      </p>
      <button type="button" className="btn btn--primary btn--block" onClick={actions.review} disabled={busy}>
        <Icon name="review" /> Demander une relecture
      </button>
      {review && review.suggestions.length === 0 && (
        <p className="inspector__hint">Aucune suggestion en attente.</p>
      )}
      <ul className="suggestions">
        {review?.suggestions.map((suggestion, index) => (
          <li key={index}>
            <p className="suggestions__target">
              Case {suggestion.panel_numero} · {suggestion.champ === "dialogue" ? "dialogue" : "description"}
            </p>
            <p className="suggestions__text">{suggestion.proposition}</p>
            {suggestion.raison && <p className="inspector__meta">{suggestion.raison}</p>}
            <div className="inspector__row">
              <button type="button" className="btn btn--primary btn--small" onClick={() => actions.decide(suggestion, true)}>
                Accepter
              </button>
              <button type="button" className="btn btn--ghost btn--small" onClick={() => actions.decide(suggestion, false)}>
                Refuser
              </button>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

function HistoryTab({ versions, busy, actions }) {
  return (
    <div className="inspector__stack">
      <div className="inspector__head">
        <h3>Historique</h3>
        <button type="button" className="icon-btn" onClick={actions.loadVersions} disabled={busy} aria-label="Actualiser l'historique" title="Actualiser">
          <Icon name="history" />
        </button>
      </div>
      {versions && versions.length === 0 && (
        <p className="inspector__hint">Aucune version antérieure : chaque enregistrement en créera une.</p>
      )}
      <ol className="versions">
        {versions?.map((version) => (
          <li key={version.id}>
            <span>
              <strong>{version.label || "modification"}</strong>
              <small>{new Date(version.created_at).toLocaleString("fr-FR")}</small>
            </span>
            <button type="button" className="btn btn--ghost btn--small" onClick={() => actions.restore(version.id)} disabled={busy}>
              Restaurer
            </button>
          </li>
        ))}
      </ol>
    </div>
  );
}
