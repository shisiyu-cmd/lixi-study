import os
import secrets
import shutil
import tempfile
from pathlib import Path

import pytest
from app.core.config import Settings
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Isolate global session factories and services as well as request-scoped sessions.
_workspace = tempfile.TemporaryDirectory(prefix="lixi-pytest-")
Settings.model_config["env_file"] = None
os.environ.update(
    APP_ENV="development", SECRET_KEY=secrets.token_urlsafe(40),
    DATABASE_URL="sqlite:///" + Path(_workspace.name, "service.db").as_posix(),
    UPLOAD_DIR=str(Path(_workspace.name, "uploads")), VISION_API_KEY="",
    VISION_BASE_URL="http://127.0.0.1:1", REDIS_URL="", LOCAL_OCR_URL="", LOCAL_OCR_TOKEN="",
    EMBEDDING_MODEL="", VISION_MONTHLY_LIMIT="0",
)

from app.core.database import Base, SessionLocal, get_db
from app.core.database import engine as service_engine
from app.core.rate_limit import (
    ai_innovate_limiter,
    auth_login_fail_limiter,
    auth_login_ip_burst_limiter,
    auth_login_ip_fail_limiter,
    auth_register_limiter,
)
from app.main import app


@pytest.fixture(autouse=True)
def _reset_rate_limiters():
    auth_login_fail_limiter.reset()
    auth_login_ip_fail_limiter.reset()
    auth_login_ip_burst_limiter.reset()
    auth_register_limiter.reset()
    ai_innovate_limiter.reset()
from app.seeds.knowledge_graph import seed_knowledge_graph
from app.services.distiller import seed_default_pep_cards


@pytest.fixture(scope="session", autouse=True)
def service_db():
    Base.metadata.create_all(bind=service_engine)
    with SessionLocal() as db:
        seed_knowledge_graph(db)
        db.commit()
    service_engine.dispose()
    shutil.copyfile(Path(_workspace.name, "service.db"), Path(_workspace.name, "graph.db"))
    with SessionLocal() as db:
        seed_default_pep_cards(db)
    yield
    service_engine.dispose()
    _workspace.cleanup()



@pytest.fixture()
def client(tmp_path: Path):
    db_file = tmp_path / "test.db"
    shutil.copyfile(Path(_workspace.name, "graph.db"), db_file)
    engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    engine.dispose()


