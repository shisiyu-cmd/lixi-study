"""Regression tests for P0 legacy persisted paper/draft scoring compatibility.

Verifies:
- Legacy auto-graded choice items (4pt with 5pt legacy rubric) and legacy multi-blank experiments
  (6pt with 2+2+2 sub_questions and 2+3+3 legacy top-level rubric) submit & dispatch cleanly.
- Original Paper / PaperDraft JSON, revision, manifest_version, slot_ids, and sub-question points are
  NEVER mutated or rewritten when submitting/dispatching legacy items; legacy OMR cards continue working.
- Strict rejection is preserved for broken manual rubrics, sub-question total mismatches (2+2+3 for 6pt),
  invalid sub-step rubrics, wrong version/slot order, duplicate submissions, unapproved external items,
  revoked enrollment, parent actors, and cross-tenant teachers.
"""

from __future__ import annotations

import io
from copy import deepcopy
from contextlib import contextmanager
from uuid import uuid4

from PIL import ImageDraw

from app.core.database import get_db
from app.main import app
from app.models.entities import Exam, ExamSubmission, KnowledgeNode
from app.models.learning import Enrollment, Paper, PaperDraft
from app.services import omr
from app.services.paper_scoring import prepare_persisted_items, verify_scores
from app.services.paper_snapshot import compute_manifest_version, ensure_item_identities
from test_learning import school as school  # noqa: PLC0414

API = "/api/v1"


def _db_session():
    return contextmanager(app.dependency_overrides[get_db])()


def _node_id(subject: str = "physics", stage: str = "senior") -> int:
    with _db_session() as db:
        node = db.query(KnowledgeNode).filter_by(stage=stage, subject=subject).first()
        assert node is not None
        return node.id


def _legacy_physics_items(nid: int, *, include_manual: bool = True) -> list[dict]:
    """Construct legacy v1.2.3-pre-fix snapshot directly (bypassing new align_scores)."""
    items: list[dict] = [
        {
            "slot_id": "s1",
            "family_id": "fam_legacy_mc1",
            "node": nid,
            "code": "SP-01",
            "name": "匀变速直线运动",
            "module": "力学",
            "tier": "basic",
            "kind": "choice",
            "question_kind": "single_choice",
            "points": 4,
            "unit": "",
            "stem": "物体做匀速直线运动，速度 2 m/s，经过 3 s 位移是多少？",
            "choices": ["6 m", "4 m", "8 m", "5 m"],
            "key": "A",
            "solution": "x = vt = 6 m。",
            # Legacy mismatched display rubric: sum=5 != points=4
            "rubric": [
                {"name": "写出关系式", "points": 2},
                {"name": "代入运算", "points": 2},
                {"name": "得出结论", "points": 1},
            ],
        },
        {
            "slot_id": "s2",
            "family_id": "fam_legacy_exp1",
            "node": nid,
            "code": "SP-01",
            "name": "匀变速直线运动",
            "module": "力学",
            "tier": "medium",
            "kind": "multi_blank",
            "question_kind": "experiment",
            "points": 6,
            "unit": "",
            "stem": "打点计时器实验数据读取。",
            "choices": [],
            "key": "1 || 2 || 3",
            "solution": "依次填 1、2、3。",
            "sub_questions": [
                {"label": "(1)", "prompt": "第一空", "kind": "number", "answer": "1", "unit": "", "points": 2},
                {"label": "(2)", "prompt": "第二空", "kind": "number", "answer": "2", "unit": "", "points": 2},
                {"label": "(3)", "prompt": "第三空", "kind": "number", "answer": "3", "unit": "", "points": 2},
            ],
            # Legacy mismatched top-level rubric: sum=8 != points=6 (while sub_questions sum=6!)
            "rubric": [
                {"name": "旧空1", "points": 2},
                {"name": "旧空2", "points": 3},
                {"name": "旧空3", "points": 3},
            ],
        },
    ]
    if include_manual:
        items.append(
            {
                "slot_id": "s3",
                "family_id": "fam_legacy_man1",
                "node": nid,
                "code": "SP-01",
                "name": "匀变速直线运动",
                "module": "力学",
                "tier": "hard",
                "kind": "manual",
                "question_kind": "essay_multi_part",
                "points": 10,
                "unit": "",
                "stem": "写出匀加速运动推导过程。",
                "choices": [],
                "key": "见解析",
                "solution": "由运动学公式推导。",
                "rubric": [
                    {"name": "列出方程", "points": 5},
                    {"name": "求出结果", "points": 5},
                ],
            }
        )
    return items


def _persist_legacy_paper(tenant_id: int, classroom_id: int, teacher_id: int, student_id: int, items: list[dict], *, title: str = "旧物理原卷") -> tuple[int, str, str]:
    """Insert a legacy Paper with manifest_version computed from its original legacy JSON."""
    raw = ensure_item_identities(deepcopy(items))
    total = sum(int(it["points"]) for it in raw)
    mv = compute_manifest_version(raw, title=title, stage="senior", subject="physics")
    tok = "leg" + uuid4().hex[:20]
    with _db_session() as db:
        exam = Exam(
            tenant_id=tenant_id,
            classroom_id=classroom_id,
            stage="senior",
            subject="physics",
            source_mode="single",
            created_by=teacher_id,
            title=title,
            total_score=total,
        )
        paper = Paper(
            student_id=student_id,
            exam=exam,
            items=raw,
            token=tok,
            revision=1,
            manifest_version=mv,
        )
        db.add(paper)
        db.commit()
        return paper.id, mv, tok


def _persist_legacy_draft(tenant_id: int, teacher_id: int, items: list[dict], *, title: str = "旧物理草稿") -> tuple[int, str]:
    raw = ensure_item_identities(deepcopy(items))
    total = sum(int(it["points"]) for it in raw)
    mv = compute_manifest_version(raw, title=title, stage="senior", subject="physics")
    with _db_session() as db:
        exam = Exam(
            tenant_id=tenant_id,
            stage="senior",
            subject="physics",
            source_mode="draft",
            created_by=teacher_id,
            title=title,
            total_score=total,
        )
        draft = PaperDraft(exam=exam, items=raw, revision=1, manifest_version=mv)
        db.add(draft)
        db.commit()
        return draft.id, mv


def test_prepare_persisted_items_pure_idempotent_and_rejects_broken_scoring():
    """Unit check: prepare_persisted_items never mutates input, is idempotent, and rejects true conflicts."""
    import pytest
    from fastapi import HTTPException

    nid = 1
    legacy = _legacy_physics_items(nid, include_manual=True)
    snap = deepcopy(legacy)
    # Strict verify_scores STILL rejects legacy un-prepared items
    with pytest.raises(HTTPException) as ei:
        verify_scores(legacy)
    assert ei.value.status_code == 409

    prepared = prepare_persisted_items(legacy)
    assert legacy == snap  # Zero in-place mutation
    assert prepare_persisted_items(prepared) == prepared  # Idempotent
    assert sum(s["points"] for s in prepared[0]["rubric"]) == 4
    assert sum(s["points"] for s in prepared[1]["rubric"]) == 6
    assert [q["points"] for q in prepared[1]["sub_questions"]] == [2, 2, 2]

    # Genuine broken sub-question sum (2+2+3=7 for 6pt) MUST STILL raise 409
    bad_sub = deepcopy(legacy)
    bad_sub[1]["sub_questions"][2]["points"] = 3
    with pytest.raises(HTTPException) as e2:
        prepare_persisted_items(bad_sub)
    assert e2.value.status_code == 409 and "第 2 题" in e2.value.detail

    # Broken manual rubric (4pt manual with 5pt rubric) MUST STILL raise 409
    bad_manual = deepcopy(legacy)
    bad_manual[2]["points"] = 4
    bad_manual[2]["rubric"] = [{"name": "步骤", "points": 5}]
    with pytest.raises(HTTPException) as e3:
        prepare_persisted_items(bad_manual)
    assert e3.value.status_code == 409 and "第 3 题" in e3.value.detail


def test_legacy_paper_submit_preserves_original_json_version_and_omr_card(client, school):
    """P0: Legacy physics paper submits with original version/slots, preserves DB JSON, and legacy OMR card works."""
    teacher, st, stu_hdr, parent_hdr = school
    me = client.get(f"{API}/auth/me", headers=teacher).json()
    tid = int(me["tenants"][0]["id"])
    nid = _node_id()

    # 1. Mixed legacy paper (4pt choice + 6pt experiment + 10pt manual)
    legacy_items = _legacy_physics_items(nid, include_manual=True)
    orig_snapshot = deepcopy(ensure_item_identities(legacy_items))
    pid, orig_mv, _ = _persist_legacy_paper(tid, st["classroom_id"], me["id"], st["id"], legacy_items)

    stu_view = client.get(f"{API}/papers/{pid}", headers=stu_hdr)
    assert stu_view.status_code == 200
    pv = stu_view.json()
    assert pv["revision"] == 1 and pv["manifest_version"] == orig_mv
    slot_ids = [it["slot_id"] for it in pv["items"]]

    # Wrong version & wrong slot order MUST still be rejected with 409 and leave no submission!
    bad_ver = client.post(
        f"{API}/papers/{pid}/submit",
        headers=stu_hdr,
        json={"answers": ["A", "1 || 2 || 99", "我的推导"], "expected_revision": 2, "manifest_version": orig_mv, "slot_ids": slot_ids},
    )
    assert bad_ver.status_code == 409
    bad_slots = client.post(
        f"{API}/papers/{pid}/submit",
        headers=stu_hdr,
        json={"answers": ["A", "1 || 2 || 99", "我的推导"], "expected_revision": 1, "manifest_version": orig_mv, "slot_ids": list(reversed(slot_ids))},
    )
    assert bad_slots.status_code == 409
    # Parent cannot submit on student's behalf (403)
    assert client.post(
        f"{API}/papers/{pid}/submit",
        headers=parent_hdr,
        json={"answers": ["A", "1 || 2 || 99", "我的推导"], "expected_revision": 1, "manifest_version": orig_mv, "slot_ids": slot_ids},
    ).status_code == 403

    # Legitimate student submission succeeds: choice=4/4, experiment(2/3 blanks)=4/6, manual=0 pending -> total 8, review_needed!
    sub_res = client.post(
        f"{API}/papers/{pid}/submit",
        headers=stu_hdr,
        json={"answers": ["A", "1 || 2 || 99", "我的推导"], "expected_revision": 1, "manifest_version": orig_mv, "slot_ids": slot_ids},
    )
    assert sub_res.status_code == 200, sub_res.text
    sub = sub_res.json()
    assert sub["status"] == "review_needed"
    assert sub["questions"][0]["obtained_score"] == 4.0
    assert sub["questions"][1]["obtained_score"] == 4.0
    assert sub["total_obtained"] == 8.0

    # Duplicate submit still rejected (409)
    assert client.post(
        f"{API}/papers/{pid}/submit",
        headers=stu_hdr,
        json={"answers": ["A", "1 || 2 || 99", "我的推导"], "expected_revision": 1, "manifest_version": orig_mv, "slot_ids": slot_ids},
    ).status_code == 409

    # Original Paper JSON, revision, manifest_version, slot_ids & sub-question points MUST remain 100% untouched!
    with _db_session() as db:
        p_after = db.get(Paper, pid)
        assert p_after is not None
        assert p_after.revision == 1
        assert p_after.manifest_version == orig_mv
        assert p_after.items == orig_snapshot

    # 2. Legacy pure-choice paper scanned via pre-existing OMR card (using original manifest_version!) succeeds
    omr_items = [deepcopy(legacy_items[0]), {**deepcopy(legacy_items[0]), "slot_id": "s2", "key": "B"}]
    pid_omr, mv_omr, _ = _persist_legacy_paper(tid, st["classroom_id"], me["id"], st["id"], omr_items, title="旧读卡卷")
    with _db_session() as db:
        p_omr = db.get(Paper, pid_omr)
        assert p_omr is not None
        img = omr.card(p_omr, st["sid"])
        draw = ImageDraw.Draw(img)
        for idx, it in enumerate(p_omr.items):
            x, y = omr.centers(idx, total=len(p_omr.items))["ABCD".index(it["key"])]
            draw.ellipse((x - 14, y - 14, x + 14, y + 14), fill=0)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=92)
        jpg = buf.getvalue()
    omr_up = client.post(f"{API}/omr", headers=teacher, files={"files": ("legacy_card.jpg", jpg, "image/jpeg")})
    assert omr_up.status_code == 200, omr_up.text
    with _db_session() as db:
        p_omr = db.get(Paper, pid_omr)
        sub_omr = db.get(ExamSubmission, p_omr.submission_id)
        assert sub_omr is not None and sub_omr.status == "confirmed" and float(sub_omr.total_obtained) == 8.0
        assert p_omr.revision == 1 and p_omr.manifest_version == mv_omr


def test_legacy_draft_dispatch_replay_isolation_and_deny_paths(client, school):
    """P0: Legacy draft dispatches cleanly without mutating draft, preserves replay, and enforces RBAC & approval gates."""
    teacher, st, stu_hdr, parent_hdr = school
    me = client.get(f"{API}/auth/me", headers=teacher).json()
    tid = int(me["tenants"][0]["id"])
    nid = _node_id()

    # Cross-tenant teacher setup
    other_reg = client.post(
        f"{API}/auth/register",
        json={"phone_or_email": f"xt_{uuid4().hex[:6]}@school.test", "password": "Password123!", "full_name": "外空间老师", "portal": "teacher", "tenant_type": "tutor"},
    ).json()
    other_hdr = {"Authorization": "Bearer " + other_reg["access_token"], "X-Tenant-Id": str(other_reg["user"]["tenants"][0]["id"])}

    legacy_items = _legacy_physics_items(nid, include_manual=True)
    orig_draft_items = deepcopy(ensure_item_identities(legacy_items))
    did, orig_mv = _persist_legacy_draft(tid, me["id"], legacy_items)

    # Cross-tenant teacher & parent cannot dispatch (404 / 403)
    req_body = {"scope": "student", "target": st["id"], "expected_revision": 1, "request_key": str(uuid4())}
    assert client.post(f"{API}/paper-drafts/{did}/dispatch", headers=other_hdr, json=req_body).status_code in (403, 404)
    assert client.post(f"{API}/paper-drafts/{did}/dispatch", headers=parent_hdr, json=req_body).status_code == 403

    # Owner dispatches legacy draft -> succeeds!
    d1 = client.post(f"{API}/paper-drafts/{did}/dispatch", headers=teacher, json=req_body)
    assert d1.status_code == 200, d1.text
    assert d1.json()["count"] == 1 and d1.json()["replayed"] is False

    # Same request_key replays idempotently without creating extra copies
    d2 = client.post(f"{API}/paper-drafts/{did}/dispatch", headers=teacher, json=req_body)
    assert d2.status_code == 200 and d2.json()["replayed"] is True and d2.json()["id"] == d1.json()["id"]

    # Source draft JSON & revision remain UNTOUCHED, while dispatched student Paper has aligned rubrics!
    with _db_session() as db:
        draft_after = db.get(PaperDraft, did)
        assert draft_after.revision == 1 and draft_after.manifest_version == orig_mv
        assert draft_after.items == orig_draft_items
        dispatched_p = db.query(Paper).filter_by(exam_id=d1.json()["id"]).first()
        assert dispatched_p is not None
        verify_scores(dispatched_p.items)

    # Unapproved external item in legacy draft STILL rejected (409) & leaves no dispatched exam
    unapproved_items = deepcopy(legacy_items)
    unapproved_items[0]["needs_teacher_review"] = True
    did_unapp, _ = _persist_legacy_draft(tid, me["id"], unapproved_items, title="未核准旧草稿")
    bad_d = client.post(
        f"{API}/paper-drafts/{did_unapp}/dispatch",
        headers=teacher,
        json={"scope": "student", "target": st["id"], "expected_revision": 1, "request_key": str(uuid4())},
    )
    assert bad_d.status_code == 409

    # Broken legacy draft (sub_questions 2+2+3 for 6pt) STILL rejected (409)
    broken_items = deepcopy(legacy_items)
    broken_items[1]["sub_questions"][2]["points"] = 3
    did_broken, _ = _persist_legacy_draft(tid, me["id"], broken_items, title="真冲突旧草稿")
    bad_b = client.post(
        f"{API}/paper-drafts/{did_broken}/dispatch",
        headers=teacher,
        json={"scope": "student", "target": st["id"], "expected_revision": 1, "request_key": str(uuid4())},
    )
    assert bad_b.status_code == 409

    # Revoking student enrollment blocks submission on an open legacy paper (403/404) & leaves no submission
    pid_rev, mv_rev, _ = _persist_legacy_paper(tid, st["classroom_id"], me["id"], st["id"], legacy_items, title="撤权旧卷")
    with _db_session() as db:
        enr = db.get(Enrollment, st["id"])
        assert enr is not None
        enr.status = "inactive"
        db.commit()
    revoked_sub = client.post(
        f"{API}/papers/{pid_rev}/submit",
        headers=stu_hdr,
        json={"answers": ["A", "1 || 2 || 3", "答"], "expected_revision": 1, "manifest_version": mv_rev},
    )
    assert revoked_sub.status_code == 409 and "归档" in revoked_sub.text
    with _db_session() as db:
        assert db.get(Paper, pid_rev).submission_id is None
