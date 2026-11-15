"""Configuration de la base de données SQLite."""

from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from storyworld.storage.models import Base


def create_session_factory(db_path: Path) -> sessionmaker[Session]:
    """Crée une sessionmaker liée à une base SQLite et initialise les tables."""
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{db_path}", echo=False)
    Base.metadata.create_all(engine)
    # Bases créées avant les comptes : create_all n'ajoute pas de colonne.
    if "owner_id" not in {c["name"] for c in inspect(engine).get_columns("projects")}:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE projects ADD COLUMN owner_id VARCHAR(36)"))
    return sessionmaker(bind=engine, expire_on_commit=False)
