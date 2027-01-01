"""Comprehensive regression suite for T03: versioned workspace checkpoints, idempotent receipts,
tombstone delete anti-resurrection, isolated conflict copies, RBAC revocation, legacy v9 migration,
and tenant backup pruning."""

from __future__ import annotations

from pathlib import Path
import sqlite3
import zipfile

from sqlalchemy import create_engine, inspect

from app.core.database import Base, ensure_schema_migrations, get_db
from app.main import app
from app.models.entities import ExamSubmission, Tenant
from app.models.learning import WorkspaceCheckpoint, WorkspaceCheckpointConflict, WorkspaceCheckpointReceipt
from test_desktop_upgrade_phases import school

API = "/api/v1"


def _payload(score: int, exam_id: int = 77) -> dict:
    return {
        "exam_id": exam_id,
        "activeQNo": "15",
        "staged": {"9:5": {"score": score, "max_score": 5, "question_no": "15"}},
    }


def test_checkpoint_prevents_delayed_overwrite_and_preserves_conflict_copy(client, school):
    """Exact Masterplan T03 contrast: 1 -> 4 -> delayed 1 MUST return [200, 200, 409] and keep 4."""
    th, sh, oh, st = school
    path = API + "/workspace/checkpoints/review_draft/exam-77"
    listing = API + "/workspace/checkpoints?doc_type=review_draft"

    def save(score: int, exp_ver: int, op_id: str):
        return client.put(
            path,
            headers=th,
            json={
                "subject": "physics",
                "stage": "senior",
                "title": "mock",
                "base_revision": 12,
                "expected_checkpoint_version": exp_ver,
                "operation_id": op_id,
                "payload": _payload(score),
            },
        )

    r1 = save(1, 0, "win-a-op-1")
    assert r1.status_code == 200, r1.text
    assert r1.json()["checkpoint_version"] == 1

    r2 = save(4, 1, "win-b-op-2")
    assert r2.status_code == 200, r2.text
    assert r2.json()["checkpoint_version"] == 2

    # Delayed stale request from Window A thinking version is still 1 -> MUST be blocked with 409!
    r3 = save(1, 1, "win-a-op-late")
    assert r3.status_code == 409, r3.text
    detail = r3.json()["detail"]
    assert detail["code"] == "checkpoint_conflict"
    assert detail["current_checkpoint_version"] == 2
    assert detail["is_deleted"] is False
    assert isinstance(detail["conflict_id"], int)

    # Stored checkpoint MUST remain 4 (never rolled back to 1)
    rows = client.get(listing, headers=th).raise_for_status().json()
    assert len(rows) == 1
    assert rows[0]["checkpoint_version"] == 2
    assert rows[0]["payload"]["staged"]["9:5"]["score"] == 4

    # Single-get returns exact version & payload
    single = client.get(path, headers=th).raise_for_status().json()
    assert single["exists"] is True and single["is_deleted"] is False
    assert single["checkpoint_version"] == 2
    assert single["payload"]["staged"]["9:5"]["score"] == 4

    # Conflict copy is isolated to owner teacher only; other tenant/teacher sees 0; student gets 403
    conflicts = client.get(API + "/workspace/checkpoint-conflicts?doc_type=review_draft", headers=th).raise_for_status().json()
    assert len(conflicts) == 1
    assert conflicts[0]["id"] == detail["conflict_id"]
    assert conflicts[0]["base_checkpoint_version"] == 1
    assert conflicts[0]["server_checkpoint_version"] == 2
    assert conflicts[0]["payload"]["staged"]["9:5"]["score"] == 1

    assert client.get(listing, headers=oh).raise_for_status().json() == []
    assert client.get(API + "/workspace/checkpoint-conflicts", headers=oh).raise_for_status().json() == []
    assert client.get(listing, headers=sh).status_code == 403
    assert client.get(API + "/workspace/checkpoint-conflicts", headers=sh).status_code == 403
    assert client.delete(API + f"/workspace/checkpoint-conflicts/{detail['conflict_id']}", headers=oh).status_code == 404

    # Zero formal submissions touched
    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        assert db.query(ExamSubmission).filter_by(student_id=st["id"]).count() == 0
    finally:
        gen.close()


def test_checkpoint_idempotency_tombstone_anti_resurrection_and_428_legacy_guard(client, school):
    """Verify idempotent op replay, op-id payload conflict, tombstone delete anti-resurrection, and 428 guard."""
    th, _sh, _oh, _st = school
    path = API + "/workspace/checkpoints/review_draft/exam-88"

    # 1) Create v1 with op-a
    body_v1 = {
        "subject": "physics",
        "stage": "senior",
        "title": "期中复核",
        "expected_checkpoint_version": 0,
        "operation_id": "op-a",
        "payload": _payload(2, exam_id=88),
    }
    res1 = client.put(path, headers=th, json=body_v1).raise_for_status().json()
    assert res1["checkpoint_version"] == 1

    # 2) Same operation_id + same body -> idempotent replay returning identical v1 without bumping version
    res1_replay = client.put(path, headers=th, json=body_v1).raise_for_status().json()
    assert res1_replay == res1

    # 3) Same operation_id + DIFFERENT payload -> 409 operation_id_conflict
    body_conflict = {**body_v1, "payload": _payload(5, exam_id=88)}
    res_op_conf = client.put(path, headers=th, json=body_conflict)
    assert res_op_conf.status_code == 409
    assert res_op_conf.json()["detail"]["code"] == "operation_id_conflict"

    # 4) Concurrent first-create (expected_checkpoint_version=0 with new op_id) -> 409 conflict
    res_dup_create = client.put(path, headers=th, json={**body_v1, "operation_id": "op-concurrent-0"})
    assert res_dup_create.status_code == 409
    assert res_dup_create.json()["detail"]["code"] == "checkpoint_conflict"

    # 5) Legacy request omitting expected_checkpoint_version on version-protected row -> 428 Precondition Required
    res_legacy_put = client.put(
        path,
        headers=th,
        json={"subject": "physics", "stage": "senior", "title": "legacy", "payload": _payload(3, exam_id=88)},
    )
    assert res_legacy_put.status_code == 428
    assert res_legacy_put.json()["detail"]["code"] == "checkpoint_version_required"
    assert client.delete(path, headers=th).status_code == 428

    # 6) Delete with wrong version -> 409
    assert client.delete(path + "?expected_checkpoint_version=0&operation_id=del-bad", headers=th).status_code == 409

    # 7) Delete with matching version 1 -> bumps tombstone to v2, hides from active list
    del_ok = client.delete(path + "?expected_checkpoint_version=1&operation_id=del-1", headers=th).raise_for_status().json()
    assert del_ok["checkpoint_version"] == 2
    assert del_ok["is_deleted"] is True
    assert client.get(API + "/workspace/checkpoints?doc_type=review_draft", headers=th).raise_for_status().json() == []

    # Idempotent DELETE replay returns identical v2
    del_replay = client.delete(path + "?expected_checkpoint_version=1&operation_id=del-1", headers=th).raise_for_status().json()
    assert del_replay == del_ok

    # 8) Delayed PUTs (exp=0 or exp=1) MUST NOT resurrect deleted tombstone (409)
    for stale_ver in (0, 1):
        res_resurrect = client.put(
            path,
            headers=th,
            json={
                "subject": "physics",
                "stage": "senior",
                "title": "stale",
                "expected_checkpoint_version": stale_ver,
                "operation_id": f"late-put-{stale_ver}",
                "payload": _payload(1, exam_id=88),
            },
        )
        assert res_resurrect.status_code == 409
        assert res_resurrect.json()["detail"]["is_deleted"] is True
        assert res_resurrect.json()["detail"]["current_checkpoint_version"] == 2

    # Legacy PUT on deleted version-protected tombstone also returns 428
    assert client.put(
        path,
        headers=th,
        json={"subject": "physics", "stage": "senior", "title": "legacy", "payload": _payload(1, exam_id=88)},
    ).status_code == 428

    # Still deleted!
    assert client.get(API + "/workspace/checkpoints?doc_type=review_draft", headers=th).raise_for_status().json() == []

    # 9) Intentional new draft observing tombstone version 2 succeeds -> advances to v3 active
    revived = client.put(
        path,
        headers=th,
        json={
            "subject": "physics",
            "stage": "senior",
            "title": "重新复核",
            "expected_checkpoint_version": 2,
            "operation_id": "op-fresh-after-del",
            "payload": _payload(5, exam_id=88),
        },
    ).raise_for_status().json()
    assert revived["checkpoint_version"] == 3
    active = client.get(API + "/workspace/checkpoints?doc_type=review_draft", headers=th).raise_for_status().json()
    assert len(active) == 1 and active[0]["payload"]["staged"]["9:5"]["score"] == 5


def test_checkpoint_revoked_teacher_denied_even_on_receipt_replay(client, school):
    """Once a teacher's subject assignment is revoked, checkpoint read/write/replay/conflict access MUST be denied."""
    th, _sh, _oh, st = school
    # Create a non-owner teacher assigned to physics in the same tenant
    reg2 = client.post(
        API + "/auth/register",
        json={
            "phone_or_email": "t03_subteacher@test.local",
            "password": "StrongPassword!123",
            "portal": "teacher",
            "full_name": "任课物理师",
            "tenant_type": "school",
            "tenant_name": "临时空间",
        },
    ).raise_for_status().json()
    # Invite / assign into school tenant via owner
    inv = client.post(
        API + "/tenant/members",
        headers=th,
        json={"phone_or_email": "t03_subteacher@test.local", "role": "teacher"},
    )
    if inv.status_code != 200:
        # Fallback: directly assign membership & physics assignment on the school tenant
        gen = app.dependency_overrides[get_db]()
        db = next(gen)
        try:
            from app.models.entities import TenantMembership, User
            from app.models.learning import Assignment

            owner_me = client.get(API + "/auth/me", headers=th).raise_for_status().json()
            sub_user = db.query(User).filter_by(phone_or_email="t03_subteacher@test.local").one()
            school_tid = owner_me["tenants"][0]["id"]
            if not db.query(TenantMembership).filter_by(tenant_id=school_tid, user_id=sub_user.id).first():
                db.add(TenantMembership(tenant_id=school_tid, user_id=sub_user.id, role="teacher"))
            assign = Assignment(
                tenant_id=school_tid,
                teacher_id=sub_user.id,
                scope="classroom",
                target_id=st["classroom_id"],
                subject="physics",
            )
            db.add(assign)
            db.commit()
        finally:
            gen.close()
    else:
        owner_me = client.get(API + "/auth/me", headers=th).raise_for_status().json()
        school_tid = owner_me["tenants"][0]["id"]

    sub_headers = {"Authorization": "Bearer " + reg2["access_token"], "X-Tenant-Id": str(school_tid)}
    path = API + "/workspace/checkpoints/template_draft/tpl-phys-1"
    body = {
        "subject": "physics",
        "stage": "senior",
        "title": "物理模板草稿",
        "expected_checkpoint_version": 0,
        "operation_id": "sub-op-1",
        "payload": {"doc": {"title": "物理模板草稿", "items": []}},
    }
    r_ok = client.put(path, headers=sub_headers, json=body)
    assert r_ok.status_code == 200, r_ok.text
    # Trigger a conflict copy too
    r_cf = client.put(path, headers=sub_headers, json={**body, "operation_id": "sub-op-stale"})
    assert r_cf.status_code == 409

    # Revoke physics assignment
    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        from app.models.entities import User
        from app.models.learning import Assignment

        sub_user = db.query(User).filter_by(phone_or_email="t03_subteacher@test.local").one()
        db.query(Assignment).filter_by(tenant_id=school_tid, teacher_id=sub_user.id, subject="physics").delete()
        db.commit()
    finally:
        gen.close()

    # After revocation: replay of sub-op-1 MUST be 403, single GET 403, DELETE 403, listings empty
    assert client.put(path, headers=sub_headers, json=body).status_code == 403
    assert client.get(path, headers=sub_headers).status_code == 403
    assert client.delete(path + "?expected_checkpoint_version=1", headers=sub_headers).status_code == 403
    assert client.get(API + "/workspace/checkpoints", headers=sub_headers).raise_for_status().json() == []
    assert client.get(API + "/workspace/checkpoint-conflicts", headers=sub_headers).raise_for_status().json() == []


def test_legacy_v9_checkpoint_db_migration_and_tenant_backup_pruning(client, school, tmp_path: Path, monkeypatch):
    """Verify legacy v9 SQLite DB migrates cleanly to v10 and tenant backup prunes receipts & conflicts."""
    # 1) Legacy v9 DB file lacking new workspace_checkpoints columns
    import importlib.util

    server_spec = importlib.util.spec_from_file_location(
        "desktop_server_t03", Path(__file__).resolve().parents[2] / "desktop" / "server.py"
    )
    desktop_server = importlib.util.module_from_spec(server_spec)
    assert server_spec and server_spec.loader
    server_spec.loader.exec_module(desktop_server)

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    db_file = data_dir / "study_diag.db"
    with sqlite3.connect(db_file) as conn:
        conn.execute(
            """CREATE TABLE workspace_checkpoints (
                id INTEGER PRIMARY KEY,
                user_id INTEGER,
                tenant_id INTEGER,
                doc_type TEXT,
                resource_key TEXT,
                subject TEXT DEFAULT '',
                stage TEXT DEFAULT '',
                title TEXT DEFAULT '',
                base_revision INTEGER DEFAULT 0,
                payload TEXT DEFAULT '{}',
                updated_at TEXT
            )"""
        )
        conn.execute(
            "INSERT INTO workspace_checkpoints (id, user_id, tenant_id, doc_type, resource_key, subject, payload) "
            "VALUES (1, 1, 1, 'review_draft', 'exam-1', 'physics', '{}')"
        )
        conn.commit()

    # Pre-upgrade backup MUST detect missing v10 columns
    snap = desktop_server.backup_before_upgrade(tmp_path)
    assert snap is not None and (snap / "study_diag.db").is_file()

    eng = create_engine("sqlite:///" + db_file.as_posix())
    Base.metadata.create_all(bind=eng)
    ensure_schema_migrations(eng)
    insp = inspect(eng)
    cp_cols = {c["name"] for c in insp.get_columns("workspace_checkpoints")}
    assert {"checkpoint_version", "is_deleted", "version_enforced", "last_operation_id"} <= cp_cols
    assert {"workspace_checkpoint_receipts", "workspace_checkpoint_conflicts"} <= set(insp.get_table_names())
    with sqlite3.connect(db_file) as conn:
        row = conn.execute(
            "SELECT checkpoint_version, is_deleted, version_enforced FROM workspace_checkpoints WHERE id=1"
        ).fetchone()
        assert row == (1, 0, 0)
    eng.dispose()

    # 2) Tenant backup export MUST strictly prune other tenant's checkpoint receipts & conflict copies
    th, _sh, oh, _st = school
    for hdr, tag in ((th, "t1"), (oh, "t2")):
        p = API + f"/workspace/checkpoints/review_draft/exam-{tag}"
        client.put(
            p,
            headers=hdr,
            json={
                "subject": "physics",
                "stage": "senior",
                "title": tag,
                "expected_checkpoint_version": 0,
                "operation_id": f"op-{tag}-1",
                "payload": _payload(3),
            },
        ).raise_for_status()
        # Generate a conflict copy in each tenant
        r_cf = client.put(
            p,
            headers=hdr,
            json={
                "subject": "physics",
                "stage": "senior",
                "title": tag,
                "expected_checkpoint_version": 0,
                "operation_id": f"op-{tag}-conflict",
                "payload": _payload(1),
            },
        )
        assert r_cf.status_code == 409

    # Export backup as tenant 1 owner using isolated test DB & backup root and inspect pruned SQLite snapshot
    from app.api import maintenance

    backup_home = tmp_path / "backup_home"
    backup_home.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("LIXI_DESKTOP_HOME", str(backup_home))
    live_test_db = tmp_path / "test.db"
    monkeypatch.setattr(maintenance, "_resolve_sqlite_path", lambda: live_test_db)

    exp = client.post(API + "/system/backups", headers=th)
    assert exp.status_code == 200, exp.text
    bid = exp.json()["backup"]["backup_id"]
    ver = client.post(API + f"/system/backups/{bid}/verify", headers=th).raise_for_status().json()
    assert ver["ok"] is True

    me1 = client.get(API + "/auth/me", headers=th).raise_for_status().json()
    tid1 = me1["tenants"][0]["id"]
    extracted_db = maintenance._tenant_backups_dir(tid1) / bid / "study_diag.db"
    assert extracted_db.is_file()
    with sqlite3.connect(extracted_db) as conn:
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        for tbl in ("workspace_checkpoints", "workspace_checkpoint_receipts", "workspace_checkpoint_conflicts"):
            tids = {r[0] for r in conn.execute(f"SELECT DISTINCT tenant_id FROM {tbl}").fetchall()}
            assert tids == {tid1}, f"Cross-tenant leak in {tbl}: {tids} vs {tid1}"


def test_t03_cancel_first_save_and_replay_conflict_once(client, school):
    th, *_ = school
    path = API + "/workspace/checkpoints/template_draft/test-first"
    body = {"subject": "physics", "payload": {"doc": {"title": "synthetic"}}}
    # Clearing before the debounced first PUT arrives must fence off version zero.
    first = client.delete(path, headers=th, params={"expected_checkpoint_version": 0, "operation_id": "cancel-first"})
    assert first.status_code == 200 and first.json()["checkpoint_version"] > 0
    stale = {**body, "expected_checkpoint_version": 0, "operation_id": "late-first"}
    attempts = [client.put(path, headers=th, json=stale) for _ in range(3)]
    assert [r.status_code for r in attempts] == [409, 409, 409]
    assert len({r.json()["detail"]["conflict_id"] for r in attempts}) == 1
    assert len(client.get(API + "/workspace/checkpoint-conflicts?resource_key=test-first", headers=th).json()) == 1
    assert client.get(path, headers=th).json()["is_deleted"]
    bad = client.put(path, headers=th, json={**stale, "title": "changed"})
    assert bad.json()["detail"]["code"] == "operation_id_conflict"
    # Re-open only on the current deletion marker, never using a stale request.
    v = first.json()["checkpoint_version"]
    assert client.put(path, headers=th, json={**body, "expected_checkpoint_version": v}).status_code == 200


def test_t03_old_client_cannot_revive_deleted_checkpoint(client, school):
    th, *_ = school
    path = API + "/workspace/checkpoints/template_draft/legacy"
    body = {"subject": "physics", "payload": {"doc": {"title": "old client"}}}
    assert client.put(path, headers=th, json=body).status_code == 200
    assert client.delete(path, headers=th).status_code == 200
    assert client.put(path, headers=th, json=body).status_code == 428
    assert client.get(path, headers=th).json()["is_deleted"]
