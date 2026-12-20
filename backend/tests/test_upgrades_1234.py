"""Regression tests for Groups 1–3 upgrades: innovation fallback, WAL, rate limits, quota, audit log, backup."""

import sqlite3
from types import SimpleNamespace

from app.core.config import get_settings
from app.core.database import _build_engine
from app.core.rate_limit import ai_innovate_limiter, auth_login_limiter
from app.models.entities import KnowledgeNode
from app.services import ai_variant, open_bank
from scripts.backup_db import backup_sqlite
from test_learning import register, school  # noqa: F401

API = "/api/v1"


def test_sqlite_wal_and_busy_timeout(tmp_path):
    db_file = tmp_path / "wal_check.db"
    eng = _build_engine(f"sqlite:///{db_file.as_posix()}")
    try:
        with eng.connect() as conn:
            mode = conn.exec_driver_sql("PRAGMA journal_mode").scalar()
            timeout = conn.exec_driver_sql("PRAGMA busy_timeout").scalar()
            assert str(mode).lower() == "wal"
            assert int(timeout) >= 5000
    finally:
        eng.dispose()


def test_backup_sqlite_integrity(tmp_path):
    src = tmp_path / "source.db"
    with sqlite3.connect(str(src)) as c:
        c.execute("CREATE TABLE demo (id INTEGER PRIMARY KEY, name TEXT)")
        c.execute("INSERT INTO demo (name) VALUES ('理析')")
        c.commit()
    out = backup_sqlite(src, tmp_path / "backups")
    assert out.exists()
    with sqlite3.connect(str(out)) as c:
        assert c.execute("SELECT name FROM demo").fetchall() == [("理析",)]


def test_innovation_fallback_no_silent_autosave_and_quota(client, school, monkeypatch):
    teacher, _, _, _ = school
    cat = client.get(API + "/catalog?stage=junior&subject=physics&book=6", headers=teacher).json()
    node_id = cat[0]["id"]
    res = client.post(
        API + "/my-bank/ai-innovate",
        headers=teacher,
        json={
            "node_id": node_id,
            "background_material": "2025年国产新能源汽车再生制动技术车重1800kg",
            "innovation_type": "tech_context",
            "save_to_bank": True,
            "auto_save_on_fallback": False,
        },
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["is_fallback"] is True
    assert data["fallback_reason"] == "no_api_key"
    assert data["bank_item_id"] is None
    assert data["requires_confirmation"] is True
    assert "关联背景" not in data["item"]["stem"]

    # Quota enforced when online key is configured
    settings = get_settings()
    monkeypatch.setattr(settings, "VISION_API_KEY", "mock-key")
    monkeypatch.setattr(settings, "VISION_MONTHLY_LIMIT", 1)

    class FailingClient:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._boom))

        def _boom(self, **kwargs):
            raise RuntimeError("offline")

    monkeypatch.setattr(ai_variant, "OpenAI", FailingClient)
    r1 = client.post(
        API + "/my-bank/ai-innovate",
        headers=teacher,
        json={"node_id": node_id, "background_material": "测试限额材料A", "auto_save_on_fallback": False},
    )
    assert r1.status_code == 200 and r1.json()["fallback_reason"] == "llm_error"
    r2 = client.post(
        API + "/my-bank/ai-innovate",
        headers=teacher,
        json={"node_id": node_id, "background_material": "测试限额材料B", "auto_save_on_fallback": False},
    )
    assert r2.status_code == 429


def test_login_and_ai_rate_limit(client, school):
    teacher, _, _, _ = school
    auth_login_limiter.reset()
    for _ in range(8):
        r = client.post(API + "/auth/login", json={"phone_or_email": "nope@demo.com", "password": "wrong"})
        assert r.status_code == 401
    blocked = client.post(API + "/auth/login", json={"phone_or_email": "nope@demo.com", "password": "wrong"})
    assert blocked.status_code == 429

    ai_innovate_limiter.reset()
    cat = client.get(API + "/catalog?stage=senior&subject=physics&book=6", headers=teacher).json()
    for _ in range(12):
        ok = client.post(
            API + "/my-bank/ai-innovate",
            headers=teacher,
            json={"node_id": cat[0]["id"], "background_material": "限流测试素材1234", "save_to_bank": False},
        )
        assert ok.status_code == 200
    assert (
        client.post(
            API + "/my-bank/ai-innovate",
            headers=teacher,
            json={"node_id": cat[0]["id"], "background_material": "限流测试素材1234", "save_to_bank": False},
        ).status_code
        == 429
    )


def test_audit_logs_owner_only(client, school):
    owner, st, _, _ = school
    sub_teacher = register(client, "audit_sub")
    sub_teacher["X-Tenant-Id"] = str(st["tenant_id"])
    assert client.put(
        API + "/assignments",
        headers=owner,
        json={"account": "audit_sub", "scope": "classroom", "target_id": st["classroom_id"], "subjects": ["physics"]},
    ).is_success
    # Create & delete a bank item
    item = client.post(
        API + "/my-bank",
        headers=sub_teacher,
        json={"subject": "physics", "stage": "senior", "stem": "审计测试题目"},
    ).json()
    assert client.delete(API + f"/my-bank/{item['id']}", headers=sub_teacher).is_success
    assert client.get(API + "/audit-logs", headers=sub_teacher).status_code == 403
    logs = client.get(API + "/audit-logs", headers=owner)
    assert logs.status_code == 200
    actions = {r["action"] for r in logs.json()}
    assert {"assignment.update", "bank.delete"} <= actions


def test_open_bank_bucket_search_consistent():
    res = open_bank.search("physics", "senior", source="GAOKAO-MM", kind="multi_choice", limit=5)
    assert res["total"] > 0 and all(r["subject"] == "physics" and r["stage"] == "senior" for r in res["items"])
