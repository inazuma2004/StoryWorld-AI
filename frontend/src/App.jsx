import { useEffect, useState } from "react";
import AuthScreen from "./components/AuthScreen";
import Icon from "./components/Icon";
import LabPanel from "./components/LabPanel";
import Library from "./components/Library";
import StoryForm from "./components/StoryForm";
import StoryViewer from "./components/StoryViewer";
import {
  currentUser,
  generateStory,
  hasToken,
  loadDemo,
  logout,
  printStatus,
  setAuthLostHandler,
  startPrint,
} from "./services/api";

const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const TABS = [
  ["create", "Créer"],
  ["library", "Bibliothèque"],
  ["lab", "Laboratoire IA"],
];

const STEPS = [
  ["idea", "Idée"],
  ["scenario", "Scénario"],
  ["portraits", "Personnages"],
  ["illustrations", "Impression"],
  ["edit", "Édition"],
  ["export", "Export"],
];

export default function App() {
  // undefined : vérification du jeton en cours ; null : pas connecté.
  const [user, setUser] = useState(hasToken() ? undefined : null);

  useEffect(() => {
    setAuthLostHandler(() => setUser(null));
    if (hasToken()) currentUser().then(setUser, () => setUser(null));
  }, []);

  if (user === undefined) return null;
  if (user === null) {
    return (
      <div className="app">
        <header className="masthead">
          <Wordmark />
        </header>
        <AuthScreen onUser={setUser} />
      </div>
    );
  }
  return <Studio key={user.id} user={user} onLogout={() => logout().finally(() => setUser(null))} />;
}

function Wordmark() {
  return (
    <p className="wordmark" aria-label="StoryWorld AI">
      <span className="wordmark__story">StoryWorld</span>
      <span className="wordmark__ai">AI</span>
    </p>
  );
}

function Studio({ user, onLogout }) {
  const [story, setStory] = useState(null);
  const [tab, setTab] = useState("create");
  const [phase, setPhase] = useState("idea");
  const [progress, setProgress] = useState("");
  const [printing, setPrinting] = useState([]);
  const [error, setError] = useState(null);
  const [briefOpen, setBriefOpen] = useState(true);
  const busy = ["scenario", "portraits", "illustrations"].includes(phase);

  /** Suit l'impression menée par le serveur : chaque case apparaît dès qu'elle est prête. */
  const follow = async (id, first) => {
    let data = first || (await printStatus(id));
    while (data.job.active) {
      setStory(data.story);
      setPrinting(data.job.running);
      if (data.job.stage === "portraits") {
        setPhase("portraits");
        setProgress("Portraits de référence des personnages…");
      } else {
        setPhase("illustrations");
        setProgress(`Impression des cases : ${data.job.done} sur ${data.job.total}…`);
      }
      await pause(2000);
      data = await printStatus(id);
    }
    setStory(data.story);
    const waiting = data.story.scenes
      .flatMap((scene) => scene.panels)
      .filter((panel) => panel.status === "error");
    if (data.job.error) {
      setError(data.job.error);
    } else if (waiting.length) {
      setError(
        `${waiting.length} case${waiting.length > 1 ? "s" : ""} en attente : ` +
          `${waiting[0].erreur || "moteur de diffusion indisponible."} ` +
          "Le scénario est enregistré ; réimprimez-les depuis l'onglet Planche.",
      );
    }
  };

  /** Lance l'impression sur le serveur (elle continue même si l'onglet est fermé). */
  const illustrate = async (current, newVersion = false, onlyPending = false) => {
    const id = current.project_id;
    setError(null);
    try {
      setPhase("portraits");
      setProgress("Portraits de référence des personnages…");
      await follow(id, await startPrint(id, newVersion, onlyPending));
    } catch (err) {
      setError(err.message);
    } finally {
      setPrinting([]);
      setPhase("edit");
      setProgress("");
    }
  };

  const create = async (brief) => {
    setError(null);
    setPhase("scenario");
    setProgress("Écriture du scénario…");
    try {
      const generated = await generateStory({ ...brief, with_images: false });
      setStory(generated);
      setBriefOpen(false);
      if (brief.mode === "express") {
        await illustrate(generated);
      } else {
        setPhase("script");
        setProgress("");
      }
    } catch (err) {
      setError(err.message);
      setPhase(story ? "edit" : "idea");
      setProgress("");
    }
  };

  const demo = async () => {
    setError(null);
    try {
      setStory(await loadDemo());
      setPhase("edit");
      setBriefOpen(false);
    } catch (err) {
      setError(err.message);
    }
  };

  const open = async (opened) => {
    setStory(opened);
    setPhase("edit");
    setBriefOpen(false);
    setTab("create");
    // Impression lancée plus tôt et toujours en cours sur le serveur : on reprend le suivi.
    try {
      const data = await printStatus(opened.project_id);
      if (data.job.active) {
        setError(null);
        await follow(opened.project_id, data);
        setPrinting([]);
        setPhase("edit");
        setProgress("");
      }
    } catch {
      // Pas de suivi possible : la planche reste affichée telle quelle.
    }
  };

  const showBrief = briefOpen || !story;

  return (
    <div className="app">
      <a className="skip-link" href="#contenu">
        Aller au contenu
      </a>

      <header className="masthead">
        <Wordmark />
        <nav className="tabs" aria-label="Sections de l'application">
          {TABS.map(([key, label]) => (
            <button
              key={key}
              type="button"
              className="tab"
              aria-current={tab === key ? "page" : undefined}
              onClick={() => setTab(key)}
            >
              {label}
            </button>
          ))}
        </nav>
        <div className="account">
          <span className="account__email" title={user.email}>
            {user.email}
          </span>
          <button type="button" className="tab" onClick={onLogout}>
            Déconnexion
          </button>
        </div>
      </header>

      <main id="contenu" className="workspace">
        {tab === "create" && (
          <div className={showBrief ? "studio studio--brief" : "studio"}>
            {showBrief && (
              <StoryForm
                onSubmit={create}
                onDemo={demo}
                onClose={story ? () => setBriefOpen(false) : null}
                busy={busy}
                progress={progress}
                error={error}
                hasStory={Boolean(story)}
              />
            )}
            <section className="press" aria-label="Planche">
              <JobTicket phase={phase} progress={progress} story={story} />
              {error && !showBrief && (
                <p className="alert" role="alert">
                  {error}
                </p>
              )}
              {story ? (
                <StoryViewer
                  key={story.project_id}
                  story={story}
                  onStory={setStory}
                  locked={busy}
                  printing={printing}
                  awaitingValidation={phase === "script"}
                  onIllustrate={illustrate}
                  onExport={() => setPhase("export")}
                  onNewBrief={() => setBriefOpen(true)}
                />
              ) : (
                <BlankProof onDemo={demo} busy={busy} />
              )}
            </section>
          </div>
        )}
        {tab === "library" && <Library onOpen={open} />}
        {tab === "lab" && <LabPanel />}
      </main>

      <footer className="colophon">
        <p>
          StoryWorld AI · projet EMSI 2026–2027 · scénario et illustrations générés par IA,
          bulles composées par l'application. Cohérence visuelle non garantie, biais possibles
          des modèles. Seuls votre email et votre mot de passe haché sont conservés, sur
          ce serveur.
        </p>
      </footer>
    </div>
  );
}

/** Ticket de travail : étapes du parcours et progression de l'impression (BF-27). */
function JobTicket({ phase, progress, story }) {
  const current = phase === "script" ? 1 : STEPS.findIndex(([key]) => key === phase);
  const panels = story ? story.scenes.flatMap((scene) => scene.panels) : [];
  const printed = panels.filter((panel) => panel.image_url).length;
  return (
    <div className="ticket">
      <ol className="steps" aria-label="Étapes de création">
        {STEPS.map(([key, label], index) => (
          <li
            key={key}
            className={index < current ? "is-done" : index === current ? "is-current" : ""}
            aria-current={index === current ? "step" : undefined}
          >
            <span className="steps__no">{index + 1}</span>
            {label}
          </li>
        ))}
      </ol>
      <p className="ticket__status" role="status" aria-live="polite">
        {progress ||
          (story
            ? `${printed} case${printed > 1 ? "s" : ""} imprimée${printed > 1 ? "s" : ""} sur ${panels.length}`
            : "Presse prête")}
      </p>
    </div>
  );
}

function BlankProof({ onDemo, busy }) {
  return (
    <div className="blank">
      <div className="blank__sheet" aria-hidden="true">
        <span className="sheet__mark sheet__mark--tl" />
        <span className="sheet__mark sheet__mark--tr" />
        <span className="sheet__mark sheet__mark--bl" />
        <span className="sheet__mark sheet__mark--br" />
        <span className="blank__title" />
        <span className="blank__line" />
        <div className="blank__grid">
          <i className="span-6" />
          <i className="span-3" />
          <i className="span-3" />
          <i className="span-2" />
          <i className="span-4" />
        </div>
      </div>
      <div className="blank__copy">
        <h2>La presse attend votre idée.</h2>
        <p>
          Décrivez un lieu, un personnage et un enjeu. L'IA écrit le scénario, vous le
          validez, puis chaque case s'imprime sous vos yeux.
        </p>
        <button type="button" className="btn btn--ghost" onClick={onDemo} disabled={busy}>
          <Icon name="book" /> Ouvrir la planche de démonstration
        </button>
      </div>
    </div>
  );
}
