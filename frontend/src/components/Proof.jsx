import { useState } from "react";
import { mediaUrl, trameUrl } from "../services/api";
import Icon from "./Icon";

// Rangées d'une planche sur 6 colonnes : alterne pleine largeur, moitiés et tiers.
const ROWS = [[6], [3, 3], [2, 4], [4, 2], [3, 3]];

function spans(count) {
  const result = [];
  for (let r = 0; result.length < count; r += 1) {
    const row = ROWS[r % ROWS.length];
    const left = count - result.length;
    result.push(...(left < row.length ? Array(left).fill(6 / left) : row));
  }
  return result;
}

/** Feuille d'épreuve : couverture, distribution et planche BD. */
export default function Proof({ story, mode, busy, awaiting, printing, selected, onSelect, onTitle }) {
  const panels = story.scenes.flatMap((scene) => scene.panels);
  const layout = spans(panels.length);
  const ready = panels.filter((panel) => panel.image_url).length;
  const atelier = mode === "atelier";
  const trame = trameUrl(story, 1200, 360);

  return (
    <article className="sheet" aria-label={`Planche : ${story.title}`}>
      <span className="sheet__mark sheet__mark--tl" aria-hidden="true" />
      <span className="sheet__mark sheet__mark--tr" aria-hidden="true" />
      <span className="sheet__mark sheet__mark--bl" aria-hidden="true" />
      <span className="sheet__mark sheet__mark--br" aria-hidden="true" />

      <header className={trame ? "cover cover--trame" : "cover"}>
        {trame && <img className="cover__trame" src={trame} alt="" aria-hidden="true" />}
        <div className="colorbar" aria-hidden="true">
          <i className="c" />
          <i className="m" />
          <i className="y" />
          <i className="k" />
          {story.palette?.length > 0 ? (
            story.palette.map((color) => <i key={color} style={{ background: color }} />)
          ) : (
            <>
              <i className="t1" />
              <i className="t2" />
            </>
          )}
        </div>
        {atelier ? (
          <textarea
            className="cover__title cover__title--edit"
            aria-label="Titre de la planche"
            rows={1}
            value={story.title}
            disabled={busy}
            onChange={(event) => onTitle(event.target.value.replace(/\n/g, " "))}
          />
        ) : (
          <h2 className="cover__title">{story.title}</h2>
        )}
        <p className="cover__byline">
          {story.brief?.author ? `${story.brief.author} · ` : ""}
          {story.brief ? `${story.brief.genre} · ${story.brief.style} · ${story.brief.mood}` : ""}
        </p>
        <p className="cover__synopsis">{story.synopsis}</p>
        <p className="cover__meter">
          <span>
            {ready}/{panels.length} cases imprimées
          </span>
          <span className="meter" aria-hidden="true">
            <span style={{ width: `${(ready / Math.max(panels.length, 1)) * 100}%` }} />
          </span>
        </p>
      </header>

      {story.characters.length > 0 && (
        <ul className="cast" aria-label="Distribution">
          {story.characters.map((character, index) => (
            <li key={`${character.name}-${index}`} className="cast__card">
              {character.portrait_url ? (
                <img
                  src={mediaUrl(character.portrait_url)}
                  alt={`Portrait de référence de ${character.name}`}
                />
              ) : (
                <span className={`cast__blank tone-${index % 4}`} aria-hidden="true">
                  {character.name.charAt(0)}
                </span>
              )}
              <span>
                <strong>{character.name}</strong>
                <small>
                  {character.role}
                  {character.age ? ` · ${character.age}` : ""}
                </small>
              </span>
            </li>
          ))}
        </ul>
      )}

      <ol className="page" aria-label="Cases de la planche">
        {panels.map((panel, index) => (
          <PanelCell
            key={`${panel.numero}-${panel.version}-${panel.image_url}`}
            panel={panel}
            span={layout[index]}
            interactive={atelier}
            selected={atelier && selected === panel.numero}
            printing={printing.includes(panel.numero)}
            awaiting={awaiting}
            onSelect={() => onSelect(panel.numero)}
          />
        ))}
      </ol>

      <footer className="sheet__foot">
        Épreuve générée par IA — scénario et illustrations automatiques, cohérence des
        personnages non garantie. Relisez avant export.
      </footer>
    </article>
  );
}

function PanelCell({ panel, span, interactive, selected, printing, awaiting, onSelect }) {
  const [state, setState] = useState("loading");
  const url = mediaUrl(panel.image_url);
  const failed = panel.status === "error" || state === "failed";

  const frame = (
    <>
      <span className="cell__no" aria-hidden="true">
        {panel.numero}
      </span>
      {interactive && panel.moteur && url && !failed && (
        <span className="cell__engine" title={`Imprimée par ${panel.moteur}`}>
          {panel.moteur.replace(/^FLUX\.1-?/, "FLUX ").replace(/-dev$/, "")}
        </span>
      )}
      {panel.favori && (
        <span className="cell__fav" aria-label="Case favorite">
          <Icon name="star" size={14} filled />
        </span>
      )}
      {url && !failed ? (
        <>
          <img
            className={
              state === "loaded" ? "cell__img is-printing" : state === "settled" ? "cell__img is-set" : "cell__img"
            }
            src={url}
            alt={panel.description_visuelle}
            onLoad={() => setState((current) => (current === "loading" ? "loaded" : current))}
            onError={() => setState("failed")}
            onAnimationEnd={() => setState("settled")}
          />
          {/* Passes C, M, J décalées qui se recalent sur le noir puis disparaissent. */}
          {state === "loaded" &&
            ["c", "m", "y"].map((plate) => (
              <img key={plate} className={`cell__pass cell__pass--${plate}`} src={url} alt="" aria-hidden="true" />
            ))}
        </>
      ) : (
        <span className={printing ? "cell__plate is-running" : "cell__plate"}>
          <span>
            {printing
              ? "Impression…"
              : failed
                ? "Case à réimprimer"
                : awaiting
                  ? "Cliquez sur « Valider et imprimer » pour dessiner cette case"
                  : "En attente de presse"}
          </span>
          {failed && !printing && panel.erreur && <small className="cell__why">{panel.erreur}</small>}
        </span>
      )}
      {panel.dialogue && (
        <span className={panel.bulle ? `bubble bubble--${panel.bulle}` : "bubble"}>{panel.dialogue}</span>
      )}
    </>
  );

  return (
    <li className={`cell span-${span}${selected ? " is-selected" : ""}`}>
      {interactive ? (
        <button
          type="button"
          className="cell__frame"
          aria-pressed={selected}
          aria-label={`Case ${panel.numero} : ${panel.dialogue || panel.description_visuelle}. Modifier`}
          onClick={onSelect}
        >
          {frame}
        </button>
      ) : (
        <div className="cell__frame">{frame}</div>
      )}
    </li>
  );
}
