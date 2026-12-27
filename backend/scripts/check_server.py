"""Smoke test only against a fresh disposable loopback database named lixi_ci_*."""
import os
import secrets
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import Settings

Settings.model_config["env_file"] = None
url = urlsplit(os.environ["DATABASE_URL"])
cache = urlsplit(os.environ["REDIS_URL"])
if (url.hostname != "127.0.0.1" or url.scheme != "postgresql+psycopg"
        or not url.path.startswith("/lixi_ci_") or cache.hostname != "127.0.0.1"):
    raise RuntimeError("Only isolated local CI services are supported")

from fastapi.testclient import TestClient
from sqlalchemy import inspect


def exercise():
    from app.core.database import engine
    from app.main import app
    from app.services.replacements import clear_candidate_store
    from app.services.shared_candidates import _connection

    assert not inspect(engine).get_table_names(), "Use an empty test database"
    api = "/api/v1"
    with TestClient(app) as c:
        assert c.get("/ready").is_success
        login = c.post(api + "/auth/register", json=dict(
            phone_or_email="smoke@example.test", password=secrets.token_urlsafe(15), portal="teacher",
            full_name="联调教师", tenant_type="school", tenant_name="合成数据",
        )).raise_for_status().json()
        teacher = {"Authorization": "Bearer " + login["access_token"]}
        group = c.get(api + "/classrooms", headers=teacher).json()[0]
        st = c.post(api + "/students", headers=teacher, json=dict(
            name="联调样本", stage="senior", grade_label="高一", classroom_id=group["id"],
        )).raise_for_status().json()
        draft = c.post(api + "/paper-drafts", headers=teacher, json=dict(
            count=3, stage="senior", subject="physics", paper_format="all_choice", use_open_bank=False,
        )).raise_for_status().json()
        path = api + "/paper-drafts/" + str(draft["id"])
        cand = c.post(path + "/items/0/candidates", headers=teacher, json=dict(
            mode="same_node", expected_revision=1, allow_cross_tier=True,
        )).raise_for_status().json()["candidates"][0]
        request = dict(candidate_id=cand["candidate_id"], expected_revision=1, operation_id=str(uuid4()))
        for _ in range(2):
            clear_candidate_store()
            _connection.cache_clear()
            result = c.post(path + "/items/0/apply-candidate", headers=teacher, json=request)
            assert result.raise_for_status().json()["revision"] == 2
        body = dict(scope="student", target=st["id"], expected_revision=2, request_key=str(uuid4()))
        def send(_):
            return c.post(path + "/dispatch", headers=teacher, json=body).raise_for_status().json()["id"]
        with ThreadPoolExecutor(2) as workers:
            assert len(set(workers.map(send, range(2)))) == 1
        papers = c.get(api + "/papers?subject=physics", headers=teacher).raise_for_status().json()
        assert len(papers) == 1
        paper = papers[0]
        c.put(api + f"/students/{st['id']}/pin", headers=teacher, json={"pin": "531394"}).raise_for_status()
        token = c.post(api + "/auth/study", json=dict(sid=st["sid"], pin="531394")).raise_for_status().json()
        child = {"X-Portal": "student", "Authorization": "Bearer " + token["access_token"]}
        def submit(_):
            return c.post(api + f"/papers/{paper['id']}/submit", headers=child, json=dict(
                answers=[q["key"] for q in paper["items"]], expected_revision=1,
                manifest_version=paper["manifest_version"], slot_ids=[q["slot_id"] for q in paper["items"]]
            )).status_code
        with ThreadPoolExecutor(2) as workers:
            assert sorted(workers.map(submit, range(2))) == [200, 409]
    # Restart runs all migrations again and must preserve the submitted paper.
    with TestClient(app) as c:
        assert c.get("/ready").is_success
        assert c.get(api + "/papers?subject=physics", headers=teacher).json()[0]["status"] == "confirmed"
    engine.dispose()
    print("SERVER_OK initial_schema shared_preview retry concurrent_dispatch concurrent_submit restart")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as home:
        os.environ.update(APP_ENV="production", UPLOAD_DIR=home, SECRET_KEY=secrets.token_urlsafe(48),
                          VISION_API_KEY="", VISION_BASE_URL="http://127.0.0.1:1", LOCAL_OCR_URL="")
        exercise()
