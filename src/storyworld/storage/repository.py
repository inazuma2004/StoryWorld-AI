"""Repository : lecture/écriture des projets, versions, générations et exports."""

from __future__ import annotations

import hashlib
import json
import secrets
from datetime import UTC, datetime, timedelta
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
    SessionORM,
    UserORM,
)

SESSION_DAYS = 30


class Repository:
    def __init__(self, session_factory, owner_id: str | None = None):
        self._session_factory = session_factory
        # Si renseigné, toutes les lectures/écritures de projets sont limitées à ce compte.
        self.owner_id = owner_id

    def for_owner(self, owner_id: str) -> Repository:
        """Même base, vue restreinte aux projets d'un utilisateur."""
        return Repository(self._session_factory, owner_id)

    def _project(self, session, project_id: str) -> ProjectORM | None:
        project = session.get(ProjectORM, project_id)
        if project is None or (self.owner_id and project.owner_id != self.owner_id):
            return None
        return project

    # -- Projets -----------------------------------------------------------

    def save_project(self, story: StoryDraft) -> str:
        with self._session_factory() as session:
            project = ProjectORM(
                title=story.title,
                status="draft",
                story_json=story.model_dump_json(),
                owner_id=self.owner_id,
            )
            session.add(project)
            session.commit()
            session.refresh(project)
            return project.id

    def get_project(self, project_id: str) -> StoryDraft | None:
        with self._session_factory() as session:
            project = self._project(session, project_id)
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
            project = self._project(session, project_id)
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
            query = session.query(ProjectORM)
            if self.owner_id:
                query = query.filter(ProjectORM.owner_id == self.owner_id)
            projects = query.order_by(ProjectORM.updated_at.desc()).all()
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
            project = self._project(session, project_id)
            if project is None:
                return False
            session.query(ProjectVersionORM).filter_by(project_id=project_id).delete()
            session.delete(project)
            session.commit()
            return True

    # -- Comptes et sessions -------------------------------------------------

    def create_user(self, email: str, password_hash: str) -> str | None:
        """Crée un compte ; le premier compte récupère les projets sans propriétaire."""
        with self._session_factory() as session:
            if session.query(UserORM).filter_by(email=email).first():
                return None
            first = session.query(func.count(UserORM.id)).scalar() == 0
            user = UserORM(email=email, password_hash=password_hash)
            session.add(user)
            session.flush()
            if first:
                session.query(ProjectORM).filter(ProjectORM.owner_id.is_(None)).update(
                    {ProjectORM.owner_id: user.id}
                )
            session.commit()
            return user.id

    def get_user_by_email(self, email: str) -> dict | None:
        with self._session_factory() as session:
            user = session.query(UserORM).filter_by(email=email).first()
            if user is None:
                return None
            return {"id": user.id, "email": user.email, "password_hash": user.password_hash}

    def open_session(self, user_id: str) -> str:
        """Renvoie un jeton aléatoire ; la base n'en garde que l'empreinte."""
        token = secrets.token_urlsafe(32)
        with self._session_factory() as session:
            session.add(SessionORM(
                token_hash=_digest(token), user_id=user_id,
                expires_at=_utc_now() + timedelta(days=SESSION_DAYS),
            ))
            session.commit()
        return token

    def user_for_token(self, token: str) -> dict | None:
        with self._session_factory() as session:
            row = session.get(SessionORM, _digest(token))
            if row is None or row.expires_at < _utc_now():
                return None
            user = session.get(UserORM, row.user_id)
            return {"id": user.id, "email": user.email} if user else None

    def close_session(self, token: str) -> None:
        with self._session_factory() as session:
            session.query(SessionORM).filter_by(token_hash=_digest(token)).delete()
            session.commit()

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
            if (
                version is None
                or version.project_id != project_id
                or self._project(session, project_id) is None
            ):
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


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _utc_now() -> datetime:
    # Les colonnes DateTime SQLite sont naïves : on y range de l'UTC sans fuseau.
    return datetime.now(UTC).replace(tzinfo=None)
