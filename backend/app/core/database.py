from pathlib import Path
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import get_settings
from app.core.migrations import (
    COLUMN_MIGRATIONS,
    _REVIEW_QUEUE_MIGRATIONS as _REVIEW_QUEUE_MIGRATIONS,
    resolve_column_ddl,
)


class Base(DeclarativeBase):
    pass


def ensure_schema_migrations(bind) -> None:
    """Apply the same additive changes checked by the desktop snapshot hook (dialect-aware for SQLite & PostgreSQL)."""
    inspector = inspect(bind)
    tables = set(inspector.get_table_names())
    dialect_name = getattr(getattr(bind, "dialect", None), "name", "") or ""
    with bind.begin() as conn:
        for table, changes in COLUMN_MIGRATIONS.items():
            if table not in tables:
                continue
            existing = {c["name"] for c in inspector.get_columns(table)}
            for name, ddl in changes.items():
                if name not in existing:
                    eff_ddl = resolve_column_ddl(table, name, ddl, dialect_name)
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {eff_ddl}"))
    try:
        from app.services.paper_snapshot import normalize_open_paper_identities

        normalize_open_paper_identities(bind)
    except Exception:
        # Never block schema startup if optional tables are not yet created in partial unit tests
        pass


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
