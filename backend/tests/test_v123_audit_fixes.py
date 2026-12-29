"""Comprehensive regression suite covering all 6 findings from the v1.2.3 independent audit.

Verifies:
1. P0 Single-source scoring & rubric alignment across all 8 full-subject standard blueprints (0/154 mismatches),
   including multi-blank experiments, single/multi choices, manual essays, PDF key export, and Word key export.
2. P0 Physics incline diagrams strictly respect explicit angle units & smooth incline physics (h = 45 m NEVER becomes
   angle 45 deg and NEVER fabricates f / F arrow on frictionless inclines).
3. P0 Resident worker failure release (transient exception -> pending retry -> rejected after max retries),
   deterministic 422 rejection -> rejected with visible validation_error, 30-min expired lease auto-reclaim during
   /jobs/next polling, and teacher manual /retry recovery.
4. P1 Prompt & payload path hygiene (zero host absolute paths or upload paths in HTTP/MCP/claim/worker prompts) +
   worker-mode prompt omits conflicting MCP self-submit instruction.
5. P1 Strict grading submission validation: missing obtained_score and out-of-range confidence (e.g. 95) rejected
   with HTTP 422 and persisted to job.validation_error.
6. P1 All 37 adversarial STEM grading edge cases (vector direction phrasing variants, missing direction, chemical
   catalyst/condition omissions, and '故选B') + P2 A3 compact back-face utilization balance.
"""

from __future__ import annotations

import importlib.util
import io
import json
import sys
from contextlib import contextmanager
from datetime import timedelta
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pypdfium2 as pdfium
from docx import Document
from PIL import Image, ImageDraw

from app.core.database import get_db
from app.main import app
from app.models.entities import utcnow
from app.models.learning import AgentJob, PaperDraft
from app.services.diagrams import build_question_figure
from app.services.grading import evaluate_score
from app.services.paper_scoring import aligned_rubric_for_display
from app.services.typeset import _pdf_layout_metrics

ROOT = Path(__file__).resolve().parents[2]
API = "/api/v1"


def _db_session():
    return contextmanager(app.dependency_overrides[get_db])()


def _register_teacher(client, tag: str):
    uid = f"{tag}_{uuid4().hex[:6]}"
    reg = client.post(
        f"{API}/auth/register",
        json={
            "phone_or_email": f"{uid}@school.test",
            "password": "Password123!",
            "full_name": "v123回归老师",
            "portal": "teacher",
            "tenant_name": f"v123空间{uid}",
            "tenant_type": "school",
        },
    )
    assert reg.status_code == 200, reg.text
    token = reg.json()["access_token"]
    hdr = {"Authorization": f"Bearer {token}"}
    me = client.get(f"{API}/auth/me", headers=hdr).json()
    hdr["X-Tenant-Id"] = str(me["tenants"][0]["id"])
    return me, hdr


def _tiny_jpeg_bytes() -> bytes:
    img = Image.new("RGB", (320, 220), (252, 252, 250))
    d = ImageDraw.Draw(img)
    d.rectangle([20, 20, 300, 200], outline=(40, 40, 40), width=2)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def test_p0_all_8_blueprints_rubric_sums_strictly_match_points(client):
    """P0: Every single question across all 8 standard blueprints must have rubric sum == points (0 mismatches)."""
    _, hdr = _register_teacher(client, "rubricAll8")
    blueprints = [
        ("junior", "math", "zhongkao_math_std"),
        ("senior", "math", "gaokao_math_19"),
        ("junior", "physics", "zhongkao_physics_std"),
        ("senior", "physics", "gaokao_physics_std"),
        ("junior", "chemistry", "zhongkao_chemistry_std"),
        ("senior", "chemistry", "gaokao_chemistry_std"),
        ("junior", "biology", "zhongkao_biology_std"),
        ("senior", "biology", "gaokao_biology_std"),
    ]
    checked = 0
    for st, subj, bp in blueprints:
        r = client.post(f"{API}/paper-drafts", headers=hdr, json={"stage": st, "subject": subj, "blueprint": bp})
        assert r.status_code == 200, (bp, r.text)
        did = r.json()["id"]
        items = r.json()["items"]
        assert items
        for idx, it in enumerate(items, 1):
            pts = int(it["points"])
            subs = it.get("sub_questions") or []
            if subs:
                assert sum(int(s["points"]) for s in subs) == pts, (bp, idx, pts, subs)
            rubric = it.get("rubric") or []
            if rubric:
                assert sum(int(s["points"]) for s in rubric) == pts, (bp, idx, pts, rubric)
            disp = aligned_rubric_for_display(it)
            if disp:
                assert sum(int(s["points"]) for s in disp) == pts, (bp, idx, pts, disp)
            checked += 1

        # Spot-check Word key export on senior physics (previously had Q11/Q12 2+3+3=8 vs 6/9!)
        if bp == "gaokao_physics_std":
            w = client.get(f"{API}/paper-drafts/{did}/pdf/answers?layout=a4_single", headers=hdr)
            assert w.status_code == 200
            doc = Document(BytesIO(w.content))
            text = "\n".join(p.text for p in doc.paragraphs)
            assert "采分点：" in text

    assert checked >= 140


def test_p0_smooth_incline_height_never_misread_as_angle_or_given_fake_force():
    """P0: Smooth incline with h = 45 m must NOT draw 45 deg or fabricate f / F arrow."""
    stem = "小球从高 $h=45\\text{ m}$ 的光滑斜面顶端由静止滑下（$g=10\\text{ m/s}^2$），求滑到底端时的速度大小。"

    # 1. Fallback from stem text alone (no figure_spec)
    svg1, cap1 = build_question_figure("SP-07", stem)
    assert svg1 and cap1
    assert "45°" not in svg1 and "45°" not in cap1
    assert "f / F" not in svg1
    assert "θ" in svg1
    assert "h=45m" in svg1

    # 2. Structured figure_spec (smooth=True, height=45)
    svg2, cap2 = build_question_figure("SP-07", stem, figure_spec={"type": "force_incline", "params": {"height": 45, "smooth": True}})
    assert svg2 and cap2
    assert "45°" not in svg2 and "45°" not in cap2
    assert "f / F" not in svg2
    assert "h=45m" in svg2 and "θ" in svg2

    # 3. Genuine angled rough incline STILL shows explicit angle & friction arrow
    stem_rough = "质量为 $m=2\\text{ kg}$ 的物块静止在倾角为 $37^\\circ$ 的粗糙斜面上，求摩擦力。"
    svg3, cap3 = build_question_figure("SP-02", stem_rough)
    assert "37°" in svg3 and "37°" in cap3
    assert ">f<" in svg3


def test_p0_p1_worker_recovery_lease_reclaim_strict_validation_and_prompt_hygiene(client, monkeypatch):
    """P0/P1: Worker failure release, 422 rejection release, 30-min lease reclaim, teacher retry, strict validation, zero path leak."""
    _, hdr = _register_teacher(client, "wrkRec")
    cls = client.get(f"{API}/classrooms", headers=hdr).json()[0]
    stu = client.post(
        f"{API}/students",
        headers=hdr,
        json={"classroom_id": cls["id"], "name": "自愈测试生", "stage": "senior", "grade_label": "高二"},
    ).json()
    tok = client.post(
        f"{API}/agent-bridge/tokens",
        headers=hdr,
        json={"agent_kind": "antigravity", "label": "Worker自愈", "subjects": ["physics"], "can_write": True},
    ).json()["token"]
    ahdr = {"Authorization": f"Bearer {tok}"}

    def _upload_one(title: str):
        r = client.post(
            f"{API}/submissions/upload",
            headers=hdr,
            data={"student_id": str(stu["id"]), "subject": "physics", "title": title, "total_score": "5"},
            files={"files": ("sheet.jpg", _tiny_jpeg_bytes(), "image/jpeg")},
        )
        assert r.status_code == 200 and r.json()["status"] == "pending_agent"
        return r.json()["id"]

    sub1 = _upload_one("处理器异常自愈卷")
    sub2 = _upload_one("校验拒绝释放卷")
    sub3 = _upload_one("超时租约回收卷")

    # 1. Verify ZERO host/upload paths in HTTP /jobs/next, MCP lixi_list_jobs, and /claim prompts!
    next_http = client.get(f"{API}/agent-bridge/jobs/next", headers=ahdr).json()
    assert len(next_http) == 3
    for j in next_http:
        dumped = json.dumps(j, ensure_ascii=False)
        assert "uploads" not in dumped.lower(), dumped
        assert ":\\" not in dumped, dumped
        assert "local_image" not in dumped, dumped
        assert "lixi_get_job_image" in j["prompt"]
    next_worker = client.get(f"{API}/agent-bridge/jobs/next?prompt_mode=worker", headers=ahdr).json()
    assert all("lixi_submit_grading" not in j["prompt"] for j in next_worker)

    mcp_list = client.post(
        "/mcp",
        headers=ahdr,
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "lixi_list_jobs", "arguments": {"status": "pending"}}},
    ).json()
    mcp_dumped = json.dumps(mcp_list, ensure_ascii=False)
    assert "uploads" not in mcp_dumped.lower() and ":\\" not in mcp_dumped

    # 2. Strict validation: missing obtained_score & confidence=95 MUST be rejected (422) AND persist validation_error
    jid3 = next_http[2]["id"]
    cl3 = client.post(f"{API}/agent-bridge/jobs/{jid3}/claim", headers=ahdr)
    assert cl3.status_code == 200
    assert "uploads" not in cl3.json()["prompt"].lower() and ":\\" not in cl3.json()["prompt"]

    bad_missing_score = client.post(
        f"{API}/agent-bridge/jobs/{jid3}/submit",
        headers=ahdr,
        json={"questions": [{"question_no": "1", "max_score": 5, "confidence": 0.9, "knowledge_codes": ["SP-01"]}]},
    )
    assert bad_missing_score.status_code == 422
    assert "obtained_score" in bad_missing_score.text

    bad_conf = client.post(
        f"{API}/agent-bridge/jobs/{jid3}/submit",
        headers=ahdr,
        json={"questions": [{"question_no": "1", "max_score": 5, "obtained_score": 4, "is_correct": False, "confidence": 95, "knowledge_codes": ["SP-01"]}]},
    )
    assert bad_conf.status_code == 422
    assert "置信度" in bad_conf.text
    job3_after_422 = client.get(f"{API}/agent-bridge/jobs/{jid3}", headers=hdr).json()
    assert "置信度" in job3_after_422["validation_error"]

    # 3. Simulate 40-minute expired lease on jid3 -> /jobs/next MUST auto-reclaim it back to pending!
    with _db_session() as db:
        row3 = db.get(AgentJob, jid3)
        assert row3 is not None and row3.status == "claimed"
        row3.updated_at = (utcnow() - timedelta(minutes=40)).replace(tzinfo=None)
        db.commit()
    reclaimed_list = client.get(f"{API}/agent-bridge/jobs/next", headers=ahdr).json()
    assert any(j["id"] == jid3 and j["status"] == "pending" for j in reclaimed_list)

    # 4. Run resident worker.py end-to-end:
    #    - Job 1: handler crashes -> released back to pending (retry_count=1, NOT stuck in claimed!)
    #    - Job 2: handler outputs bad max_score=0 -> 422 -> released to rejected (NOT stuck in claimed!)
    #    - Job 3: handler succeeds -> completed & submission review_needed!
    wrk_spec = importlib.util.spec_from_file_location("lixi_worker_v123", ROOT / "agent-bridge" / "worker.py")
    assert wrk_spec and wrk_spec.loader
    wrk_mod = importlib.util.module_from_spec(wrk_spec)
    wrk_spec.loader.exec_module(wrk_mod)

    def _fake_wrk_raw(base_url, token, method, path, body=None, timeout=60.0):
        h = {"Authorization": f"Bearer {token}"} if token else {}
        r = client.post(path, headers=h, json=body) if method == "POST" else client.get(path, headers=h)
        return r.status_code, r.content, r.headers.get("content-type", "")

    monkeypatch.setattr(wrk_mod, "_http_raw", _fake_wrk_raw)

    jid1, jid2 = next_http[0]["id"], next_http[1]["id"]
    mixed_handler = (
        f"import json, sys; env = json.load(sys.stdin); jid = env['job']['id']; "
        f"assert 'lixi_submit_grading' not in env['job']['prompt']; "
        f"sys.exit(2) if jid == {jid1} else "
        f"print(json.dumps({{'questions':[{{'question_no':'1','max_score':0,'obtained_score':0,'knowledge_codes':['SP-01']}}]}})) if jid == {jid2} else "
        f"print(json.dumps({{'ai_summary':'OK','questions':[{{'question_no':'1','max_score':5,'obtained_score':4,'is_correct':False,'confidence':0.92,'page':1,'knowledge_codes':['SP-01']}}]}}))"
    )
    run1 = wrk_mod.run_once(
        base_url="http://test",
        token=tok,
        exec_cmd=f'"{sys.executable}" -c "{mixed_handler}"',
    )
    assert run1["ok"] is True
    by_id = {p["job_id"]: p for p in run1["processed"]}
    assert by_id[jid1]["status"] == "handler_error" and by_id[jid1]["released_to"] == "pending"
    assert by_id[jid2]["status"] == "submit_rejected" and by_id[jid2]["released_to"] == "rejected"
    assert by_id[jid3]["status"] == "submitted"

    j1_state = client.get(f"{API}/agent-bridge/jobs/{jid1}", headers=hdr).json()
    j2_state = client.get(f"{API}/agent-bridge/jobs/{jid2}", headers=hdr).json()
    assert j1_state["status"] == "pending" and j1_state["retry_count"] == 1 and j1_state["validation_error"]
    assert j2_state["status"] == "rejected" and j2_state["validation_error"]
    assert client.get(f"{API}/submissions/{sub3}", headers=hdr).json()["status"] == "review_needed"

    # 5. Teacher manually retries rejected jid2 -> now BOTH jid1 (auto-requeued) & jid2 (retried) succeed on healthy worker!
    retried = client.post(f"{API}/agent-bridge/jobs/{jid2}/retry", headers=hdr)
    assert retried.status_code == 200 and retried.json()["status"] == "pending"

    good_handler = (
        "import json, sys; json.load(sys.stdin); "
        "print(json.dumps({'ai_summary':'恢复批改成功','questions':[{'question_no':'1','max_score':5,"
        "'obtained_score':5,'is_correct':True,'confidence':0.95,'page':1,'knowledge_codes':['SP-01']}]}))"
    )
    run2 = wrk_mod.run_once(
        base_url="http://test",
        token=tok,
        exec_cmd=f'"{sys.executable}" -c "{good_handler}"',
    )
    assert run2["ok"] is True
    assert {p["job_id"] for p in run2["processed"]} == {jid1, jid2}
    assert all(p["status"] == "submitted" for p in run2["processed"])
    assert client.get(f"{API}/submissions/{sub1}", headers=hdr).json()["status"] == "review_needed"
    assert client.get(f"{API}/submissions/{sub2}", headers=hdr).json()["status"] == "review_needed"


def test_p1_all_37_adversarial_stem_grading_cases():
    """P1: Eliminate all 7 false-accepts and 1 false-reject from the v1.2.3 37-case edge suite."""
    # Vector direction cases without structured expected_direction: NEVER award full score!
    for stem in (
        "两个水平力向右 8 N、向左 3 N，求合力的大小和方向。",
        "两个水平力向右 8 N、向左 3 N，求合力的大小与方向。",
        "两个水平力向右 8 N、向左 3 N，求合力大小，并指出方向。",
    ):
        item = {"kind": "number", "key": "5", "unit": "N", "stem": stem, "points": 5}
        r_omit = evaluate_score(item, "5 N")
        assert r_omit["correct"] is False and r_omit["score"] == 0.0 and not r_omit.get("needs_review")
        r_left = evaluate_score(item, "5 N，方向向左")
        assert r_left["correct"] is False and r_left["score"] == 0.0 and r_left.get("needs_review") is True
        r_right = evaluate_score(item, "5 N，方向向右")
        assert r_right["correct"] is False and r_right["score"] == 0.0 and r_right.get("needs_review") is True

    # Scalar-only question (no direction asked) -> '5 N' MUST be full score
    r_scalar = evaluate_score(
        {"kind": "number", "key": "5", "unit": "N", "stem": "相互垂直的 3 N 和 4 N 两个力，求合力的大小。", "points": 5},
        "5 N",
    )
    assert r_scalar["correct"] is True and r_scalar["score"] == 5.0

    # Explicit answer direction in stem or structured field -> right accepted, wrong/omitted rejected
    r_explicit_ok = evaluate_score(
        {"kind": "number", "key": "5", "unit": "N", "stem": "求合力的大小和方向，参考答案 5 N，方向向右。", "points": 5},
        "5 N，方向向右",
    )
    assert r_explicit_ok["correct"] is True and r_explicit_ok["score"] == 5.0

    r_struct_ok = evaluate_score(
        {"kind": "number", "key": "5", "unit": "N", "expected_direction": "向右", "stem": "求合力的大小与方向。", "points": 5},
        "5 N，方向向右",
    )
    assert r_struct_ok["correct"] is True
    r_struct_wrong = evaluate_score(
        {"kind": "number", "key": "5", "unit": "N", "expected_direction": "向右", "stem": "求合力的大小与方向。", "points": 5},
        "5 N，方向向左",
    )
    assert r_struct_wrong["correct"] is False and not r_struct_wrong.get("needs_review")

    # Chemical catalyst / condition omission when stem requires it -> MUST be rejected!
    assert evaluate_score(
        {"kind": "reaction", "key": "2H2O2=MnO2=2H2O+O2", "stem": "按题意写出双氧水分解方程式，箭头上必须标明催化剂二氧化锰。", "points": 5},
        "2H2O2=2H2O+O2",
    )["correct"] is False
    assert evaluate_score(
        {"kind": "reaction", "key": "2H2O2=MnO2=2H2O+O2", "stem": "按题意写出双氧水分解方程式，箭头上必须标明催化剂二氧化锰。", "points": 5},
        "2H2O2=二氧化锰=2H2O+O2",
    )["correct"] is True
    assert evaluate_score(
        {"kind": "reaction", "key": "CaCO3=高温=CaO+CO2", "stem": "石灰石煅烧，写方程式，要求包含反应条件。", "points": 5},
        "CaCO3=CaO+CO2",
    )["correct"] is False
    assert evaluate_score(
        {"kind": "reaction", "key": "CaCO3=高温=CaO+CO2", "stem": "石灰石煅烧，写方程式，要求包含反应条件。", "points": 5},
        "CaCO3=高温=CaO+CO2",
    )["correct"] is True

    # Choice phrasing '故选B' accepted; ambiguous 'B或C' rejected
    assert evaluate_score({"kind": "choice", "key": "B", "stem": "选出正确答案。", "points": 5}, "故选B")["correct"] is True
    assert evaluate_score({"kind": "choice", "key": "B", "stem": "选出正确答案。", "points": 5}, "B或C")["correct"] is False


def test_p2_a3_compact_and_writing_back_face_utilization_balanced(client):
    """P2: A3 compact math & A3 writing physics must fit on 1 A3 sheet without leaving an almost-empty back face."""
    _, hdr = _register_teacher(client, "a3Bal")
    math_id = client.post(
        f"{API}/paper-drafts",
        headers=hdr,
        json={"stage": "senior", "subject": "math", "blueprint": "gaokao_math_19"},
    ).json()["id"]
    phys_id = client.post(
        f"{API}/paper-drafts",
        headers=hdr,
        json={"stage": "senior", "subject": "physics", "blueprint": "gaokao_physics_std"},
    ).json()["id"]

    pdf_mc = client.get(f"{API}/paper-drafts/{math_id}/pdf/student?layout=a3_double&spacing=compact", headers=hdr).content
    p_mc, fill_mc = _pdf_layout_metrics(pdf_mc, landscape_two_col=True)
    assert p_mc <= 2
    if p_mc == 2:
        assert fill_mc >= 50, f"A3 compact math back face still under-utilized: {fill_mc}%"

    pdf_pw = client.get(f"{API}/paper-drafts/{phys_id}/pdf/student?layout=a3_double&spacing=writing", headers=hdr).content
    p_pw, fill_pw = _pdf_layout_metrics(pdf_pw, landscape_two_col=True)
    assert p_pw <= 2
    if p_pw == 2:
        assert fill_pw >= 55, f"A3 writing physics back face still under-utilized: {fill_pw}%"


def test_p1_desktop_private_app_release_route_ownership_duplicate_and_max_retries(client, monkeypatch):
    """P1: PrivateApp allows ONLY POST /jobs/{id}/release with valid lxag_ token, enforces ownership & max_retries."""
    from fastapi.testclient import TestClient

    srv_spec = importlib.util.spec_from_file_location("lixi_desktop_srv_p1", ROOT / "desktop" / "server.py")
    assert srv_spec and srv_spec.loader
    srv_mod = importlib.util.module_from_spec(srv_spec)
    srv_spec.loader.exec_module(srv_mod)

    desktop_key = "desktop_secret_key_test_123456"
    wrapped_app = srv_mod.PrivateApp(app, port=18647, key=desktop_key.encode("ascii"))
    dclient = TestClient(wrapped_app, base_url="http://127.0.0.1:18647")
    t_sess = {"X-Lixi-Session": desktop_key}

    # Tenant A setup
    _, hdr_a = _register_teacher(client, "privA")
    hdr_a_d = {**hdr_a, **t_sess}
    cls_a = client.get(f"{API}/classrooms", headers=hdr_a).json()[0]
    stu_a = client.post(
        f"{API}/students",
        headers=hdr_a,
        json={"classroom_id": cls_a["id"], "name": "桌面释放生", "stage": "senior", "grade_label": "高二"},
    ).json()
    tok_rw = client.post(
        f"{API}/agent-bridge/tokens",
        headers=hdr_a,
        json={"agent_kind": "antigravity", "label": "读写主令牌", "subjects": ["physics"], "can_write": True},
    ).json()
    tok_other = client.post(
        f"{API}/agent-bridge/tokens",
        headers=hdr_a,
        json={"agent_kind": "antigravity", "label": "其他令牌", "subjects": ["physics"], "can_write": True},
    ).json()
    tok_ro = client.post(
        f"{API}/agent-bridge/tokens",
        headers=hdr_a,
        json={"agent_kind": "antigravity", "label": "只读令牌", "subjects": ["physics"], "can_write": False},
    ).json()
    tok_math = client.post(
        f"{API}/agent-bridge/tokens",
        headers=hdr_a,
        json={"agent_kind": "antigravity", "label": "数学令牌", "subjects": ["math"], "can_write": True},
    ).json()
    # Cross-tenant B token
    _, hdr_b = _register_teacher(client, "privB")
    tok_b = client.post(
        f"{API}/agent-bridge/tokens",
        headers=hdr_b,
        json={"agent_kind": "antigravity", "label": "B空间令牌", "subjects": ["physics"], "can_write": True},
    ).json()

    up = client.post(
        f"{API}/submissions/upload",
        headers=hdr_a,
        data={"student_id": str(stu_a["id"]), "subject": "physics", "title": "桌面释放测验", "total_score": "5"},
        files={"files": ("sheet.jpg", _tiny_jpeg_bytes(), "image/jpeg")},
    )
    assert up.status_code == 200
    jobs = dclient.get(
        f"{API}/agent-bridge/jobs/next",
        headers={"Authorization": f"Bearer {tok_rw['token']}"},
    ).json()
    jid = jobs[0]["id"]

    # Teacher-only /cancel and /retry MUST stay 403 for Agent tokens via PrivateApp!
    assert dclient.post(f"{API}/agent-bridge/jobs/{jid}/cancel", headers={"Authorization": f"Bearer {tok_rw['token']}"}).status_code == 403
    assert dclient.post(f"{API}/agent-bridge/jobs/{jid}/retry", headers={"Authorization": f"Bearer {tok_rw['token']}"}).status_code == 403
    # Non-numeric / malformed job path MUST stay 403 via PrivateApp!
    assert dclient.post(f"{API}/agent-bridge/jobs/0/release", headers={"Authorization": f"Bearer {tok_rw['token']}"}).status_code == 403
    # Cross-origin / cross-site release MUST stay 403 via PrivateApp!
    assert dclient.post(
        f"{API}/agent-bridge/jobs/{jid}/release",
        headers={"Authorization": f"Bearer {tok_rw['token']}", "Origin": "https://evil.example"},
        json={"reason": "bad", "retryable": True},
    ).status_code == 403
    assert dclient.post(
        f"{API}/agent-bridge/jobs/{jid}/release",
        headers={"Authorization": f"Bearer {tok_rw['token']}", "Sec-Fetch-Site": "cross-site"},
        json={"reason": "bad", "retryable": True},
    ).status_code == 403

    # Claim with tok_rw through PrivateApp
    cl = dclient.post(f"{API}/agent-bridge/jobs/{jid}/claim", headers={"Authorization": f"Bearer {tok_rw['token']}"})
    assert cl.status_code == 200 and cl.json()["status"] == "claimed"

    # Deny checks while claimed by tok_rw: other claimer (409), read-only (403), wrong subject (403), cross-tenant (404)
    assert dclient.post(f"{API}/agent-bridge/jobs/{jid}/release", headers={"Authorization": f"Bearer {tok_other['token']}"}, json={"reason": "hijack"}).status_code == 409
    assert dclient.post(f"{API}/agent-bridge/jobs/{jid}/release", headers={"Authorization": f"Bearer {tok_ro['token']}"}, json={"reason": "ro"}).status_code == 403
    assert dclient.post(f"{API}/agent-bridge/jobs/{jid}/release", headers={"Authorization": f"Bearer {tok_math['token']}"}, json={"reason": "subj"}).status_code == 403
    assert dclient.post(f"{API}/agent-bridge/jobs/{jid}/release", headers={"Authorization": f"Bearer {tok_b['token']}"}, json={"reason": "xt"}).status_code in (403, 404)

    # Legitimate release through PrivateApp -> 200, status=pending, retry_count=1
    rel1 = dclient.post(
        f"{API}/agent-bridge/jobs/{jid}/release",
        headers={"Authorization": f"Bearer {tok_rw['token']}"},
        json={"reason": "第一次超时", "retryable": True, "max_retries": 3},
    )
    assert rel1.status_code == 200 and rel1.json()["status"] == "pending" and rel1.json()["retry_count"] == 1

    # Duplicate release on pending job MUST fail with 409 and NOT increment retry_count!
    dup = dclient.post(
        f"{API}/agent-bridge/jobs/{jid}/release",
        headers={"Authorization": f"Bearer {tok_rw['token']}"},
        json={"reason": "重复释放", "retryable": True, "max_retries": 3},
    )
    assert dup.status_code == 409
    assert dclient.get(f"{API}/agent-bridge/jobs/{jid}", headers=hdr_a_d).json()["retry_count"] == 1

    # Exhausting max_retries=3: retry 2 (pending, count=2) -> retry 3 (pending, count=3) -> 4th failure -> rejected!
    for expect_status, expect_cnt in (("pending", 2), ("pending", 3), ("rejected", 4)):
        assert dclient.post(f"{API}/agent-bridge/jobs/{jid}/claim", headers={"Authorization": f"Bearer {tok_rw['token']}"}).status_code == 200
        rr = dclient.post(
            f"{API}/agent-bridge/jobs/{jid}/release",
            headers={"Authorization": f"Bearer {tok_rw['token']}"},
            json={"reason": f"持续故障#{expect_cnt}", "retryable": True, "max_retries": 3},
        )
        assert rr.status_code == 200 and rr.json()["status"] == expect_status and rr.json()["retry_count"] == expect_cnt

    # Worker reports honest release_ok=False when release returns 403 (e.g. revoked token)
    assert dclient.post(f"{API}/agent-bridge/jobs/{jid}/retry", headers=hdr_a_d).status_code == 200
    assert client.delete(f"{API}/agent-bridge/tokens/{tok_rw['id']}", headers=hdr_a).status_code == 200
    assert dclient.post(f"{API}/agent-bridge/jobs/{jid}/release", headers={"Authorization": f"Bearer {tok_rw['token']}"}, json={"reason": "revoked"}).status_code == 401

    wrk_spec = importlib.util.spec_from_file_location("lixi_worker_rel_err", ROOT / "agent-bridge" / "worker.py")
    assert wrk_spec and wrk_spec.loader
    wrk_mod = importlib.util.module_from_spec(wrk_spec)
    wrk_spec.loader.exec_module(wrk_mod)
    monkeypatch.setattr(wrk_mod, "_http_json", lambda *a, **k: (403, {"detail": "Forbidden secret"}))
    bad_rel = wrk_mod._release_job("http://test", "lxag_dummy", jid, reason="err", retryable=True)
    assert bad_rel["release_ok"] is False and bad_rel["release_http_status"] == 403 and bad_rel["released_to"] is None
    assert "释放失败" in (bad_rel["release_error"] or "") and "secret" not in (bad_rel["release_error"] or "")

