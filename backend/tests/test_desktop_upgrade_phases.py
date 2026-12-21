"""Comprehensive automated verification for Desktop Upgrade Phases 0-5."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from uuid import uuid4

import pytest

from app.core.config import get_settings
from app.core.database import Base, ensure_schema_migrations

API = "/api/v1"


@pytest.fixture
def school(client):
    uid = uuid4().hex[:6]
    reg = client.post(
        API + "/auth/register",
        json={
            "phone_or_email": f"desk_{uid}@school.test",
            "full_name": "桌面测试老师",
            "password": "Password123!",
            "portal": "teacher",
            "tenant_name": f"桌面测试校{uid}",
            "tenant_type": "school",
        },
    ).json()
    t_hdr = {"Authorization": "Bearer " + reg["access_token"]}
    cid = client.get(API + "/classrooms", headers=t_hdr).json()[0]["id"]
    stu = client.post(
        API + "/students",
        headers=t_hdr,
        json={"name": "样例学生", "classroom_id": cid, "stage": "senior", "grade_label": "高二"},
    ).json()
    client.put(API + f"/students/{stu['id']}/pin", headers=t_hdr, json={"pin": "123456"})
    s_tok = client.post(API + "/auth/study", json={"sid": stu["sid"], "pin": "123456"}).json()["access_token"]
    s_hdr = {"Authorization": "Bearer " + s_tok, "X-Portal": "student"}

    # Second isolated teacher in a different tenant for cross-tenant isolation assertions
    reg2 = client.post(
        API + "/auth/register",
        json={
            "phone_or_email": f"other_{uid}@school.test",
            "full_name": "外空间老师",
            "password": "Password123!",
            "portal": "teacher",
            "tenant_name": f"外空间学校{uid}",
            "tenant_type": "school",
        },
    ).json()
    other_hdr = {"Authorization": "Bearer " + reg2["access_token"]}
    return t_hdr, s_hdr, other_hdr, stu


def test_phase0_build_info_safe_and_complete(client):
    r = client.get(API + "/system/build-info")
    assert r.status_code == 200
    data = r.json()
    assert data["product_name"] == "理析学情"
    assert data["product_version"]
    assert data["schema_version"] >= 2
    assert data["question_bank_packs"] >= 11
    assert set(data["features"].keys()) == {
        "desktopCommands",
        "workspaceTabs",
        "taskCenter",
        "presentationWindow",
    }
    raw = json.dumps(data, ensure_ascii=False)
    assert "SECRET_KEY" not in raw
    assert "C:\\" not in raw and "/Users/" not in raw


def test_phase2_old_draft_recovery_concurrency_lock_and_clone(client, school):
    teacher, student, _, _ = school
    # Create 22 drafts so the first one falls out of the recent-20 list
    draft_ids = []
    for _ in range(22):
        r = client.post(
            API + "/paper-drafts",
            headers=teacher,
            json={"stage": "senior", "subject": "physics", "count": 2, "target": 65, "book": 2},
        )
        assert r.status_code == 200, r.text
        draft_ids.append(r.json()["id"])

    recent = client.get(API + "/paper-drafts?subject=physics&stage=senior", headers=teacher).json()
    assert len(recent) == 20
    oldest_id = draft_ids[0]
    assert all(d["id"] != oldest_id for d in recent)

    # Phase 2: Recover >20th draft directly by ID
    recovered = client.get(f"{API}/paper-drafts/{oldest_id}", headers=teacher)
    assert recovered.status_code == 200
    doc = recovered.json()
    assert doc["id"] == oldest_id
    assert doc["revision"] == 1

    # RBAC deny: student cannot read teacher private draft
    assert client.get(f"{API}/paper-drafts/{oldest_id}", headers=student).status_code == 403

    # Optimistic concurrency lock: matching expected_revision succeeds & bumps revision to 2
    ok_edit = client.put(
        f"{API}/paper-drafts/{oldest_id}/items",
        headers=teacher,
        json={"points": {"0": 7}, "expected_revision": 1},
    )
    assert ok_edit.status_code == 200, ok_edit.text
    assert ok_edit.json()["revision"] == 2
    assert ok_edit.json()["items"][0]["points"] == 7

    # Stale expected_revision=1 MUST be rejected with 409 and NOT overwrite points
    conflict = client.put(
        f"{API}/paper-drafts/{oldest_id}/items",
        headers=teacher,
        json={"points": {"0": 9}, "expected_revision": 1},
    )
    assert conflict.status_code == 409
    latest = client.get(f"{API}/paper-drafts/{oldest_id}", headers=teacher).json()
    assert latest["revision"] == 2
    assert latest["items"][0]["points"] == 7

    # Stale replace MUST also return 409
    stale_replace = client.post(
        f"{API}/paper-drafts/{oldest_id}/items/0/replace",
        headers=teacher,
        json={"mode": "same_node", "expected_revision": 1},
    )
    assert stale_replace.status_code == 409

    # Clone-to-draft creates an independent copy at revision 1
    cloned = client.post(f"{API}/paper-drafts/{oldest_id}/clone-draft", headers=teacher)
    assert cloned.status_code == 200
    assert cloned.json()["id"] != oldest_id
    assert cloned.json()["revision"] == 1


def test_phase2_workspace_tabs_and_checkpoints_isolated(client, school):
    teacher, student, _, _ = school
    tabs = [
        {"key": f"t-{i}", "kind": "paper_draft", "resourceId": i, "subject": "physics", "title": f"物理卷 {i}", "selectedIndex": 6}
        for i in range(8)
    ]
    # Pydantic enforces max 6 open_tabs
    too_many = client.put(
        API + "/workspace/state",
        headers=teacher,
        json={"open_tabs": tabs, "active_tab_key": "t-0", "recent_docs": tabs[:3]},
    )
    assert too_many.status_code == 422

    saved = client.put(
        API + "/workspace/state",
        headers=teacher,
        json={"open_tabs": tabs[:6], "active_tab_key": "t-2", "recent_docs": tabs[:3]},
    )
    assert saved.status_code == 200
    fetched = client.get(API + "/workspace/state", headers=teacher).json()
    assert len(fetched["open_tabs"]) == 6
    assert fetched["active_tab_key"] == "t-2"
    assert fetched["open_tabs"][2]["selectedIndex"] == 6

    # Student cannot access teacher workspace endpoints
    assert client.get(API + "/workspace/state", headers=student).status_code == 403

    # Controlled review checkpoint never touches real grades and isolates by account
    cp = client.put(
        API + "/workspace/checkpoints/review_draft/exam-99",
        headers=teacher,
        json={
            "subject": "physics",
            "stage": "senior",
            "title": "同题复核 · 期中物理",
            "payload": {"staged": {"1:10": {"score": 3, "question_no": "15"}}},
        },
    )
    assert cp.status_code == 200
    listed = client.get(API + "/workspace/checkpoints?doc_type=review_draft", headers=teacher).json()
    assert len(listed) == 1
    assert listed[0]["payload"]["staged"]["1:10"]["score"] == 3
    assert client.get(API + "/workspace/checkpoints", headers=student).status_code == 403

    assert client.delete(API + "/workspace/checkpoints/review_draft/exam-99", headers=teacher).status_code == 200
    assert client.get(API + "/workspace/checkpoints?doc_type=review_draft", headers=teacher).json() == []


def test_phase3_export_fingerprint_consistency_and_phase4_scrubbed_presentation(client, school):
    teacher, student, _, _ = school
    draft = client.post(
        API + "/paper-drafts",
        headers=teacher,
        json={"stage": "senior", "subject": "physics", "count": 4, "target": 65, "book": 3},
    ).json()
    pid = draft["id"]

    # Phase 3: preview-meta fingerprint verification on export
    meta = client.get(f"{API}/paper-drafts/{pid}/preview-meta?kind=student&layout=a3_double", headers=teacher).json()
    rev = meta["revision"]
    ok_pdf = client.get(
        f"{API}/paper-drafts/{pid}/pdf/student?layout=a3_double&expected_revision={rev}",
        headers=teacher,
    )
    assert ok_pdf.status_code == 200
    assert ok_pdf.headers.get("x-document-revision") == rev

    stale_pdf = client.get(
        f"{API}/paper-drafts/{pid}/pdf/student?layout=a3_double&expected_revision=stale-fingerprint",
        headers=teacher,
    )
    assert stale_pdf.status_code == 409

    # Phase 4: scrubbed presentation payload NEVER includes key, solution, rubric, student name, or SID
    pres = client.get(f"{API}/paper-drafts/{pid}/presentation", headers=teacher)
    assert pres.status_code == 200
    body = pres.json()
    assert len(body["items"]) == 4
    for item in body["items"]:
        assert "stem" in item
        assert "key" not in item
        assert "solution" not in item
        assert "rubric" not in item
        assert "student_name" not in item
        assert "sid" not in item
    assert client.get(f"{API}/paper-drafts/{pid}/presentation", headers=student).status_code == 403


def test_phase4_persisted_tasks_idempotency_and_failed_only_retry(client, school):
    teacher, student, _, _ = school
    payload = {
        "task_type": "batch_grading",
        "subject": "physics",
        "title": "高二物理期中整班批改",
        "operation_id": "op-batch-unique-001",
        "provider_id": "dashscope",
        "model_name": "qwen-vl-max-latest",
        "items": [
            {"key": "st-1", "label": "样例01", "status": "succeeded"},
            {"key": "st-2", "label": "样例02", "status": "failed", "error": "网络超时"},
            {"key": "st-3", "label": "样例03", "status": "needs_check", "error": "未收到回执"},
        ],
    }
    t1 = client.post(API + "/tasks", headers=teacher, json=payload)
    assert t1.status_code == 200
    # Idempotent replay with same operation_id returns exact same task
    t2 = client.post(API + "/tasks", headers=teacher, json=payload)
    assert t2.status_code == 200
    assert t2.json()["id"] == t1.json()["id"]
    tid = t1.json()["id"]

    # Failed-only retry resets ONLY st-2 (NEVER st-1 succeeded or st-3 needs_check)
    retried = client.post(f"{API}/tasks/{tid}/retry-failed", headers=teacher)
    assert retried.status_code == 200
    assert retried.json()["retried_keys"] == ["st-2"]
    by_key = {it["key"]: it for it in retried.json()["task"]["items"]}
    assert by_key["st-1"]["status"] == "succeeded"
    assert by_key["st-2"]["status"] == "queued"
    assert by_key["st-2"]["attempts"] == 1
    assert by_key["st-3"]["status"] == "needs_check"

    # Cancel affects only queued items
    cancelled = client.post(f"{API}/tasks/{tid}/cancel", headers=teacher)
    assert cancelled.status_code == 200
    c_by_key = {it["key"]: it for it in cancelled.json()["task"]["items"]}
    assert c_by_key["st-1"]["status"] == "succeeded"
    assert c_by_key["st-2"]["status"] == "cancelled"
    assert c_by_key["st-3"]["status"] == "needs_check"

    assert client.get(API + "/tasks", headers=student).status_code == 403


def test_phase5_backup_isolated_verify_secret_exclusion_and_redacted_diagnostics(client, school, tmp_path, monkeypatch):
    teacher, student, other_teacher, stu = school
    from app.core.database import get_db
    from app.main import app as fastapi_app

    # Create a real two-tenant disk SQLite DB & separate upload files for Tenant A and Tenant B
    db_file = tmp_path / "data" / "study_diag.db"
    up_dir = tmp_path / "uploads"
    db_file.parent.mkdir(parents=True, exist_ok=True)
    up_dir.mkdir(parents=True, exist_ok=True)

    # Create a student in Tenant B (other_teacher)
    cid_b = client.get(API + "/classrooms", headers=other_teacher).json()[0]["id"]
    stu_b = client.post(
        API + "/students",
        headers=other_teacher,
        json={"name": "外空间学生B", "classroom_id": cid_b, "stage": "senior", "grade_label": "高二"},
    ).json()

    (up_dir / "scan_tenant_a.jpg").write_bytes(b"\xff\xd8\xff\xe0tenant-a-jpeg")
    (up_dir / "scan_tenant_b.jpg").write_bytes(b"\xff\xd8\xff\xe0tenant-b-jpeg")
    # Plant sensitive files that MUST be excluded from backups
    (up_dir / ".env").write_text("VISION_API_KEY=super-secret-value", encoding="utf-8")
    (up_dir / "session.dpapi").write_bytes(b"secret-session")
    (up_dir / "session.key").write_text("secret-macos-signing-key", encoding="utf-8")

    # Seed one exam + submission per tenant referencing its own upload image, then copy live test SQLite DB to db_file
    from app.models.entities import Exam, ExamSubmission

    sessions = fastapi_app.dependency_overrides[get_db]()
    db_sess = next(sessions)
    try:
        tid_a = stu["tenant_id"]
        tid_b = stu_b["tenant_id"]
        assert tid_a != tid_b
        ex_a = Exam(tenant_id=tid_a, classroom_id=stu["classroom_id"], title="甲空间测验", subject="physics", stage="senior")
        ex_b = Exam(tenant_id=tid_b, classroom_id=cid_b, title="乙空间测验", subject="physics", stage="senior")
        db_sess.add_all([ex_a, ex_b])
        db_sess.flush()
        db_sess.add(
            ExamSubmission(
                tenant_id=tid_a,
                exam_id=ex_a.id,
                student_id=stu["id"],
                status="confirmed",
                raw_images=["/uploads/scan_tenant_a.jpg"],
                total_obtained=80,
                total_max=100,
            )
        )
        db_sess.add(
            ExamSubmission(
                tenant_id=tid_b,
                exam_id=ex_b.id,
                student_id=stu_b["id"],
                status="confirmed",
                raw_images=["/uploads/scan_tenant_b.jpg"],
                total_obtained=90,
                total_max=100,
            )
        )
        db_sess.commit()

        # Copy the live test SQLite connection onto tmp_path/data/study_diag.db so maintenance.py snapshots real schema & rows
        raw_conn = db_sess.connection().connection.driver_connection
        with sqlite3.connect(db_file) as disk_conn:
            raw_conn.backup(disk_conn)
    finally:
        sessions.close()

    settings = get_settings()
    monkeypatch.setenv("LIXI_DESKTOP_HOME", str(tmp_path))
    monkeypatch.setattr(settings, "DATABASE_URL", "sqlite:///" + db_file.as_posix())
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(up_dir))

    # RBAC: student denied
    assert client.get(API + "/system/storage-info", headers=student).status_code == 403
    assert client.post(API + "/system/backups", headers=student).status_code == 403

    # Storage info counts ONLY Tenant A's upload (excludes Tenant B, .env, session.dpapi, session.key)
    info = client.get(API + "/system/storage-info", headers=teacher)
    assert info.status_code == 200
    assert info.json()["upload_count"] == 1

    created = client.post(API + "/system/backups", headers=teacher)
    assert created.status_code == 200, created.text
    bid = created.json()["backup"]["backup_id"]
    b_path = tmp_path / "backups" / f"tenant-{tid_a}" / bid
    assert (b_path / "manifest.json").is_file()
    assert (b_path / "uploads" / "scan_tenant_a.jpg").is_file()
    assert not (b_path / "uploads" / "scan_tenant_b.jpg").exists()
    assert not (b_path / "uploads" / ".env").exists()
    assert not (b_path / "uploads" / "session.dpapi").exists()
    assert not (b_path / "uploads" / "session.key").exists()

    # Inspect the backed-up SQLite snapshot directly: MUST contain ONLY Tenant A, zero Tenant B rows!
    with sqlite3.connect(b_path / "study_diag.db") as snap_conn:
        tenant_ids = [r[0] for r in snap_conn.execute("SELECT id FROM tenants").fetchall()]
        student_names = [r[0] for r in snap_conn.execute("SELECT name FROM students").fetchall()]
        exam_titles = [r[0] for r in snap_conn.execute("SELECT title FROM exams").fetchall()]
        assert tenant_ids == [tid_a], tenant_ids
        assert "外空间学生B" not in student_names, student_names
        assert "乙空间测验" not in exam_titles, exam_titles

    # Cross-tenant isolation: Tenant B owner MUST NOT see or verify Tenant A's backup
    b_list = client.get(API + "/system/backups", headers=other_teacher)
    assert b_list.status_code == 200
    assert all(row["backup_id"] != bid for row in b_list.json()["backups"])
    b_info = client.get(API + "/system/storage-info", headers=other_teacher)
    assert b_info.status_code == 200
    assert b_info.json()["backup_count"] == 0
    assert client.post(f"{API}/system/backups/{bid}/verify", headers=other_teacher).status_code == 404

    # Isolated dry-run restore verification passes for Tenant A
    ver = client.post(f"{API}/system/backups/{bid}/verify", headers=teacher)
    assert ver.status_code == 200
    assert ver.json()["ok"] is True
    assert ver.json()["db_integrity_ok"] is True
    assert ver.json()["checked_upload_files"] == 1
    assert ver.json()["verified_in_isolation"] is True

    # Tampering a backed-up attachment MUST be caught by SHA-256 verification
    (b_path / "uploads" / "scan_tenant_a.jpg").write_bytes(b"corrupted")
    bad_ver = client.post(f"{API}/system/backups/{bid}/verify", headers=teacher)
    assert bad_ver.status_code == 200
    assert bad_ver.json()["ok"] is False
    assert any("校验损坏" in iss for iss in bad_ver.json()["issues"])

    # Redacted diagnostics exclude secrets, emails, paths, stems and scope table counts to Tenant A
    diag = client.get(API + "/system/diagnostics", headers=teacher)
    assert diag.status_code == 200
    dj = diag.json()
    assert dj["redacted"] is True
    assert dj["table_counts"]["students"] == 1
    raw_diag = json.dumps(dj, ensure_ascii=False)
    assert "super-secret-value" not in raw_diag
    assert str(tmp_path) not in raw_diag


def test_phase5_schema_migration_adds_revision_and_triggers_upgrade_backup(tmp_path):
    import sys

    desktop_dir = Path(__file__).resolve().parents[2] / "desktop"
    if str(desktop_dir) not in sys.path:
        sys.path.insert(0, str(desktop_dir))
    import server as desktop_server

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True)
    db_file = data_dir / "study_diag.db"
    # Simulate a legacy pre-upgrade database missing revision columns and new workspace tables
    with sqlite3.connect(db_file) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("CREATE TABLE teacher_paper_drafts (exam_id INTEGER PRIMARY KEY, items TEXT)")
        conn.execute("CREATE TABLE generated_papers (id INTEGER PRIMARY KEY, items TEXT)")
        conn.execute("CREATE TABLE audit_logs (id INTEGER PRIMARY KEY)")
        conn.commit()

    # Upgrade backup hook MUST detect pending upgrade and create snapshot
    snap = desktop_server.backup_before_upgrade(tmp_path)
    assert snap is not None
    assert (snap / "study_diag.db").is_file()

    # Additive migration adds revision columns safely
    from sqlalchemy import create_engine, inspect

    eng = create_engine("sqlite:///" + db_file.as_posix())
    Base.metadata.create_all(bind=eng)
    ensure_schema_migrations(eng)
    insp = inspect(eng)
    assert "revision" in {c["name"] for c in insp.get_columns("teacher_paper_drafts")}
    assert "revision" in {c["name"] for c in insp.get_columns("generated_papers")}
    assert {"workspace_states", "workspace_checkpoints", "desktop_tasks"}.issubset(set(insp.get_table_names()))
    eng.dispose()
