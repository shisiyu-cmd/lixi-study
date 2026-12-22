from pathlib import Path
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


_KNOWLEDGE_CARD_MIGRATIONS = {
    "textbook_tree_path": "TEXT NOT NULL DEFAULT ''",
    "worked_examples": "TEXT NOT NULL DEFAULT '[]'",
    "confusion_table": "TEXT NOT NULL DEFAULT '[]'",
}

_REVISION_TABLES = ("generated_papers", "teacher_paper_drafts")

_REVIEW_QUEUE_MIGRATIONS = {
    "stability": "REAL",
    "difficulty": "REAL",
    "last_reviewed": "DATE",
    "lapses": "INTEGER NOT NULL DEFAULT 0",
}


def ensure_schema_migrations(bind) -> None:
    """Lightweight additive migration for existing local SQLite DBs (create_all never alters tables)."""
    inspector = inspect(bind)
    tables = set(inspector.get_table_names())
    if "knowledge_cards" in tables:
        existing = {c["name"] for c in inspector.get_columns("knowledge_cards")}
        missing = {k: v for k, v in _KNOWLEDGE_CARD_MIGRATIONS.items() if k not in existing}
        if missing:
            with bind.begin() as conn:
                for name, ddl in missing.items():
                    conn.execute(text(f"ALTER TABLE knowledge_cards ADD COLUMN {name} {ddl}"))
    for tbl in _REVISION_TABLES:
        if tbl in tables:
            cols = {c["name"] for c in inspector.get_columns(tbl)}
            if "revision" not in cols:
                with bind.begin() as conn:
                    conn.execute(text(f"ALTER TABLE {tbl} ADD COLUMN revision INTEGER NOT NULL DEFAULT 1"))
    if "mistake_review_queue" in tables:
        existing_r = {c["name"] for c in inspector.get_columns("mistake_review_queue")}
        missing_r = {k: v for k, v in _REVIEW_QUEUE_MIGRATIONS.items() if k not in existing_r}
        if missing_r:
            with bind.begin() as conn:
                for name, ddl in missing_r.items():
                    conn.execute(text(f"ALTER TABLE mistake_review_queue ADD COLUMN {name} {ddl}"))


def _build_engine(database_url: str):
    connect_args = {}
    is_sqlite = database_url.startswith("sqlite")
    is_memory = is_sqlite and (database_url.endswith(":memory:") or "mode=memory" in database_url)
    if is_sqlite:
        # Ensure parent directory exists for relative sqlite paths
        if ":///" in database_url and not is_memory:
            raw_path = database_url.split(":///", 1)[1]
            db_path = Path(raw_path)
            if not db_path.is_absolute():
                db_path = get_settings().backend_root / db_path
                database_url = f"sqlite:///{db_path.as_posix()}"
            db_path.parent.mkdir(parents=True, exist_ok=True)
        connect_args = {"check_same_thread": False, "timeout": 30}

    eng = create_engine(database_url, connect_args=connect_args, future=True)

    if is_sqlite:
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=5000")
            if not is_memory:
                cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()

    return eng


settings = get_settings()
engine = _build_engine(settings.DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
