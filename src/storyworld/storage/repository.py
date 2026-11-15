"""Repository : lecture/écriture des projets, versions, générations et exports."""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import create_engine, func

from storyworld.domain.models import StoryDraft
from storyworld.storage.models import (
    AssetORM,
    Base,
    ExportORM,
    GenerationORM,
    ProjectORM,
    ProjectVersionORM,
)


class Repository:
    def __init__(self, session_factory):
        self._session_factory = session_factory

    # -- Projets -----------------------------------------------------------

    def save_project(self, story: StoryDraft) -> str:
        with self._session_factory() as session:
            project = ProjectORM(
                title=story.title,
                status="draft",
                story_json=story.model_dump_json(),
            )
            session.add(project)
            session.commit()
            session.refresh(project)
            return project.id

    def get_project(self, project_id: str) -> StoryDraft | None:
        with self._session_factory() as session:
            project = session.get(ProjectORM, project_id)
            if project is None:
                return None
            story = StoryDraft.model_validate_json(project.story_json)
            story.project_id = project.id
            return story

    def update_project(
        self, project_id: str, story: StoryDraft, label: str = "", snapshot: bool = True
    ) -> bool:
        """Remplace le projet ; ``snapshot`` conserve l'état précédent comme version.

        Les étapes de remplissage initial (portraits, première illustration)
        n'en créent pas : l'historique ne garde que les vraies modifications.
        """
        with self._session_factory() as session:
            project = session.get(ProjectORM, project_id)
            if project is None:
                return False
            if snapshot:
                session.add(
                    ProjectVersionORM(
                        project_id=project_id, story_json=project.story_json, label=label
                    )
                )
            story.project_id = project_id
            project.title = story.title
            project.story_json = story.model_dump_json()
            project.status = "edited"
            session.commit()
            return True

    def list_projects(self):
        with self._session_factory() as session:
            projects = session.query(ProjectORM).order_by(ProjectORM.updated_at.desc()).all()
            result = []
            for p in projects:
                data = json.loads(p.story_json)
                images = [
                    panel.get("image_path")
                    for scene in data.get("scenes", [])
                    for panel in scene.get("panels", [])
                    if panel.get("image_path")
                ]
                result.append(
                    {
                        "id": p.id,
                        "title": p.title,
                        "status": p.status,
                        "favori": bool(data.get("favori")),
                        "cover_path": images[0] if images else None,
                        "panels": sum(len(sc.get("panels", [])) for sc in data.get("scenes", [])),
                        "style": (data.get("brief") or {}).get("style"),
                        "updated_at": p.updated_at.isoformat() + "+00:00" if p.updated_at else None,
                    }
                )
            return result

    def duplicate_project(self, project_id: str) -> str | None:
        story = self.get_project(project_id)
        if story is None:
            return None
        story.title = f"{story.title} (copie)"
        story.favori = False
        story.project_id = None
        return self.save_project(story)

    def delete_project(self, project_id: str) -> bool:
        with self._session_factory() as session:
            project = session.get(ProjectORM, project_id)
            if project is None:
                return False
            session.query(ProjectVersionORM).filter_by(project_id=project_id).delete()
            session.delete(project)
            session.commit()
            return True

    # -- Versions ----------------------------------------------------------

    def list_versions(self, project_id: str):
        with self._session_factory() as session:
            rows = (
                session.query(ProjectVersionORM)
                .filter_by(project_id=project_id)
                .order_by(ProjectVersionORM.created_at.desc())
                .all()
            )
            return [
                {"id": v.id, "label": v.label, "created_at": v.created_at.isoformat() + "+00:00"}
                for v in rows
            ]

    def restore_version(self, project_id: str, version_id: str) -> StoryDraft | None:
        with self._session_factory() as session:
            version = session.get(ProjectVersionORM, version_id)
            if version is None or version.project_id != project_id:
                return None
            story = StoryDraft.model_validate_json(version.story_json)
        self.update_project(project_id, story, label="avant restauration")
        return self.get_project(project_id)

    # -- Générations et exports ---------------------------------------------

    def log_generation(self, project_id: str | None, target: str, **fields) -> None:
        params = fields.pop("params", {})
        with self._session_factory() as session:
            session.add(
                GenerationORM(
                    project_id=project_id,
                    target=target,
                    params=json.dumps(params, ensure_ascii=False),
                    **fields,
                )
            )
            session.commit()

    def count_images(self, project_id: str) -> int:
        with self._session_factory() as session:
            return (
                session.query(func.count(GenerationORM.id))
                .filter(
                    GenerationORM.project_id == project_id,
                    GenerationORM.target.in_(("panel", "portrait")),
                )
                .scalar()
            )

    def generation_stats(self) -> dict:
        """Durée moyenne et taux d'échec par cible (évaluation scientifique)."""
        with self._session_factory() as session:
            rows = session.query(
                GenerationORM.target,
                GenerationORM.status,
                GenerationORM.duration_s,
                GenerationORM.params,
            ).all()
        stats: dict[str, dict] = {}
        for target, state, duration, params in rows:
            entry = stats.setdefault(
                target, {"count": 0, "errors": 0, "total_s": 0.0, "final": [], "redraws": 0}
            )
            entry["count"] += 1
            entry["errors"] += state != "ok"
            entry["total_s"] += duration or 0.0
            scores = json.loads(params or "{}").get("critic_scores") or []
            if scores:
                entry["final"].append(max(scores))
                entry["redraws"] += len(scores) - 1
        for entry in stats.values():
            entry["mean_s"] = round(entry.pop("total_s") / entry["count"], 2)
            entry["error_rate"] = round(entry["errors"] / entry["count"], 3)
            final = entry.pop("final")
            redraws = entry.pop("redraws")
            if final:
                entry["critic_mean"] = round(sum(final) / len(final), 2)
                entry["redraw_rate"] = round(redraws / len(final), 3)
        return stats

    def log_export(self, project_id: str, fmt: str, path: str) -> None:
        with self._session_factory() as session:
            session.add(ExportORM(project_id=project_id, format=fmt, path=path))
            session.commit()

    # -- Assets --------------------------------------------------------------

    def add_asset(
        self,
        project_id: str,
        kind: str,
        path: str,
        prompt_hash: str | None = None,
    ) -> str:
        with self._session_factory() as session:
            asset = AssetORM(
                project_id=project_id,
                kind=kind,
                path=path,
                prompt_hash=prompt_hash,
            )
            session.add(asset)
            session.commit()
            session.refresh(asset)
            return asset.id

    def get_asset_by_hash(
        self, project_id: str, prompt_hash: str
    ) -> AssetORM | None:
        with self._session_factory() as session:
            return (
                session.query(AssetORM)
                .filter_by(project_id=project_id, prompt_hash=prompt_hash)
                .first()
            )

    def create_tables(self, db_path: Path) -> None:
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
