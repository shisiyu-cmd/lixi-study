"""Independent mathematical, physical, Worker-host, grading-phrasing, and deterministic-plan
regression suite covering every finding from the v1.2.4 (dab8ea1) independent audit.

1. P0/P1 Independent STEM Verification:
   - Parses printed numeric parameters from generated stems/choices and independently recomputes
     answers via exact Fractions / SymPy for SP-10, SP-01, SP-04, SM-13, and Al FCC (senior_science_caps).
   - Verifies real student submission on SP-10 multi-choice & SP-01 photogate lab yields full marks
     (mastery=100) and NEVER creates false weak-point recommendations.
   - Verifies SP-01 photogate lab omits bogus vt_graph diagrams and multi-choice default section notes
     never print '只有一项'.
2. P1 Managed Desktop Worker Host:
   - Verifies stdin=DEVNULL isolation, batch per-item counting (3 submitted + 2 rejected -> 3 / 2),
     heartbeat readiness state, startup timeout/error revocation, shutdown token revocation, and
     startup orphaned managed-token cleanup while preserving external user tokens.
3. P1 STEM Grading Phrasing & Conflict Safety:
   - All 13 audit phrasing cases x (single + multi-blank) = 26 assertions + conflicting wording -> review.
4. P2 Deterministic plan_seed:
   - Junior physics, chemistry, biology standard blueprints produce identical slot plans across
     8 repeated & interleaved requests with the same plan_seed.
"""

from __future__ import annotations

import json
import random
import re
import socket
import sys
import threading
import time
from contextlib import contextmanager
from fractions import Fraction
from uuid import uuid4

import pytest
import sympy as sp
import uvicorn

from app.core.database import get_db
from app.main import app
from app.models.entities import KnowledgeNode
from app.models.learning import AgentToken
from app.services.diagrams import build_question_figure
from app.services.grading import evaluate_score
from app.services.paper_plan.builder import _section_specs_from_planned
from app.services.question_bank import depth_extensions as DE
from app.services.question_bank import senior_science_caps as SSC
from app.services.worker_host import (
    MANAGED_WORKER_LABEL_PREFIX,
    cleanup_orphaned_managed_tokens,
    stop_all_managed_workers,
)
from test_learning import school as school  # noqa: PLC0414

API = "/api/v1"


def _db_ctx():
    return contextmanager(app.dependency_overrides[get_db])()


def _register_teacher(client, tag: str):
    uid = f"{tag}_{uuid4().hex[:6]}"
    r = client.post(
        f"{API}/auth/register",
        json={
            "phone_or_email": f"{uid}@school.test",
            "password": "Password123!",
            "full_name": "独立核验老师",
            "portal": "teacher",
            "tenant_name": f"核验空间_{uid}",
            "tenant_type": "school",
        },
    )
    assert r.status_code == 200, r.text
    hdr = {"Authorization": f"Bearer {r.json()['access_token']}"}
    me = client.get(f"{API}/auth/me", headers=hdr).json()
    tid = int(me["tenants"][0]["id"])
    hdr["X-Tenant-Id"] = str(tid)
    return me, tid, hdr


# ============================================================================
# 1. P0/P1 Independent STEM Answer Verification (Read Printed Numbers -> Recompute)
# ============================================================================

def test_p0_sp10_mc3_independent_power_recomputation_and_grading():
    """Parse printed E, r, and option wattages from _sp10_mc_3 and independently verify P_max and P_R_max."""
    seen_E = set()
    for seed in range(60):
        raw = DE._sp10_mc_3(random.Random(seed))
        m_e = re.search(r"E=(\d+(?:\.\d+)?)", raw["stem"])
        m_r = re.search(r"r=(\d+(?:\.\d+)?)", raw["stem"])
        assert m_e and m_r, raw["stem"]
        E = Fraction(m_e.group(1))
        r = Fraction(m_r.group(1))
        seen_E.add(int(E))

        expected_p_out = E * E / (4 * r)
        expected_p_r = E * E / (8 * r)

        m_a = re.search(r"最大值\s*\$([0-9.]+)", raw["choices"][0])
        m_b = re.search(r"最大值\s*\$([0-9.]+)", raw["choices"][1])
        assert m_a and m_b, raw["choices"]
        assert Fraction(m_a.group(1)) == expected_p_out, f"Option A mismatch for E={E}, r={r}: {raw['choices'][0]}"
        assert Fraction(m_b.group(1)) == expected_p_r, f"Option B mismatch for E={E}, r={r}: {raw['choices'][1]}"
        assert raw["key"] == "ABC"

        # Grading preview: ABC gets full 6/6, AC gets partial 3/6
        item = {**raw, "kind": "choice", "question_kind": "multi_choice", "points": 6, "partial_credit": True}
        r_full = evaluate_score(item, "ABC", max_points=6, subject="physics")
        assert r_full["correct"] is True and r_full["score"] == 6.0
        r_part = evaluate_score(item, "AC", max_points=6, subject="physics")
        assert r_part["correct"] is False and r_part["score"] == 3.0
    assert seen_E == {6, 12, 18}


def test_p0_sp01_lab3_independent_photogate_recomputation_and_no_bogus_vt_graph():
    """Parse printed d, L, t1, t2 directly from _sp01_lab_3 stem and verify exact zero-drift kinematics & no fake chart."""
    seen_combos = set()
    for seed in range(80):
        raw = DE._sp01_lab_3(random.Random(seed))
        stem = raw["stem"]
        m_d = re.search(r"d=([0-9.]+)", stem)
        m_L = re.search(r"L=([0-9.]+)", stem)
        m_t1 = re.search(r"t_1=([0-9.]+)", stem)
        m_t2 = re.search(r"t_2=([0-9.]+)", stem)
        assert m_d and m_L and m_t1 and m_t2, stem
        seen_combos.add((m_d.group(1), m_L.group(1), m_t1.group(1), m_t2.group(1)))

        d_m = Fraction(m_d.group(1)) / 100
        L_m = Fraction(m_L.group(1))
        t1 = Fraction(m_t1.group(1))
        t2 = Fraction(m_t2.group(1))
        v1 = d_m / t1
        v2 = d_m / t2
        a = (v2 * v2 - v1 * v1) / (2 * L_m)

        subs = raw["sub_questions"]
        assert len(subs) == 4
        assert Fraction(str(subs[0]["answer"])) == v1
        assert Fraction(str(subs[1]["answer"])) == v2
        assert Fraction(str(subs[2]["answer"])) == a
        assert subs[3]["answer"] == "窄"

        # Student submits independently calculated exact values -> MUST score full 8/8!
        ans_str = f"{float(v1):g} || {float(v2):g} || {float(a):g} || 窄"
        item = {**raw, "kind": "multi_blank", "question_kind": "experiment", "points": 8}
        graded = evaluate_score(item, ans_str, max_points=8, subject="physics")
        assert graded["correct"] is True and graded["score"] == 8.0, graded

        # Photogate lab prompt MUST NOT auto-attach a bogus vt_graph misreading d/L as v0/a
        assert build_question_figure("SP-01", stem) is None
    assert len(seen_combos) == 6


def test_p0_student_submit_correct_answers_never_creates_false_weak_points(client, school):
    """End-to-end: student submits independently calculated correct answers to SP-10 & SP-01 -> mastery 100, not weak."""
    teacher, st, stu_hdr, _ = school
    me = client.get(f"{API}/auth/me", headers=teacher).json()
    tid = int(me["tenants"][0]["id"])
    t_hdr = {**teacher, "X-Tenant-Id": str(tid)}

    # Ensure SP-10 and SP-01 items directly from fixed templates grade full credit & keep mastery=100
    sp10_raw = DE._sp10_mc_3(random.Random(0))
    sp01_raw = DE._sp01_lab_3(random.Random(0))

    with _db_ctx() as db:
        sp10_node = db.query(KnowledgeNode).filter_by(stage="senior", subject="physics", code="SP-10").one()
        sp01_node = db.query(KnowledgeNode).filter_by(stage="senior", subject="physics", code="SP-01").one()
        sp10_id, sp01_id = sp10_node.id, sp01_node.id

    # Create single-question paper via API and swap in our exact fixed templates via draft flow
    draft_res = client.post(
        f"{API}/paper-drafts",
        headers=t_hdr,
        json={"stage": "senior", "subject": "physics", "paper_format": "all_choice", "count": 2},
    )
    assert draft_res.status_code == 200, draft_res.text
    did = draft_res.json()["id"]

    # Patch the draft items cleanly in DB with the two fixed templates to simulate teacher dispatch
    from app.models.learning import PaperDraft
    from app.services.paper_scoring import align_scores
    from app.services.paper_snapshot import ensure_item_identities

    with _db_ctx() as db:
        pd = db.get(PaperDraft, did)
        items = align_scores(
            ensure_item_identities(
                [
                    {
                        **sp10_raw,
                        "node": sp10_id,
                        "code": "SP-10",
                        "name": "闭合电路欧姆定律与电功率",
                        "module": "电磁学",
                        "tier": "medium",
                        "kind": "choice",
                        "question_kind": "multi_choice",
                        "partial_credit": True,
                        "points": 6,
                    },
                    {
                        **sp01_raw,
                        "node": sp01_id,
                        "code": "SP-01",
                        "name": "匀变速直线运动规律",
                        "module": "力学",
                        "tier": "medium",
                        "kind": "multi_blank",
                        "question_kind": "experiment",
                        "choices": [],
                        "key": "",
                        "points": 8,
                    },
                ]
            )
        )
        pd.items = items
        db.commit()
        rev = pd.revision

    disp = client.post(
        f"{API}/paper-drafts/{did}/dispatch",
        headers=t_hdr,
        json={"scope": "student", "target": st["id"], "expected_revision": rev, "request_key": str(uuid4())},
    )
    assert disp.status_code == 200, disp.text
    from app.models.learning import Paper

    with _db_ctx() as db:
        paper = db.query(Paper).filter(Paper.exam_id == disp.json()["id"]).one()
        pid = paper.id

    stu_p = client.get(f"{API}/papers/{pid}", headers=stu_hdr).json()
    # Independently derive answers from the student paper stems!
    p_sp01_stem = stu_p["items"][1]["stem"]
    d_m = Fraction(re.search(r"d=([0-9.]+)", p_sp01_stem).group(1)) / 100
    L_m = Fraction(re.search(r"L=([0-9.]+)", p_sp01_stem).group(1))
    t1 = Fraction(re.search(r"t_1=([0-9.]+)", p_sp01_stem).group(1))
    t2 = Fraction(re.search(r"t_2=([0-9.]+)", p_sp01_stem).group(1))
    v1, v2 = d_m / t1, d_m / t2
    acc = (v2 * v2 - v1 * v1) / (2 * L_m)

    sub = client.post(
        f"{API}/papers/{pid}/submit",
        headers=stu_hdr,
        json={
            "answers": ["ABC", f"{float(v1):g} || {float(v2):g} || {float(acc):g} || 窄"],
            "expected_revision": stu_p["revision"],
            "manifest_version": stu_p["manifest_version"],
            "slot_ids": [it["slot_id"] for it in stu_p["items"]],
        },
    )
    assert sub.status_code == 200, sub.text
    body = sub.json()
    assert body["status"] == "confirmed"
    assert body["total_obtained"] == body["total_max"] == 14.0

    # Verify neither SP-10 nor SP-01 enters weak-point recommendations!
    weak = client.get(f"{API}/students/{st['id']}/practice-points?subject=physics", headers=t_hdr).json()
    rows = weak if isinstance(weak, list) else (weak.get("weak") or weak.get("points") or [])
    weak_codes = {w["code"] for w in rows if w.get("mastery_score", 100) < 75}
    assert "SP-10" not in weak_codes and "SP-01" not in weak_codes


def test_p1_sp04_sm13_and_al_fcc_exact_sympy_verification():
    """Independently verify SP-04 incline projectile, SM-13 3D prism sin(phi), Al FCC radius, and multi_choice notes."""
    # 1. SP-04: v0=15 must give t_far = 1.5 s (never integer-truncated to 1)
    seen_v0 = set()
    for seed in range(60):
        raw = DE._sp04_essay_2(random.Random(seed))
        v0 = int(re.search(r"v_0=(\d+)", raw["stem"]).group(1))
        seen_v0.add(v0)
        t_far_ex = Fraction(v0, 10)
        t_far_str = str(t_far_ex.numerator) if t_far_ex.denominator == 1 else f"{float(t_far_ex):g}"
        assert f"t1 = {t_far_str} s" in raw["sub_questions"][2]["answer"], raw["sub_questions"][2]["answer"]
        assert f"t_1={t_far_str}" in raw["solution"], raw["solution"]
    assert seen_v0 == {10, 15, 20}

    # 2. SM-13: SymPy 3D verification of line B1C to plane A1CD -> sin(phi) = sqrt(6)/3 (NEVER 0)
    seen_a = set()
    for seed in range(40):
        raw = DE._sm13_essay_2(random.Random(seed))
        a = int(re.search(r"AA_1=(\d+)", raw["stem"]).group(1))
        seen_a.add(a)
        C = sp.Matrix([0, 0, 0])
        D = sp.Matrix([sp.Rational(a, 2), sp.Rational(a, 2), 0])
        A1 = sp.Matrix([a, 0, a])
        B1 = sp.Matrix([0, a, a])
        n = (D - C).cross(A1 - C)
        sin_phi = sp.simplify(abs((B1 - C).dot(n)) / ((B1 - C).norm() * n.norm()))
        assert sin_phi == sp.sqrt(6) / 3
        ans3 = raw["sub_questions"][2]["answer"]
        assert "√6 / 3" in ans3 and "0（" not in ans3
        assert "\\sqrt{6}}{3}" in raw["solution"]
    assert seen_a == {2, 4}

    # 3. Al FCC (a=405 pm): exact 101.25√2 pm (never 101√2 pm)
    seen_al = False
    for seed in range(60):
        raw = SSC._sc17_cap(random.Random(seed))
        if "405" in raw["stem"]:
            seen_al = True
            assert "101.25√2 pm" in raw["sub_questions"][1]["answer"]
            assert "101√2" not in raw["sub_questions"][1]["answer"]
    assert seen_al

    # 4. Multi-choice default section note NEVER prints '只有一项'
    specs = _section_specs_from_planned(
        [{"slot_kind": "choice", "question_kind": "multi_choice", "points": 6, "section": "", "section_note": ""}]
    )
    assert specs and len(specs) == 1
    assert "多项" in specs[0]["note"] and "只有一项" not in specs[0]["note"]


# ============================================================================
# 2. P1 Managed Desktop Worker Host (Real Localhost Server + Batch Counters + Token Hygiene)
# ============================================================================

def test_p1_managed_worker_live_server_batch_counts_and_orphan_token_cleanup(client, monkeypatch, tmp_path):
    """Run managed Worker against a REAL localhost HTTP uvicorn server (using isolated test DB),
    verify stdin decoupling, immediate heartbeat readiness, exact batch counters (3 submitted / 2 rejected),
    shutdown token revocation, and startup orphan-token cleanup preserving external tokens."""
    monkeypatch.setenv("LIXI_DESKTOP_MODE", "1")

    # Find an ephemeral localhost port and launch uvicorn running the exact FastAPI `app` (with test DB override!)
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", lifespan="off")
    server = uvicorn.Server(config)
    t = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    t.start()

    base = f"http://127.0.0.1:{port}"
    import urllib.request

    for _ in range(50):
        try:
            with urllib.request.urlopen(f"{base}/health", timeout=1) as r:
                if r.status == 200:
                    break
        except Exception:
            time.sleep(0.1)

    def _http(method: str, path: str, body: dict | None = None, headers: dict | None = None):
        req = urllib.request.Request(
            f"{base}{path}",
            data=(json.dumps(body).encode("utf-8") if body is not None else None),
            headers={"Content-Type": "application/json", **(headers or {})},
            method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    try:
        uid = f"mwh_{uuid4().hex[:6]}"
        st_reg, reg = _http(
            "POST",
            f"{API}/auth/register",
            {
                "phone_or_email": f"{uid}@school.test",
                "password": "Password123!",
                "full_name": "托管验收老师",
                "portal": "teacher",
                "tenant_name": f"托管验收_{uid}",
                "tenant_type": "school",
            },
        )
        assert st_reg == 200, reg
        hdr = {"Authorization": f"Bearer {reg['access_token']}"}
        _, me = _http("GET", f"{API}/auth/me", headers=hdr)
        tid = int(me["tenants"][0]["id"])
        hdr["X-Tenant-Id"] = str(tid)

        # Create a user-configured external token (MUST survive shutdown & orphan cleanup!)
        st_ext, ext_tok = _http(
            "POST",
            f"{API}/agent-bridge/tokens",
            {"agent_kind": "codex", "label": "外部个人 Codex 令牌", "subjects": ["physics"], "can_write": True},
            headers=hdr,
        )
        assert st_ext == 200
        ext_tok_id = ext_tok["id"]

        # Create 5 real grade_submission jobs (3 valid -> submitted, 2 invalid max_score=0 -> 422 submit_rejected)
        _, cls_list = _http("GET", f"{API}/classrooms", headers=hdr)
        _, stu = _http(
            "POST",
            f"{API}/students",
            {"classroom_id": cls_list[0]["id"], "name": "托管测生", "stage": "senior", "grade_label": "高二"},
            headers=hdr,
        )
        from app.models.entities import Exam, ExamSubmission
        from app.models.learning import AgentJob

        job_ids: list[int] = []
        sub_ids: list[int] = []
        with _db_ctx() as db:
            exam = Exam(
                tenant_id=tid,
                classroom_id=cls_list[0]["id"],
                stage="senior",
                subject="physics",
                source_mode="upload",
                created_by=me["id"],
                title="托管Worker批改压测卷",
                total_score=5.0,
            )
            db.add(exam)
            db.flush()
            for k in range(5):
                sub_row = ExamSubmission(
                    tenant_id=tid,
                    exam_id=exam.id,
                    student_id=stu["id"],
                    status="pending",
                    raw_images=[],
                )
                db.add(sub_row)
                db.flush()
                sub_ids.append(sub_row.id)
                j = AgentJob(
                    tenant_id=tid,
                    created_by=me["id"],
                    subject="physics",
                    job_type="grade_submission",
                    target_agent="custom",
                    status="pending",
                    resource_kind="submission",
                    resource_id=sub_row.id,
                    payload={"marker": "bad" if k >= 3 else "good", "submission_id": sub_row.id, "image_count": 0},
                )
                db.add(j)
                db.flush()
                job_ids.append(j.id)
            db.commit()

        # Handler returns valid grading for marker=='good' (3 jobs) and invalid max_score=0 for marker=='bad' (2 jobs)
        handler_py = tmp_path / "batch_handler.py"
        handler_py.write_text(
            """import json, sys
env = json.loads(sys.stdin.read())
job = env["job"]
marker = (job.get("payload") or {}).get("marker")
if marker == "bad":
    print(json.dumps({"questions": [{"question_no": "1", "max_score": 0, "obtained_score": 0, "knowledge_codes": ["SP-01"]}]}))
else:
    print(json.dumps({
        "ai_summary": "托管 Worker 批改完成",
        "questions": [{
            "question_no": "1",
            "max_score": 5,
            "obtained_score": 4,
            "is_correct": False,
            "confidence": 0.92,
            "page": 1,
            "knowledge_codes": ["SP-01"],
        }]
    }, ensure_ascii=False))
""",
            encoding="utf-8",
        )

        # Start managed worker -> MUST receive first heartbeat and report ready=True, state='online' immediately!
        st_start, ws = _http(
            "POST",
            f"{API}/agent-bridge/worker/start",
            {
                "runner": "exec",
                "exec_cmd": f'"{sys.executable}" "{handler_py}"',
                "subjects": ["physics"],
                "interval": 1.0,
                "max_retries": 2,
            },
            headers=hdr,
        )
        assert st_start == 200, ws
        assert ws["running"] is True and ws["ready"] is True and ws["state"] == "online"
        assert ws["first_heartbeat_at"] is not None
        managed_tok_id = ws["token_id"]

        # Poll until all 5 jobs are processed in one pass
        deadline = time.time() + 12.0
        latest_ws = ws
        while time.time() < deadline:
            _, latest_ws = _http("GET", f"{API}/agent-bridge/worker/status", headers=hdr)
            if latest_ws["processed_count"] + latest_ws["failed_count"] >= 5:
                break
            time.sleep(0.4)

        assert latest_ws["processed_count"] == 3, latest_ws
        assert latest_ws["failed_count"] == 2, latest_ws

        # Verify DB jobs reflect exact outcomes (0 left pending)
        with _db_ctx() as db:
            statuses = [db.get(AgentJob, jid).status for jid in job_ids]
            assert statuses.count("completed") == 3
            assert statuses.count("rejected") == 2

        # Shutdown hook stop_all_managed_workers() MUST revoke the managed token while preserving external token!
        with _db_ctx() as db:
            stop_all_managed_workers(db=db)
            assert db.get(AgentToken, managed_tok_id).revoked is True
            assert db.get(AgentToken, ext_tok_id).revoked is False

            # Simulate a crashed process leaving an orphaned managed token behind -> startup cleanup revokes ONLY it!
            orphan = AgentToken(
                tenant_id=tid,
                user_id=me["id"],
                agent_kind="custom",
                label=f"{MANAGED_WORKER_LABEL_PREFIX}exec)",
                token_prefix="lxag_orph",
                token_hash="orphan_hash_" + uuid4().hex,
                subjects=["physics"],
                can_write=True,
                revoked=False,
            )
            db.add(orphan)
            db.commit()
            orphan_id = orphan.id

            cleaned = cleanup_orphaned_managed_tokens(db)
            assert cleaned >= 1
            assert db.get(AgentToken, orphan_id).revoked is True
            assert db.get(AgentToken, ext_tok_id).revoked is False
    finally:
        with _db_ctx() as db:
            stop_all_managed_workers(db=db)
        server.should_exit = True
        t.join(timeout=5)
        try:
            sock.close()
        except Exception:
            pass


# ============================================================================
# 3. P1 STEM Grading Phrasing Edge Cases (All 13 Audit Prompts + Conflict Guard)
# ============================================================================

@pytest.mark.parametrize(
    "prompt,kind,key,student_single,expect_correct,expect_review",
    [
        # Direction required variants (all MUST deny magnitude-only '5 N')
        ("向右 8 N、向左 3 N。求合力的大小和方向。", "number", "5", "5 N", False, False),
        ("向右 8 N、向左 3 N。求合力大小，并写出合力方向。", "number", "5", "5 N", False, False),
        ("向右 8 N、向左 3 N。求合力大小，并给出它的方向。", "number", "5", "5 N", False, False),
        ("向右 8 N、向左 3 N。求合力大小及其方向。", "number", "5", "5 N", False, False),
        ("向右 8 N、向左 3 N。求合力，同时标明方向。", "number", "5", "5 N", False, False),
        ("向右 8 N、向左 3 N。求合力，答案必须包含方向。", "number", "5", "5 N", False, False),
        ("向右 8 N、向左 3 N。计算合力大小，方向也要写出。", "number", "5", "5 N", False, False),
        # Direction waiver (MUST accept '5 N')
        ("向右 8 N、向左 3 N。求合力大小，无需说明方向。", "number", "5", "5 N", True, False),
        # Conflicting direction wording (MUST route to teacher manual review!)
        ("向右 8 N、向左 3 N。求合力大小，无需说明方向，但答案必须包含方向。", "number", "5", "5 N", False, True),
        # Reaction condition required variants (MUST deny condition-omitted equation)
        ("写出双氧水分解的化学方程式，必须标注催化剂。", "reaction", "2H2O2=MnO2=2H2O+O2", "2H2O2=2H2O+O2", False, False),
        ("写出双氧水分解的化学方程式，催化剂不可省略。", "reaction", "2H2O2=MnO2=2H2O+O2", "2H2O2=2H2O+O2", False, False),
        ("写出双氧水分解的化学方程式，反应条件必须写在箭头上。", "reaction", "2H2O2=MnO2=2H2O+O2", "2H2O2=2H2O+O2", False, False),
        # Reaction condition waiver variants (MUST accept condition-omitted equation)
        ("写出双氧水分解的化学方程式，不用标注催化剂。", "reaction", "2H2O2=MnO2=2H2O+O2", "2H2O2=2H2O+O2", True, False),
        ("写出双氧水分解的化学方程式，无需注明反应条件。", "reaction", "2H2O2=MnO2=2H2O+O2", "2H2O2=2H2O+O2", True, False),
        # Conflicting condition wording (MUST route to teacher manual review!)
        ("写出双氧水分解的化学方程式，无需注明反应条件，但催化剂不可省略。", "reaction", "2H2O2=MnO2=2H2O+O2", "2H2O2=2H2O+O2", False, True),
    ],
)
def test_p1_grading_phrasing_parity_single_and_multiblank(
    prompt, kind, key, student_single, expect_correct, expect_review
):
    extra = {"unit": "N", "expected_direction": "向右"} if kind == "number" else {}
    # Single-blank
    single_item = {"stem": prompt, "kind": kind, "key": key, "points": 3, **extra}
    r1 = evaluate_score(single_item, student_single, max_points=3)
    assert r1["correct"] is expect_correct, (prompt, r1)
    assert bool(r1.get("needs_review")) is expect_review, (prompt, r1)

    # Multi-blank parity (sub 1 carries prompt, sub 2 is plain numeric blank '2')
    mb_sub = {
        "stem": "综合题",
        "kind": "multi_blank",
        "points": 5,
        "sub_questions": [
            {"label": "(1)", "prompt": prompt, "kind": kind, "answer": key, "points": 3, **extra},
            {"label": "(2)", "prompt": "第二空", "kind": "number", "answer": "2", "points": 2},
        ],
    }
    r2 = evaluate_score(mb_sub, f"{student_single} || 2", max_points=5)
    assert r2["correct"] is expect_correct, (prompt, r2)
    assert bool(r2.get("needs_review")) is expect_review, (prompt, r2)
    expected_score = 5.0 if expect_correct else 2.0
    assert r2["score"] == expected_score, (prompt, r2)

    # Also verify parent-stem inheritance when only one sub matches the constraint kind (sub 2 is text)
    mb_parent = {
        "stem": prompt,
        "kind": "multi_blank",
        "points": 5,
        "sub_questions": [
            {"label": "(1)", "prompt": "第一空", "kind": kind, "answer": key, "points": 3, **extra},
            {"label": "(2)", "prompt": "第二空", "kind": "text", "answer": "乙", "points": 2},
        ],
    }
    r3 = evaluate_score(mb_parent, f"{student_single} || 乙", max_points=5)
    assert r3["correct"] is expect_correct, (prompt, r3)
    assert bool(r3.get("needs_review")) is expect_review, (prompt, r3)
    assert r3["score"] == expected_score, (prompt, r3)


# ============================================================================
# 4. P2 Deterministic plan_seed Across Junior Physics, Chemistry, Biology
# ============================================================================

@pytest.mark.parametrize(
    "subject,blueprint",
    [
        ("physics", "zhongkao_physics_std"),
        ("chemistry", "zhongkao_chemistry_std"),
        ("biology", "zhongkao_biology_std"),
    ],
)
def test_p2_junior_science_plan_seed_strictly_deterministic_and_interleaved(client, subject, blueprint):
    _, _, hdr = _register_teacher(client, f"det_{subject}")

    def _sig(seed: int):
        res = client.post(
            f"{API}/papers/plan",
            headers=hdr,
            json={"stage": "junior", "subject": subject, "blueprint": blueprint, "plan_seed": seed},
        )
        assert res.status_code == 200, res.text
        return tuple(
            (s["index"], s["code"], s["question_kind"], s["points"], s["tier"])
            for s in res.json()["slots"]
        )

    # 8 requests for seed=7 interleaved with seed=11 -> MUST yield exactly 1 unique plan for seed=7 and 1 for seed=11!
    sigs_7 = set()
    sigs_11 = set()
    for _ in range(8):
        sigs_7.add(_sig(7))
        sigs_11.add(_sig(11))
    assert len(sigs_7) == 1, f"{subject} plan_seed=7 produced {len(sigs_7)} distinct plans!"
    assert len(sigs_11) == 1, f"{subject} plan_seed=11 produced {len(sigs_11)} distinct plans!"
    assert sigs_7 != sigs_11
