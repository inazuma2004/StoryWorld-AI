import { useState } from "react";
import {
  exportImagesUrl,
  exportPdfUrl,
  generatePanel,
  listVersions,
  rerollTrame,
  restoreVersion,
  reviewProject,
  setPalette,
  updateProject,
} from "../services/api";
import Icon from "./Icon";
import Inspector from "./Inspector";
import Proof from "./Proof";

/**
 * Épreuve éditable : la planche au centre, l'inspecteur en mode Atelier.
 * L'état local (brouillon) n'est envoyé au serveur qu'à l'enregistrement.
 */
export default function StoryViewer({
  story,
  onStory,
  locked,
  printing = [],
  awaitingValidation = false,
  onIllustrate,
  onExport,
  onNewBrief,
}) {
  const [draft, setDraft] = useState(story);
  const [source, setSource] = useState(story);
  const [dirty, setDirty] = useState(false);
  const [mode, setMode] = useState("atelier");
  const [selected, setSelected] = useState(null);
  const [tab, setTab] = useState("planche");
  const [working, setWorking] = useState(null);
  const [error, setError] = useState(null);
  const [review, setReview] = useState(null);
  const [versions, setVersions] = useState(null);

  // Nouvelle version venue du serveur : le brouillon repart de celle-ci.
  if (story !== source) {
    setSource(story);
    setDraft(story);
    setDirty(false);
  }

  const id = draft.project_id;
  const busy = locked || working !== null;
  const panels = draft.scenes.flatMap((scene) => scene.panels);
  const selectedIndex = panels.findIndex((panel) => panel.numero === selected);

  const edit = (mutate) => {
    const next = structuredClone(draft);
    mutate(next);
    setDraft(next);
    setDirty(true);
  };

  const editPanel = (index, field, value) =>
    edit((next) => {
      next.scenes.flatMap((scene) => scene.panels)[index][field] = value;
    });

  const run = async (label, task) => {
    setWorking(label);
    setError(null);
    try {
      await task();
    } catch (err) {
      setError(err.message);
    } finally {
      setWorking(null);
    }
  };

  const persist = async () => {
    const saved = await updateProject(id, draft);
    onStory(saved);
    return saved;
  };

  const actions = {
    save: () => run("Enregistrement…", persist),
    discard: () => {
      setDraft(story);
      setDirty(false);
    },
    regenerate: (numero) =>
      run(`Réimpression de la case ${numero}…`, async () => {
        if (dirty) await persist();
        onStory(await generatePanel(id, numero, true));
      }),
    move: (index, delta) => {
      edit((next) => {
        const slots = next.scenes.flatMap((scene, s) => scene.panels.map((_, p) => [s, p]));
        const [a, b] = [slots[index], slots[index + delta]];
        const moved = next.scenes[a[0]].panels[a[1]];
        next.scenes[a[0]].panels[a[1]] = next.scenes[b[0]].panels[b[1]];
        next.scenes[b[0]].panels[b[1]] = moved;
        next.scenes.flatMap((scene) => scene.panels).forEach((panel, i) => {
          panel.numero = i + 1;
        });
      });
      setSelected(index + delta + 1);
    },
    palette: (z) =>
      run("Nouvelle palette…", async () => {
        if (dirty) await persist();
        onStory(await setPalette(id, z));
      }),
    trame: () =>
      run("Nouvelle trame…", async () => {
        if (dirty) await persist();
        onStory(await rerollTrame(id));
      }),
    restyle: () =>
      run("Nouvelle encre…", async () => {
        // Nouveaux portraits dans le nouveau style : ils servent de référence aux cases.
        const next = structuredClone(draft);
        next.characters.forEach((character) => {
          character.portrait_url = null;
        });
        const saved = await updateProject(id, next);
        onStory(saved);
        await onIllustrate(saved, true);
      }),
    validate: () =>
      run("Impression en cours…", async () => {
        await onIllustrate(dirty ? await persist() : story);
      }),
    reprintPending: () =>
      run("Réimpression des cases en attente…", async () => {
        await onIllustrate(dirty ? await persist() : story, true, true);
      }),
    review: () =>
      run("L'assistant relit la planche…", async () => setReview(await reviewProject(id))),
    decide: (suggestion, accepted) => {
      if (accepted) {
        const index = panels.findIndex((panel) => panel.numero === suggestion.panel_numero);
        if (index >= 0) editPanel(index, suggestion.champ, suggestion.proposition);
      }
      setReview((current) => ({
        suggestions: current.suggestions.filter((item) => item !== suggestion),
      }));
    },
    loadVersions: () =>
      run("Chargement de l'historique…", async () => setVersions(await listVersions(id))),
    restore: (versionId) =>
      run("Restauration…", async () => {
        onStory(await restoreVersion(id, versionId));
        setVersions(await listVersions(id));
      }),
  };

  const select = (numero) => {
    setSelected(numero);
    setTab("case");
    setMode("atelier");
  };

  const openTab = (name) => {
    setTab(name);
    if (name === "historique" && !versions) actions.loadVersions();
  };

  return (
    <div className={`desk desk--${mode}`}>
      {awaitingValidation && (
        <div className="gate" role="region" aria-label="Validation du scénario">
          <p>
            <strong>Bon à tirer ?</strong> Relisez le scénario : titre, structure,
            dialogues et descriptions se modifient dans l'inspecteur. Vos corrections
            sont enregistrées automatiquement au lancement de l'impression.
          </p>
          <button
            type="button"
            className="btn btn--primary"
            onClick={actions.validate}
            disabled={busy}
          >
            <Icon name="play" /> Valider et imprimer
          </button>
        </div>
      )}
      <div className="desk__toolbar" role="toolbar" aria-label="Outils de la planche">
        <div className="segmented" role="group" aria-label="Mode d'affichage">
          <button
            type="button"
            aria-pressed={mode === "lecture"}
            onClick={() => setMode("lecture")}
          >
            <Icon name="read" /> Lecture
          </button>
          <button
            type="button"
            aria-pressed={mode === "atelier"}
            onClick={() => setMode("atelier")}
          >
            <Icon name="edit" /> Atelier
          </button>
        </div>
        <div className="desk__exports">
          {dirty ? (
            <span className="desk__unsaved">Modifications non enregistrées</span>
          ) : (
            id && !awaitingValidation && (
              <>
                <a className="btn btn--primary" href={exportPdfUrl(id)} download onClick={onExport}>
                  <Icon name="download" /> Télécharger le PDF
                </a>
                <a className="btn btn--ghost" href={exportImagesUrl(id)} download onClick={onExport}>
                  <Icon name="archive" /> Cases (ZIP)
                </a>
              </>
            )
          )}
          <button type="button" className="btn btn--ghost" onClick={onNewBrief} disabled={locked}>
            <Icon name="plus" /> Nouvelle planche
          </button>
        </div>
      </div>

      <div className="desk__body">
        <Proof
          story={draft}
          mode={mode}
          busy={busy}
          awaiting={awaitingValidation}
          printing={printing}
          selected={selected}
          onSelect={select}
          onTitle={(value) => edit((next) => (next.title = value))}
        />
        {mode === "atelier" && (
          <Inspector
            draft={draft}
            tab={tab}
            onTab={openTab}
            selectedIndex={selectedIndex}
            panels={panels}
            busy={busy}
            dirty={dirty}
            working={working}
            error={error}
            review={review}
            versions={versions}
            edit={edit}
            editPanel={editPanel}
            actions={actions}
            onClose={() => setSelected(null)}
          />
        )}
      </div>
    </div>
  );
}
