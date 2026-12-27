"""Regression tests for single-sheet A3 exam/sheet layouts across all 4 subjects and safe draft deletion."""

from contextlib import closing
from uuid import uuid4

import pypdfium2 as pdfium
import pytest

from app.core.database import get_db
from app.main import app
from app.models.entities import Exam, TenantMembership
from app.models.learning import AgentJob, Assignment, Paper, PaperDraft, WorkspaceCheckpoint
from test_learning import school as school  # noqa: PLC0414
from test_paper_drafts import DRAFTS, PAYLOAD, register
from test_preview_and_sheet_layouts import check_pdf


@pytest.mark.parametrize(
    "stage,subject,blueprint",
    [
        ("junior", "math", "zhongkao_math_std"),
        ("senior", "math", "gaokao_math_19"),
        ("junior", "physics", "zhongkao_physics_std"),
        ("senior", "physics", "gaokao_physics_std"),
        ("junior", "chemistry", "zhongkao_chemistry_std"),
        ("senior", "chemistry", "gaokao_chemistry_std"),
        ("junior", "biology", "zhongkao_biology_std"),
        ("senior", "biology", "gaokao_biology_std"),
    ],
)
def test_a3_standard_exams_and_sheets_fit_single_a3_sheet(client, stage, subject, blueprint):
    teacher, _ = register(client, f"a3fit_{stage}_{subject}")
    res = client.post(
        DRAFTS,
        headers=teacher,
        json={"stage": stage, "subject": subject, "blueprint": blueprint},
    )
    assert res.is_success, res.text
    root = f"{DRAFTS}/{res.json()['id']}"

    for kind in ("student", "sheet", "key"):
        meta = client.get(
            f"{root}/preview-meta",
            params={"kind": kind, "layout": "a3_double"},
            headers=teacher,
        )
        assert meta.is_success, meta.text
        body = meta.json()
        assert body["page_count"] <= 2, f"{stage}/{subject}/{blueprint} {kind} overflowed A3: {body}"
        assert body["sheet_count"] == 1
        pdf_res = client.get(
            f"{root}/pdf/{kind}",
            params={"layout": "a3_double"},
            headers=teacher,
        )
        assert pdf_res.is_success
        pages = check_pdf(pdf_res.content, 420)
        assert pages == body["page_count"] <= 2
        with closing(pdfium.PdfDocument(pdf_res.content)) as doc:
            assert len(doc) <= 2


def test_delete_draft_permissions_cleanup_and_dispatched_copy_isolation(client, school):
    teacher, st, student_hdr, parent_hdr = school
    other_teacher, _ = register(client, "other_draft_deleter")

    # 1. Create a draft and dispatch an independent student copy from it.
    created = client.post(
        DRAFTS,
        headers=teacher,
        json={"subject": "physics", "stage": st["stage"], "paper_format": "all_choice", "count": 4},
    )
    assert created.is_success, created.text
    draft = created.json()
    draft_id = draft["id"]

    dispatched = client.post(
        f"{DRAFTS}/{draft_id}/dispatch",
        headers=teacher,
        json={
            "scope": "student",
            "target": st["id"],
            "expected_revision": draft["revision"],
            "request_key": str(uuid4()),
        },
    )
    assert dispatched.is_success, dispatched.text
    dispatched_exam_id = dispatched.json()["id"]

    # Attach an active AgentJob and a WorkspaceCheckpoint to this draft.
    me = client.get("/api/v1/auth/me", headers=teacher).json()
    tenant_id = me["tenants"][0]["id"]
    db = next(app.dependency_overrides[get_db]())
    try:
        job = AgentJob(
            tenant_id=tenant_id,
            created_by=me["id"],
            subject="physics",
            job_type="ai_variant",
            target_agent="gemini",
            status="pending",
            resource_kind="draft",
            resource_id=draft_id,
            slot_index=0,
            payload={},
        )
        cp = WorkspaceCheckpoint(
            user_id=me["id"],
            tenant_id=tenant_id,
            doc_type="paper_edit",
            resource_key=f"draft:{draft_id}",
            subject="physics",
            stage=st["stage"],
            title=draft["title"],
            base_revision=draft["revision"],
            payload={"dirty": True},
        )
        db.add_all([job, cp])
        db.commit()
        job_id = job.id
    finally:
        db.close()

    # 2. Denial checks: other tenant, student, parent, and assigned exam ID must all be rejected.
    assert client.delete(f"{DRAFTS}/{draft_id}", headers=other_teacher).status_code == 404
    assert client.delete(f"{DRAFTS}/{draft_id}", headers=student_hdr).status_code == 403
    assert client.delete(f"{DRAFTS}/{draft_id}", headers=parent_hdr).status_code == 403
    assert client.delete(f"{DRAFTS}/{dispatched_exam_id}", headers=teacher).status_code == 404

    # 3. Owner deletes the draft cleanly.
    deleted = client.delete(f"{DRAFTS}/{draft_id}", headers=teacher)
    assert deleted.is_success, deleted.text
    assert deleted.json() == {"deleted": True, "id": draft_id}

    # Draft is gone from detail and list endpoints.
    assert client.get(f"{DRAFTS}/{draft_id}", headers=teacher).status_code == 404
    remaining = client.get(
        DRAFTS,
        params={"subject": "physics", "stage": st["stage"]},
        headers=teacher,
    ).json()
    assert all(row["id"] != draft_id for row in remaining)

    # Pending AgentJob cancelled & checkpoint cleaned up.
    db = next(app.dependency_overrides[get_db]())
    try:
        assert db.get(PaperDraft, draft_id) is None
        assert db.get(Exam, draft_id) is None
        refreshed_job = db.get(AgentJob, job_id)
        assert refreshed_job is not None and refreshed_job.status == "cancelled"
        assert (
            db.query(WorkspaceCheckpoint)
            .filter(
                WorkspaceCheckpoint.tenant_id == tenant_id,
                WorkspaceCheckpoint.doc_type == "paper_edit",
                WorkspaceCheckpoint.resource_key == f"draft:{draft_id}",
            )
            .count()
            == 0
        )
        assigned_paper = db.query(Paper).filter(Paper.exam_id == dispatched_exam_id).first()
        assert assigned_paper is not None
        paper_id = assigned_paper.id
    finally:
        db.close()

    # 4. Independently dispatched student paper remains completely intact and submittable!
    stu_paper = client.get(f"/api/v1/papers/{paper_id}", headers=student_hdr)
    assert stu_paper.is_success, stu_paper.text
    p_data = stu_paper.json()
    submit = client.post(
        f"/api/v1/papers/{paper_id}/submit",
        headers=student_hdr,
        json={
            "answers": ["A"] * len(p_data["items"]),
            "expected_revision": p_data["revision"],
            "manifest_version": p_data["manifest_version"],
            "slot_ids": [q["slot_id"] for q in p_data["items"]],
        },
    )
    assert submit.is_success, submit.text


def test_delete_draft_denied_after_subject_revocation(client):
    owner, _ = register(client, "revoke_draft_owner")
    other, uid = register(client, "revoke_draft_colleague")
    tid = int(owner["X-Tenant-Id"])
    db = next(app.dependency_overrides[get_db]())
    try:
        db.add(TenantMembership(tenant_id=tid, user_id=uid, role="teacher"))
        assignment = Assignment(
            tenant_id=tid, teacher_id=uid, scope="classroom", target_id=1, subject="physics"
        )
        db.add(assignment)
        db.commit()
        colleague = {**other, "X-Tenant-Id": str(tid)}
        owner_draft = client.post(DRAFTS, headers=owner, json=PAYLOAD).json()["id"]
        own_draft = client.post(DRAFTS, headers=colleague, json=PAYLOAD).json()["id"]
        # Colleague cannot delete owner's private draft even with same subject.
        assert client.delete(f"{DRAFTS}/{owner_draft}", headers=colleague).status_code == 404
        # Revoke colleague's physics assignment -> colleague can no longer delete even their own physics draft.
        db.delete(assignment)
        db.commit()
    finally:
        db.close()
    assert client.delete(f"{DRAFTS}/{own_draft}", headers=colleague).status_code == 403
    assert client.delete(f"{DRAFTS}/{owner_draft}").status_code == 401
