import { useCallback, useEffect, useState } from "react";
import {
  deleteProject,
  duplicateProject,
  getProject,
  listProjects,
  mediaUrl,
  updateProject,
} from "../services/api";
import Icon from "./Icon";

/** Bibliothèque : étagère de couvertures, reprise, duplication, favoris (BF-26). */
export default function Library({ onOpen }) {
  const [projects, setProjects] = useState(null);
  const [onlyFav, setOnlyFav] = useState(false);
  const [error, setError] = useState(null);

  const refresh = useCallback(async () => {
    try {
      const list = await listProjects();
      setProjects(list);
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    let alive = true;
    listProjects()
      .then((list) => alive && setProjects(list))
      .catch((err) => alive && setError(err.message));
    return () => {
      alive = false;
    };
  }, []);

  const act = async (task) => {
    try {
      await task();
      await refresh();
    } catch (err) {
      setError(err.message);
    }
  };

  const toggleFav = (id) =>
    act(async () => {
      const story = await getProject(id);
      await updateProject(id, { ...story, favori: !story.favori });
    });

  const remove = (project) => {
    if (window.confirm(`Supprimer définitivement « ${project.title} » ? Cette action est irréversible.`)) {
      act(() => deleteProject(project.id));
    }
  };

  const shown = (projects || []).filter((project) => !onlyFav || project.favori);

  return (
    <section className="room" aria-labelledby="library-title">
      <header className="room__head">
        <h2 id="library-title">Bibliothèque</h2>
        <p>Toutes vos planches, enregistrées à chaque modification.</p>
        <label className="toggle">
          <input type="checkbox" checked={onlyFav} onChange={() => setOnlyFav(!onlyFav)} />
          <span>Favoris seulement</span>
        </label>
      </header>

      {error && (
        <p className="alert" role="alert">
          {error}
        </p>
      )}
      {projects === null && !error && <p className="room__empty">Chargement de l'étagère…</p>}
      {projects && shown.length === 0 && (
        <p className="room__empty">
          {onlyFav ? "Aucun favori pour l'instant." : "L'étagère est vide : générez votre première planche."}
        </p>
      )}

      <ul className="shelf">
        {shown.map((project, index) => (
          <li key={project.id} className="book">
            <button
              type="button"
              className="book__cover"
              onClick={() => act(async () => onOpen(await getProject(project.id)))}
              aria-label={`Reprendre « ${project.title} »`}
            >
              {project.cover_url ? (
                <img src={mediaUrl(project.cover_url)} alt="" loading="lazy" />
              ) : (
                <span className={`book__blank tone-${index % 4}`} aria-hidden="true" />
              )}
              <span className="book__title">{project.title}</span>
            </button>
            <div className="book__meta">
              <span>
                {project.panels} case{project.panels > 1 ? "s" : ""}
                {project.style ? ` · ${project.style}` : ""}
                {project.updated_at
                  ? ` · ${new Date(project.updated_at).toLocaleDateString("fr-FR")}`
                  : ""}
              </span>
              <span className="book__actions">
                <button
                  type="button"
                  className={project.favori ? "icon-btn is-on" : "icon-btn"}
                  aria-pressed={project.favori}
                  aria-label={`Favori : ${project.title}`}
                  title="Favori"
                  onClick={() => toggleFav(project.id)}
                >
                  <Icon name="star" filled={project.favori} />
                </button>
                <button
                  type="button"
                  className="icon-btn"
                  aria-label={`Dupliquer « ${project.title} »`}
                  title="Dupliquer"
                  onClick={() => act(() => duplicateProject(project.id))}
                >
                  <Icon name="copy" />
                </button>
                <button
                  type="button"
                  className="icon-btn"
                  aria-label={`Supprimer « ${project.title} »`}
                  title="Supprimer"
                  onClick={() => remove(project)}
                >
                  <Icon name="trash" />
                </button>
              </span>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
