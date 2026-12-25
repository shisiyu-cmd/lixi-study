"""End-to-end tests for unified bank retrieval:
1. O(1) node-code inverted index (/open-bank?code=... & /open-bank/stats + RBAC).
2. School Bank (TeacherQuestionBankItem) priority retrieval in auto paper generation,
   strict tenant & shared_in_tenant isolation, and 30-day dedup.
3. 107k Local Open Bank (use_open_bank=True) clean-solved retrieval in auto paper generation,
   quality gates, needs_teacher_review provenance, 30-day dedup, editing & PDF export.
4. Candidate Compare & 1-click Replacement with include_open_bank=True (including multi_choice).
"""

from __future__ import annotations

from contextlib import contextmanager
from uuid import uuid4

from app.core.database import get_db
from app.main import app
from app.models.entities import KnowledgeNode, TenantMembership
from app.models.learning import Assignment, TeacherQuestionBankItem
from app.services.variants import choice_identity

API = "/api/v1"


def _db_session():
    return contextmanager(app.dependency_overrides[get_db])()


def _setup_teacher(client, tag: str, name: str = "检索验收老师"):
    uid = f"{tag}_{uuid4().hex[:6]}"
    reg = client.post(
        f"{API}/auth/register",
        json={
            "phone_or_email": f"{uid}@school.test",
            "password": "Password123!",
            "full_name": name,
            "portal": "teacher",
            "tenant_name": f"检索空间{uid}",
            "tenant_type": "school",
        },
    )
    assert reg.status_code == 200, reg.text
    tok = reg.json()["access_token"]
    hdr = {"Authorization": f"Bearer {tok}"}
    me = client.get(f"{API}/auth/me", headers=hdr).json()
    tid = me["tenants"][0]["id"]
    hdr["X-Tenant-Id"] = str(tid)
    return {"access_token": tok, "tenant_id": tid, "user": me}, hdr


def test_open_bank_code_inverted_index_stats_and_rbac(client):
    reg_a, hdr_a = _setup_teacher(client, "obidx")

    # /open-bank/stats returns exact per-node counts for senior physics
    st_res = client.get(f"{API}/open-bank/stats?stage=senior&subject=physics", headers=hdr_a)
    assert st_res.status_code == 200, st_res.text
    st = st_res.json()
    assert st["mapped_nodes"] >= 25
    assert st["total"] > 15000
    assert st["clean_solved"] > 5000
    assert st["by_code"]["SP-01"]["total"] > 100
    assert st["by_code"]["SP-01"]["clean_solved"] > 20

    # /open-bank?code=SP-01&solved=true returns ONLY SP-01 rows with solutions
    q_res = client.get(
        f"{API}/open-bank?stage=senior&subject=physics&code=SP-01&solved=true&limit=10",
        headers=hdr_a,
    )
    assert q_res.status_code == 200, q_res.text
    q_data = q_res.json()
    assert q_data["total"] == st["by_code"]["SP-01"]["solved"]
    assert len(q_data["items"]) == 10
    assert all(it["code"] == "SP-01" and bool(it.get("solution")) for it in q_data["items"])

    # Subject RBAC enforced on /open-bank/stats: math-only teacher cannot query physics stats
    reg_math, _ = _setup_teacher(client, "obmath", "纯数学老师")
    with _db_session() as db:
        db.add(TenantMembership(tenant_id=reg_a["tenant_id"], user_id=reg_math["user"]["id"], role="teacher"))
        db.add(
            Assignment(
                tenant_id=reg_a["tenant_id"],
                teacher_id=reg_math["user"]["id"],
                scope="class",
                target_id=1,
                subject="math",
            )
        )
        db.commit()
    hdr_math_in_a = {"Authorization": f"Bearer {reg_math['access_token']}", "X-Tenant-Id": str(reg_a["tenant_id"])}
    assert client.get(f"{API}/open-bank/stats?stage=senior&subject=math", headers=hdr_math_in_a).status_code == 200
    assert client.get(f"{API}/open-bank/stats?stage=senior&subject=physics", headers=hdr_math_in_a).status_code == 403


def test_teacher_bank_auto_retrieval_isolation_and_dedup(client):
    reg_a, hdr_a = _setup_teacher(client, "tba", "空间A管理员")
    _, hdr_b = _setup_teacher(client, "tbb", "空间B管理员")
    reg_a2, _ = _setup_teacher(client, "tba2", "空间A物理老师")

    with _db_session() as db:
        node = db.query(KnowledgeNode).filter(KnowledgeNode.code == "SP-01").first()
        assert node is not None
        node_id = node.id
        # Add reg_a2 as physics teacher in Tenant A
        db.add(TenantMembership(tenant_id=reg_a["tenant_id"], user_id=reg_a2["user"]["id"], role="teacher"))
        db.add(
            Assignment(
                tenant_id=reg_a["tenant_id"],
                teacher_id=reg_a2["user"]["id"],
                scope="class",
                target_id=1,
                subject="physics",
            )
        )
        # Shared item in Tenant A
        shared_item = TeacherQuestionBankItem(
            tenant_id=reg_a["tenant_id"],
            created_by=reg_a["user"]["id"],
            stage="senior",
            subject="physics",
            node_id=node_id,
            node_code="SP-01",
            kind="choice",
            question_kind="single_choice",
            points=4,
            stem="【校本共享专测】一质点由静止开始以 2 m/s^2 做匀加速直线运动，4 s 末速度大小为（　　）",
            choices=["4 m/s", "6 m/s", "8 m/s", "16 m/s"],
            key="C",
            solution="由 v = at = 2 × 4 = 8 m/s，故选 C。",
            shared_in_tenant=True,
        )
        # Private unshared item by owner A (MUST NOT be visible to reg_a2)
        private_item = TeacherQuestionBankItem(
            tenant_id=reg_a["tenant_id"],
            created_by=reg_a["user"]["id"],
            stage="senior",
            subject="physics",
            node_id=node_id,
            node_code="SP-01",
            kind="choice",
            question_kind="single_choice",
            points=4,
            stem="【仅管理员私藏】一物体以 5 m/s 初速度匀减速刹车，加速度大小 1 m/s^2，3 s 后速度为（　　）",
            choices=["1 m/s", "2 m/s", "3 m/s", "4 m/s"],
            key="B",
            solution="由 v = 5 - 1 × 3 = 2 m/s，故选 B。",
            shared_in_tenant=False,
        )
        db.add_all([shared_item, private_item])
        db.commit()
        shared_id = shared_item.id
        private_id = private_item.id

    # 1. Owner A generates a draft on SP-01 -> pulls from School Bank (shared or private)
    d1 = client.post(
        f"{API}/paper-drafts",
        headers=hdr_a,
        json={
            "stage": "senior",
            "subject": "physics",
            "paper_format": "all_choice",
            "count": 2,
            "node_ids": [node_id],
            "use_teacher_bank": True,
            "use_open_bank": False,
        },
    )
    assert d1.status_code == 200, d1.text
    providers_1 = [it.get("provider", "") for it in d1.json()["items"]]
    assert f"teacher-bank:{shared_id}" in providers_1 and f"teacher-bank:{private_id}" in providers_1

    # 2. Owner A immediately generates a second draft -> 30-day dedup skips BOTH already-used School Bank items!
    d2 = client.post(
        f"{API}/paper-drafts",
        headers=hdr_a,
        json={
            "stage": "senior",
            "subject": "physics",
            "paper_format": "all_choice",
            "count": 2,
            "node_ids": [node_id],
            "use_teacher_bank": True,
            "use_open_bank": False,
        },
    )
    assert d2.status_code == 200, d2.text
    providers_2 = [it.get("provider", "") for it in d2.json()["items"]]
    assert f"teacher-bank:{shared_id}" not in providers_2
    assert f"teacher-bank:{private_id}" not in providers_2

    # 3. Another teacher in Tenant A (reg_a2) gets shared_item, NEVER private_item!
    hdr_a2 = {"Authorization": f"Bearer {reg_a2['access_token']}", "X-Tenant-Id": str(reg_a["tenant_id"])}
    da2 = client.post(
        f"{API}/paper-drafts",
        headers=hdr_a2,
        json={
            "stage": "senior",
            "subject": "physics",
            "paper_format": "all_choice",
            "count": 2,
            "node_ids": [node_id],
            "use_teacher_bank": True,
            "use_open_bank": False,
        },
    )
    assert da2.status_code == 200, da2.text
    prov_a2 = [it.get("provider", "") for it in da2.json()["items"]]
    assert f"teacher-bank:{shared_id}" in prov_a2
    assert f"teacher-bank:{private_id}" not in prov_a2

    # 4. Tenant B NEVER receives Tenant A's School Bank items!
    db_res = client.post(
        f"{API}/paper-drafts",
        headers=hdr_b,
        json={
            "stage": "senior",
            "subject": "physics",
            "paper_format": "all_choice",
            "count": 2,
            "node_ids": [node_id],
            "use_teacher_bank": True,
            "use_open_bank": False,
        },
    )
    assert db_res.status_code == 200, db_res.text
    prov_b = [it.get("provider", "") for it in db_res.json()["items"]]
    assert not any(p.startswith("teacher-bank:") for p in prov_b)


def test_open_bank_auto_retrieval_dedup_export_and_candidates(client):
    _, hdr = _setup_teacher(client, "obauto")

    # 1. Generate a senior physics exam draft with use_open_bank=True
    d1_res = client.post(
        f"{API}/paper-drafts",
        headers=hdr,
        json={
            "stage": "senior",
            "subject": "physics",
            "blueprint": "gaokao_physics_std",
            "paper_format": "exam_mix",
            "use_open_bank": True,
            "use_teacher_bank": True,
            "include_innovation": False,
        },
    )
    assert d1_res.status_code == 200, d1_res.text
    d1 = d1_res.json()
    ob_items_1 = [it for it in d1["items"] if str(it.get("provider") or "").startswith("open-bank:")]
    assert len(ob_items_1) >= 3, f"Expected multiple open-bank items retrieved, got {len(ob_items_1)}"
    for it in ob_items_1:
        assert it["code"]
        assert len(it.get("solution") or "") >= 12
        assert it.get("external_id") and it.get("source_note")
        assert len(it.get("choices") or []) == 4
        assert len(set(map(choice_identity, it["choices"]))) == 4
        if it["provider"] != "open-bank:理析原创":
            assert it.get("needs_teacher_review") is True and it.get("verified") is False

    # 2. Generating a second draft avoids repeating first draft's open-bank external_ids (30-day dedup)
    d2_res = client.post(
        f"{API}/paper-drafts",
        headers=hdr,
        json={
            "stage": "senior",
            "subject": "physics",
            "blueprint": "gaokao_physics_std",
            "paper_format": "exam_mix",
            "use_open_bank": True,
            "use_teacher_bank": True,
            "include_innovation": False,
        },
    )
    assert d2_res.status_code == 200, d2_res.text
    d2 = d2_res.json()
    ext_1 = {it["external_id"] for it in ob_items_1}
    ext_2 = {it["external_id"] for it in d2["items"] if it.get("external_id")}
    assert ext_1.isdisjoint(ext_2), f"30-day dedup failed: overlapping open_bank ids {ext_1 & ext_2}"

    # 3. Editing points on a draft containing auto-retrieved open_bank items + student PDF export both work cleanly
    upd = client.put(
        f"{API}/paper-drafts/{d1['id']}/items",
        headers=hdr,
        json={"points": {"0": 5}, "expected_revision": d1["revision"]},
    )
    assert upd.status_code == 200, upd.text
    pdf = client.get(f"{API}/paper-drafts/{d1['id']}/pdf/student", headers=hdr)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")

    # 4. Candidate preview with include_open_bank=True unlocks clean solved open-bank options (including multi_choice!)
    mc_idx = next(i for i, it in enumerate(d2["items"]) if it.get("question_kind") == "multi_choice")
    prev_off = client.post(
        f"{API}/paper-drafts/{d2['id']}/items/{mc_idx}/candidates",
        headers=hdr,
        json={"mode": "same_node", "limit": 3, "include_open_bank": False},
    )
    assert prev_off.status_code == 200, prev_off.text
    assert prev_off.json()["open_bank_available_count"] > 0

    prev_on = client.post(
        f"{API}/paper-drafts/{d2['id']}/items/{mc_idx}/candidates",
        headers=hdr,
        json={"mode": "same_node", "limit": 3, "include_open_bank": True},
    )
    assert prev_on.status_code == 200, prev_on.text
    cands = prev_on.json()["candidates"]
    ob_cand = next((c for c in cands if str(c["item"].get("provider") or "").startswith("open-bank:")), None)
    assert ob_cand is not None, f"Expected at least one open-bank candidate, got {[c['source_label'] for c in cands]}"
    assert "本地题包" in ob_cand["source_label"] or "理析原创" in ob_cand["source_label"]

    # Apply the open-bank candidate atomically and verify external_id & source_note are preserved!
    app_res = client.post(
        f"{API}/paper-drafts/{d2['id']}/items/{mc_idx}/apply-candidate",
        headers=hdr,
        json={"candidate_id": ob_cand["candidate_id"], "expected_revision": d2["revision"]},
    )
    assert app_res.status_code == 200, app_res.text
    applied_item = app_res.json()["items"][mc_idx]
    assert applied_item["external_id"] == ob_cand["item"]["external_id"]
    assert applied_item["source_note"] == ob_cand["item"]["source_note"]
    assert applied_item["question_kind"] == "multi_choice"
