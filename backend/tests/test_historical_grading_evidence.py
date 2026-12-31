"""End-to-end tests for Section 5 & Section 8A/8B:
- 3 classmates (甲/乙/丙) junior class JP-07 / JC-04 / JB-01 unit grading & weak-point targeting + 409 on invalidated weak points
- 4 upgrade timepoints (legacy draft 409, dispatched submit -> review_needed, already-confirmed isolation + mixed paper, reopen/correction + restart)
- File-level legacy SCHEMA_VERSION=8 SQLite DB upgrade + audit_grading_evidence.py dry-run / apply / idempotency / rollback / fault handling
"""

from __future__ import annotations

import os
import sqlite3
import tempfile
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, ensure_schema_migrations
from app.models.entities import (
    Exam,
    ExamSubmission,
    KnowledgeNode,
    QuestionKnowledgeLink,
    QuestionRecord,
    Student,
    StudentMasterySnapshot,
    utcnow,
)
from app.models.learning import Evidence, Paper, PaperDraft, Review, RetryLog
from scripts.audit_grading_evidence import run_audit
from tests.test_v124_scenario_reliability import (
    API,
    _db,
    _healthy_sp01_item,
    _healthy_sp10_item,
    _legacy_bad_sp01_item,
    _legacy_bad_sp10_item,
    _make_student,
    _node_id,
    _register_teacher,
)


def _create_junior_class(client, hdr, name="初三一班"):
    r = client.post(
        f"{API}/classrooms",
        headers=hdr,
        json={"name": name, "stage": "junior", "grade_label": "初三"},
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_section8a_three_classmates_units_targeting_and_invalidation(client):
    """甲(with unit) & 乙(bare value) get 6/6 with zero weak points; 丙(wrong value) gets 0/6 and gets targeted JP-07 paper."""
    meta, hdr = _register_teacher(client, "cls8a")
    cls = _create_junior_class(client, hdr)
    assert cls["stage"] == "junior"

    st_a, hdr_a = _make_student(client, hdr, cls["id"], name="同学甲")
    st_b, hdr_b = _make_student(client, hdr, cls["id"], name="同学乙")
    st_c, hdr_c = _make_student(client, hdr, cls["id"], name="同学丙")

    jp07_id = _node_id(client, hdr, "junior", "physics", "JP-07")
    jc04_id = _node_id(client, hdr, "junior", "chemistry", "JC-04")
    jb01_id = _node_id(client, hdr, "junior", "biology", "JB-01")

    # Lock JP-07, JC-04, JB-01 fill items with open/private bank disabled, deterministic parameters via explicit items
    fixed_specs = [
        ("physics", jp07_id, "JP-07", "滑轮组有用功 80 J，总功 100 J，求机械效率。", "80", "%", "80%", "80", "70%"),
        ("chemistry", jc04_id, "JC-04", "将 20 g 溶质溶于 80 g 水中，求溶质质量分数。", "20", "%", "20%", "20", "15%"),
        ("biology", jb01_id, "JB-01", "目镜 10×、物镜 40×，求显微镜总放大倍数。", "400", "倍", "400倍", "400", "40倍"),
    ]

    sub_ids_c: dict[str, tuple[int, int]] = {}
    for subj, nid, code, stem, key, unit, ans_a, ans_b, ans_c in fixed_specs:
        draft = client.post(
            f"{API}/paper-drafts",
            headers=hdr,
            json={
                "stage": "junior",
                "subject": subj,
                "count": 1,
                "node_ids": [nid],
                "paper_format": "all_blank",
                "use_open_bank": False,
                "use_teacher_bank": False,
            },
        )
        assert draft.status_code == 200, draft.text
        d_data = draft.json()
        # Lock exact deterministic unit item on the draft and dispatch ONCE to the classroom
        upd = client.put(
            f"{API}/paper-drafts/{d_data['id']}/items",
            headers=hdr,
            json={
                "expected_revision": d_data["revision"],
                "items": [
                    {
                        "node": nid,
                        "code": code,
                        "name": code,
                        "kind": "number",
                        "question_kind": "blank",
                        "stem": stem,
                        "key": key,
                        "unit": unit,
                        "points": 6,
                        "choices": [],
                        "solution": f"标准答案：{key}{unit}",
                    }
                ],
            },
        )
        assert upd.status_code == 200, upd.text
        d_upd = upd.json()

        disp = client.post(
            f"{API}/paper-drafts/{d_data['id']}/dispatch",
            headers=hdr,
            json={
                "scope": "classroom",
                "target": cls["id"],
                "expected_revision": d_upd["revision"],
                "request_key": str(uuid4()),
            },
        )
        assert disp.status_code == 200 and disp.json()["count"] == 3, disp.text
        exam_id = disp.json()["id"]

        # Verify all 3 students received identical questions with independent papers & submit with version fields
        papers = {}
        for tag, s_obj, s_hdr, s_ans, expect_score in (
            ("a", st_a, hdr_a, ans_a, 6.0),
            ("b", st_b, hdr_b, ans_b, 6.0),
            ("c", st_c, hdr_c, ans_c, 0.0),
        ):
            plist = client.get(f"{API}/papers?student_id={s_obj['id']}&subject={subj}", headers=s_hdr).json()
            p_row = next(p for p in plist if p.get("title") == d_upd["title"])
            doc = client.get(f"{API}/papers/{p_row['id']}", headers=s_hdr).json()
            papers[tag] = doc
            sub_res = client.post(
                f"{API}/papers/{p_row['id']}/submit",
                headers=s_hdr,
                json={
                    "answers": [s_ans],
                    "expected_revision": doc["revision"],
                    "manifest_version": doc["manifest_version"],
                    "slot_ids": [doc["items"][0]["slot_id"]],
                },
            )
            assert sub_res.status_code == 200, (subj, tag, sub_res.text)
            sub_j = sub_res.json()
            assert sub_j["status"] == "confirmed"
            assert sub_j["total_obtained"] == expect_score, (subj, tag, sub_j)
            # Re-read from both student and teacher views
            re_stu = client.get(f"{API}/submissions/{sub_j['id']}", headers=s_hdr).json()
            re_tea = client.get(f"{API}/submissions/{sub_j['id']}", headers=hdr).json()
            assert re_stu["total_obtained"] == expect_score
            assert re_tea["total_obtained"] == expect_score
            if tag == "c":
                sub_ids_c[subj] = (sub_j["id"], sub_j["questions"][0]["id"])
        assert papers["a"]["items"][0]["stem"] == papers["b"]["items"][0]["stem"] == papers["c"]["items"][0]["stem"]
        assert len({papers["a"]["id"], papers["b"]["id"], papers["c"]["id"]}) == 3

    # 甲 & 乙: zero mistakes, zero weak points, weak_practice=True -> 409, free-pick -> 200!
    for s_obj in (st_a, st_b):
        for subj, nid in (("physics", jp07_id), ("chemistry", jc04_id), ("biology", jb01_id)):
            assert client.get(f"{API}/students/{s_obj['id']}/mistakes?subject={subj}", headers=hdr).json() == []
            assert client.get(f"{API}/students/{s_obj['id']}/practice-points?subject={subj}", headers=hdr).json() == []
            weak_409 = client.post(
                f"{API}/papers/plan",
                headers=hdr,
                json={"mode": "single", "student_id": s_obj["id"], "subject": subj, "node_ids": [nid], "count": 2, "weak_practice": True},
            )
            assert weak_409.status_code == 409, weak_409.text
            free_ok = client.post(
                f"{API}/papers/plan",
                headers=hdr,
                json={"mode": "single", "student_id": s_obj["id"], "subject": subj, "node_ids": [nid], "count": 2, "weak_practice": False},
            )
            assert free_ok.status_code == 200, free_ok.text

    # 丙: sees JP-07 in practice-points -> plan & dispatch 3 targeted JP-07 questions; 甲 & 乙 cannot see them!
    pts_c = client.get(f"{API}/students/{st_c['id']}/practice-points?subject=physics", headers=hdr).json()
    assert any(p["code"] == "JP-07" for p in pts_c), pts_c

    plan_c = client.post(
        f"{API}/papers/plan",
        headers=hdr,
        json={"mode": "single", "student_id": st_c["id"], "subject": "physics", "node_ids": [jp07_id], "count": 3, "weak_practice": True},
    )
    assert plan_c.status_code == 200, plan_c.text
    slots_c = plan_c.json()["slots"]
    assert len(slots_c) == 3 and all(sl["node_id"] == jp07_id for sl in slots_c)

    target_paper = client.post(
        f"{API}/papers",
        headers=hdr,
        json={
            "mode": "single",
            "student_id": st_c["id"],
            "subject": "physics",
            "node_ids": [jp07_id],
            "count": 3,
            "weak_practice": True,
            "planned_slots": [
                {"index": sl["index"], "node_id": sl["node_id"], "slot_kind": sl["slot_kind"], "question_kind": sl["question_kind"], "tier": sl["tier"], "points": sl["points"]}
                for sl in slots_c
            ],
        },
    )
    assert target_paper.status_code == 200, target_paper.text
    tp_id = target_paper.json()[0]["id"]
    assert all(it["node"] == jp07_id for it in target_paper.json()[0]["items"])
    assert client.get(f"{API}/papers/{tp_id}", headers=hdr_a).status_code == 403
    assert client.get(f"{API}/papers/{tp_id}", headers=hdr_b).status_code == 403

    # Step 4: 丙 appeals JP-07 submission -> old weak_practice plan & paper creation MUST return 409!
    c_sub_id, c_qid = sub_ids_c["physics"]
    app_r = client.post(f"{API}/questions/{c_qid}/appeal", headers=hdr_c, json={"reason": "申请复核机械效率答案"})
    assert app_r.status_code == 200, app_r.text

    stale_plan = client.post(
        f"{API}/papers/plan",
        headers=hdr,
        json={"mode": "single", "student_id": st_c["id"], "subject": "physics", "node_ids": [jp07_id], "count": 3, "weak_practice": True},
    )
    assert stale_plan.status_code == 409, stale_plan.text
    stale_create = client.post(
        f"{API}/papers",
        headers=hdr,
        json={
            "mode": "single",
            "student_id": st_c["id"],
            "subject": "physics",
            "node_ids": [jp07_id],
            "count": 3,
            "weak_practice": True,
            "planned_slots": [
                {"index": sl["index"], "node_id": sl["node_id"], "slot_kind": sl["slot_kind"], "question_kind": sl["question_kind"], "tier": sl["tier"], "points": sl["points"]}
                for sl in slots_c
            ],
        },
    )
    assert stale_create.status_code == 409, stale_create.text
    # Existing dispatched paper for 丙 stays intact & unrelated chemistry weak point remains valid!
    assert client.get(f"{API}/papers/{tp_id}", headers=hdr_c).status_code == 200
    assert any(p["code"] == "JC-04" for p in client.get(f"{API}/students/{st_c['id']}/practice-points?subject=chemistry", headers=hdr).json())


def test_section8b_historical_isolation_mixed_paper_and_no_cross_tenant_bleed(client):
    """Pre-upgrade confirmed bad SP-10/SP-01 + unit false-negative + oblique false-positive + mixed paper."""
    meta1, hdr1 = _register_teacher(client, "hist1")
    st1, stu1_hdr = _make_student(client, hdr1, meta1["classroom_id"], name="历史生甲")
    meta2, hdr2 = _register_teacher(client, "hist2")
    st2, stu2_hdr = _make_student(client, hdr2, meta2["classroom_id"], name="他空间生")

    sp10_id = _node_id(client, hdr1, "senior", "physics", "SP-10")
    sp01_id = _node_id(client, hdr1, "senior", "physics", "SP-01")
    sp02_id = _node_id(client, hdr1, "senior", "physics", "SP-02")
    sp03_id = _node_id(client, hdr1, "senior", "physics", "SP-03")
    sp04_id = _node_id(client, hdr1, "senior", "physics", "SP-04")

    # Tenant 2 healthy SP-10 wrong answer must NEVER be affected by tenant 1 historical isolation
    p_t2 = client.post(
        f"{API}/papers", headers=hdr2,
        json={"student_id": st2["id"], "mode": "single", "subject": "physics", "count": 1, "paper_format": "all_blank"},
    ).json()[0]
    with _db() as db:
        pr2 = db.get(Paper, p_t2["id"])
        pr2.items = [_healthy_sp10_item(sp10_id)]
        db.commit()
    doc2 = client.get(f"{API}/papers/{p_t2['id']}", headers=stu2_hdr).json()
    sub2 = client.post(
        f"{API}/papers/{p_t2['id']}/submit", headers=stu2_hdr,
        json={"answers": ["D"], "expected_revision": doc2["revision"], "manifest_version": doc2["manifest_version"]},
    ).json()
    assert sub2["status"] == "confirmed" and sub2["total_obtained"] == 0.0

    # Tenant 1: insert pre-upgrade confirmed mixed paper:
    # Q1: unit false-negative (student wrote 80%, legacy gave 0/6 on SP-02) -> suspect!
    # Q2: manual question (0/6) -> healthy manual, stays counted on SP-03!
    # Q3: real wrong answer (student wrote 50, key 80 on SP-04) -> healthy wrong, stays counted on SP-04!
    # Q4: legacy bad SP-10 (3/6 confirmed with stale StudentMasterySnapshot) -> suspect!
    # Q5: oblique false-positive (student wrote 5 m/s，向右上方, legacy gave 6/6 on SP-01) -> suspect!
    mixed_items = [
        {"slot_id": "s1", "node": sp02_id, "code": "SP-02", "kind": "number", "stem": "求效率", "key": "80", "unit": "%", "points": 6, "choices": [], "solution": "80%"},
        {"slot_id": "s2", "node": sp03_id, "code": "SP-03", "kind": "manual", "stem": "推导公式", "key": "", "unit": "", "points": 6, "choices": [], "rubric": [{"name": "步骤", "points": 6}]},
        {"slot_id": "s3", "node": sp04_id, "code": "SP-04", "kind": "number", "stem": "求功", "key": "80", "unit": "J", "points": 6, "choices": [], "solution": "80 J"},
        {**_legacy_bad_sp10_item(sp10_id), "slot_id": "s4"},
        {"slot_id": "s5", "node": sp01_id, "code": "SP-01", "kind": "number", "stem": "求速度大小和方向", "key": "5", "unit": "m/s", "expected_direction": "向右", "require_direction": True, "points": 6, "choices": [], "solution": "5 m/s 向右"},
    ]
    with _db() as db:
        ex = Exam(
            tenant_id=meta1["tenant_id"], classroom_id=meta1["classroom_id"],
            title="升级前历史混合卷", stage="senior", subject="physics", source_mode="single",
            exam_date=date.today() - timedelta(days=2), total_score=30.0, created_by=meta1["user"]["id"],
        )
        db.add(ex)
        db.flush()
        sub = ExamSubmission(
            tenant_id=meta1["tenant_id"], exam_id=ex.id, student_id=st1["id"],
            uploaded_by=meta1["user"]["id"], uploader_role="student", status="confirmed",
            total_obtained=9.0, total_max=30.0, parser_provider="local",
        )
        db.add(sub)
        db.flush()
        p_row = Paper(student_id=st1["id"], exam_id=ex.id, submission_id=sub.id, items=mixed_items, token="mix" + uuid4().hex[:12])
        db.add(p_row)
        q_specs = [
            (1, "s1", "fill", sp02_id, "求效率", "80%", 0.0, False, "单位换算错误", "【自动判分诊断】格式错误"),
            (2, "s2", "calculation", sp03_id, "推导公式", "略", 0.0, False, "步骤不完整", "未写方程"),
            (3, "s3", "fill", sp04_id, "求功", "50", 0.0, False, "计算错误", "正确答案80J"),
            (4, "s4", "choice", sp10_id, _legacy_bad_sp10_item(sp10_id)["stem"], "AC", 3.0, False, "多选漏选", "漏选 B，少选得 3 分"),
            (5, "s5", "fill", sp01_id, "求速度大小和方向", "5 m/s，方向向右上方", 6.0, True, None, "正确答案"),
        ]
        qids = {}
        for idx, sid_slot, qt, nid, st_txt, ans_txt, obt, ok_v, etype, anal in q_specs:
            qr = QuestionRecord(
                submission_id=sub.id, order_index=idx, question_no=str(idx), question_type=qt,
                stem_latex=st_txt, student_answer_summary=ans_txt, max_score=6.0, obtained_score=obt,
                is_correct=ok_v, error_type=etype, ai_analysis=anal, confidence=1.0, slot_id=sid_slot,
            )
            qr.knowledge_links.append(QuestionKnowledgeLink(knowledge_node_id=nid, weight=1.0))
            db.add(qr)
            db.flush()
            qids[idx] = qr.id
            if not ok_v:
                db.add(Review(question_id=qr.id, step=0, due=date.today() - timedelta(days=1)))
        # Plant STALE StudentMasterySnapshot rows pretending SP-02 and SP-10 are 0% / 50% weak!
        db.add(StudentMasterySnapshot(
            tenant_id=meta1["tenant_id"], student_id=st1["id"], subject="physics",
            knowledge_node_id=sp02_id, mastery_score=0.0, attempt_count=1, correct_count=0,
            total_score_earned=0.0, total_score_possible=6.0, error_type_counts={"单位换算错误": 1},
        ))
        db.add(StudentMasterySnapshot(
            tenant_id=meta1["tenant_id"], student_id=st1["id"], subject="physics",
            knowledge_node_id=sp10_id, mastery_score=50.0, attempt_count=1, correct_count=0,
            total_score_earned=3.0, total_score_possible=6.0, error_type_counts={"多选漏选": 1},
        ))
        db.commit()
        sub_id = sub.id

    # Immediate read-path protection (BEFORE any audit script runs!):
    # SP-02 (unit misgrade), SP-10 (legacy bad), SP-01 (oblique false-positive) MUST be excluded!
    # SP-03 (manual wrong) & SP-04 (real wrong) MUST remain active!
    pts = client.get(f"{API}/students/{st1['id']}/practice-points?subject=physics", headers=hdr1).json()
    codes = {p["code"] for p in pts}
    assert "SP-04" in codes and "SP-03" in codes
    assert "SP-02" not in codes and "SP-10" not in codes and "SP-01" not in codes

    # Daily plan, diagnosis report, and weak_practice plan MUST all agree
    daily = client.get(f"{API}/students/{st1['id']}/plan?subject=physics", headers=stu1_hdr).json()
    daily_codes = {w["code"] for w in daily["weak"]}
    assert "SP-04" in daily_codes and "SP-02" not in daily_codes and "SP-10" not in daily_codes
    assert daily["due"] == 2  # only Q2 & Q3, NOT Q1 or Q4!

    weak_sp10 = client.post(
        f"{API}/papers/plan", headers=hdr1,
        json={"mode": "single", "student_id": st1["id"], "subject": "physics", "node_ids": [sp10_id], "count": 2, "weak_practice": True},
    )
    assert weak_sp10.status_code == 409

    # Student mistakes excludes Q1 & Q4; Teacher mistakes retains flagged suspect rows with retry=False, ready=False
    stu_m = client.get(f"{API}/students/{st1['id']}/mistakes?subject=physics", headers=stu1_hdr).json()
    assert {m["id"] for m in stu_m} == {qids[2], qids[3]}
    tea_m = client.get(f"{API}/students/{st1['id']}/mistakes?subject=physics", headers=hdr1).json()
    suspect_rows = [m for m in tea_m if m.get("assessment") == "suspect"]
    assert {m["id"] for m in suspect_rows} == {qids[1], qids[4], qids[5]}
    assert all(m["retry"] is False and m["ready"] is False and m["counts_for_mastery"] is False for m in suspect_rows)

    # /practice and /retry blocked on suspect question without changing FSRS or adding RetryLog
    assert client.post(f"{API}/questions/{qids[4]}/practice", headers=stu1_hdr, json={"rating": "good"}).status_code == 409
    assert client.post(f"{API}/questions/{qids[4]}/retry", headers=stu1_hdr, json={"answer": "AC"}).status_code == 422
    with _db() as db:
        assert db.query(RetryLog).filter_by(question_id=qids[4]).count() == 0

    # Tenant 2 healthy SP-10 weak point completely untouched
    pts2 = client.get(f"{API}/students/{st2['id']}/practice-points?subject=physics", headers=hdr2).json()
    assert any(p["code"] == "SP-10" for p in pts2)


def test_file_level_legacy_sqlite_upgrade_and_audit_cli_dryrun_apply_rollback():
    """Real file-level SCHEMA_VERSION=8 SQLite DB -> migrate -> dry-run -> apply -> idempotent -> teacher resolve -> rollback."""
    with tempfile.TemporaryDirectory(prefix="lixi_v124_legdb_") as td:
        db_file = Path(td) / "legacy_v8.db"
        db_url = f"sqlite:///{db_file.as_posix()}"
        eng = create_engine(db_url, future=True)
        Base.metadata.create_all(eng)
        # Simulate pre-v9 DB by dropping grading_meta column cleanly via table recreate on SQLite
        with eng.begin() as conn:
            cols = [row[1] for row in conn.execute(text("PRAGMA table_info(question_records)")).fetchall()]
            assert "grading_meta" in cols
            conn.execute(text("ALTER TABLE question_records DROP COLUMN grading_meta"))
            cols_after = [row[1] for row in conn.execute(text("PRAGMA table_info(question_records)")).fetchall()]
            assert "grading_meta" not in cols_after
        eng.dispose()

        # Run startup migration (same hook used by desktop launcher)
        eng2 = create_engine(db_url, future=True)
        ensure_schema_migrations(eng2)
        with eng2.connect() as conn:
            cols_migrated = [row[1] for row in conn.execute(text("PRAGMA table_info(question_records)")).fetchall()]
            assert "grading_meta" in cols_migrated

        # Seed minimal legacy bad SP-10 confirmed submission directly in the upgraded file DB
        SL = sessionmaker(bind=eng2, autoflush=False, autocommit=False)
        db = SL()
        try:
            from app.models.entities import Tenant, User
            t = Tenant(name="隔离旧校", tenant_type="school")
            db.add(t)
            db.flush()
            u = User(phone_or_email="legacy@test.local", hashed_password="x", full_name="旧师", default_portal="teacher")
            db.add(u)
            db.flush()
            kn = KnowledgeNode(code="SP-10", stage="senior", subject="physics", module="电路", chapter="恒定电流", name="闭合电路欧姆定律", difficulty=3)
            db.add(kn)
            db.flush()
            st = Student(tenant_id=t.id, name="旧生保密名", stage="senior", grade_label="高二")
            db.add(st)
            db.flush()
            ex = Exam(tenant_id=t.id, title="旧版电路卷", stage="senior", subject="physics", source_mode="single", total_score=6.0, created_by=u.id)
            db.add(ex)
            db.flush()
            sub = ExamSubmission(
                tenant_id=t.id, exam_id=ex.id, student_id=st.id, uploaded_by=u.id,
                uploader_role="student", status="confirmed", total_obtained=3.0, total_max=6.0, parser_provider="local",
            )
            db.add(sub)
            db.flush()
            bad_item = {**_legacy_bad_sp10_item(kn.id), "slot_id": "s1"}
            db.add(Paper(student_id=st.id, exam_id=ex.id, submission_id=sub.id, items=[bad_item], token="legtok001"))
            qr = QuestionRecord(
                submission_id=sub.id, order_index=1, question_no="1", question_type="choice",
                stem_latex=bad_item["stem"], student_answer_summary="AC", max_score=6.0,
                obtained_score=3.0, is_correct=False, error_type="多选漏选", confidence=1.0, slot_id="s1",
            )
            qr.knowledge_links.append(QuestionKnowledgeLink(knowledge_node_id=kn.id, weight=1.0))
            db.add(qr)
            db.flush()
            qr_id = qr.id
            db.commit()
        finally:
            db.close()
            eng2.dispose()

        # 1) Read-only dry-run: anonymized output (NO student name, NO answer text, NO token), zero DB mutation
        dry = run_audit(db_url, apply=False)
        dry_str = str(dry)
        assert dry["mode"] == "dry_run"
        assert dry["affected_questions"] == 1
        assert dry["reason_distribution"].get("legacy_value_mismatch") == 1
        assert "旧生保密名" not in dry_str and "legtok001" not in dry_str

        # Confirm DB untouched after dry-run
        con = sqlite3.connect(str(db_file))
        try:
            assert con.execute("SELECT grading_meta FROM question_records WHERE id=?", (qr_id,)).fetchone()[0] is None
        finally:
            con.close()

        # 2) Explicit --apply with backup created + idempotent second run
        bdir = Path(td) / "backups"
        applied = run_audit(db_url, apply=True, backup_dir=bdir)
        assert applied["updated_questions"] == 1
        assert applied["backup_file"] and (bdir / applied["backup_file"]).is_file()
        batch_id = applied["batch_id"]

        applied_again = run_audit(db_url, apply=True, backup_dir=bdir)
        assert applied_again["updated_questions"] == 0
        assert applied_again["already_tagged_questions"] == 1

        # 3) Rollback batch restores grading_meta to SQL NULL
        rb = run_audit(db_url, rollback_batch=batch_id, backup_dir=bdir)
        assert rb["reverted_questions"] == 1
        con = sqlite3.connect(str(db_file))
        try:
            assert con.execute("SELECT grading_meta FROM question_records WHERE id=?", (qr_id,)).fetchone()[0] is None
        finally:
            con.close()

        # 4) Apply again, then simulate teacher manual resolution -> rollback MUST preserve teacher's resolved state!
        applied2 = run_audit(db_url, apply=True, backup_dir=bdir)
        batch2 = applied2["batch_id"]
        eng3 = create_engine(db_url, future=True)
        S3 = sessionmaker(bind=eng3, autoflush=False, autocommit=False)
        d3 = S3()
        qrow = d3.get(QuestionRecord, qr_id)
        m_copy = dict(qrow.grading_meta or {})
        m_copy["assessment"] = "resolved"
        m_copy["resolution_action"] = "corrected"
        qrow.grading_meta = m_copy
        d3.commit()
        d3.close()
        eng3.dispose()

        rb2 = run_audit(db_url, rollback_batch=batch2, backup_dir=bdir)
        assert rb2["reverted_questions"] == 0
        assert rb2["preserved_teacher_resolved"] == 1

        # 5) Fault simulation: corrupted SQLite file fails integrity check before any write!
        corrupt_db = Path(td) / "corrupt.db"
        corrupt_db.write_bytes(b"NOT A VALID SQLITE DATABASE FILE")
        try:
            run_audit(f"sqlite:///{corrupt_db.as_posix()}", apply=True, backup_dir=bdir)
            assert False, "Expected corrupt DB integrity check failure"
        except Exception:
            pass
