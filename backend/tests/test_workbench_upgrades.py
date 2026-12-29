"""Regression tests for the workbench upgrades:
1. Managed desktop/local resident Worker supervisor (lifecycle, token secrecy, revocation, tenant & role isolation).
2. Whole-class student-only print ZIP (`zip_student` / `student_only=true`) strict answer exclusion.
3. Bad-formula PDF export / preview-meta returns HTTP 422 with question number (not HTTP 500) + isotope/nth-root Typst math.
4. All 32 new depth_extensions templates + offline blind evaluation harness (0 false auto-confirms, 0 false full-credits).
"""

from __future__ import annotations

import io
import random
import sys
import time
import zipfile
from contextlib import closing, contextmanager
from uuid import uuid4

import pypdfium2 as pdfium
import pytest

from app.core.database import get_db
from app.main import app
from app.models.entities import Exam, KnowledgeNode
from app.models.learning import AgentToken, Paper
from app.services.paper_scoring import align_scores, verify_scores
from app.services.paper_snapshot import ensure_item_identities, stamp_paper_manifest
from app.services.question_bank.depth_extensions import TEMPLATES as DEPTH_TEMPLATES
from app.services.typeset import _compile_exam_typst_with_source
from app.services.worker_host import stop_all_managed_workers
from test_learning import school as school  # noqa: PLC0414

API = "/api/v1"


def _db_ctx():
    return contextmanager(app.dependency_overrides[get_db])()


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    out = []
    with closing(pdfium.PdfDocument(pdf_bytes)) as doc:
        for i in range(len(doc)):
            pg = doc[i]
            try:
                tp = pg.get_textpage()
                try:
                    out.append(tp.get_text_bounded())
                finally:
                    tp.close()
            finally:
                pg.close()
    return "\n".join(out)


def _register_teacher(client, tag: str):
    uid = f"{tag}_{uuid4().hex[:6]}"
    r = client.post(
        f"{API}/auth/register",
        json={
            "phone_or_email": f"{uid}@school.test",
            "password": "Password123!",
            "full_name": "托管老师",
            "portal": "teacher",
            "tenant_name": f"空间_{uid}",
            "tenant_type": "school",
        },
    )
    assert r.status_code == 200, r.text
    hdr = {"Authorization": f"Bearer {r.json()['access_token']}"}
    me = client.get(f"{API}/auth/me", headers=hdr).json()
    tid = int(me["tenants"][0]["id"])
    hdr["X-Tenant-Id"] = str(tid)
    return me, tid, hdr


def test_managed_worker_host_lifecycle_security_and_isolation(client, school, monkeypatch, tmp_path):
    teacher, _st, stu_hdr, parent_hdr = school
    me = client.get(f"{API}/auth/me", headers=teacher).json()
    tid = int(me["tenants"][0]["id"])
    t_hdr = {**teacher, "X-Tenant-Id": str(tid)}

    # 1. Shared production server (without desktop flag) MUST refuse starting local host worker (403)
    monkeypatch.delenv("LIXI_DESKTOP_MODE", raising=False)
    monkeypatch.delenv("LIXI_ALLOW_LOCAL_WORKER", raising=False)
    from app.core import config as cfg_mod

    monkeypatch.setattr(cfg_mod.get_settings(), "APP_ENV", "production")
    st_prod = client.get(f"{API}/agent-bridge/worker/status", headers=t_hdr)
    assert st_prod.status_code == 200 and st_prod.json()["supported"] is False
    start_prod = client.post(
        f"{API}/agent-bridge/worker/start",
        headers=t_hdr,
        json={"runner": "exec", "exec_cmd": f'"{sys.executable}" -c "print(1)"'},
    )
    assert start_prod.status_code == 403

    # 2. Desktop mode enabled: students, parents, and external Agent tokens MUST still be rejected (403/401)
    monkeypatch.setenv("LIXI_DESKTOP_MODE", "1")
    tok_res = client.post(
        f"{API}/agent-bridge/tokens",
        headers=t_hdr,
        json={"agent_kind": "antigravity", "label": "外部令牌", "subjects": ["physics"], "can_write": True},
    )
    assert tok_res.status_code == 200
    ext_hdr = {"Authorization": f"Bearer {tok_res.json()['token']}"}
    assert client.post(f"{API}/agent-bridge/worker/start", headers=stu_hdr, json={"runner": "codex"}).status_code in (401, 403)
    assert client.post(f"{API}/agent-bridge/worker/start", headers=parent_hdr, json={"runner": "codex"}).status_code in (401, 403)
    assert client.post(f"{API}/agent-bridge/worker/start", headers=ext_hdr, json={"runner": "codex"}).status_code in (401, 403)

    # 3. Owner starts managed worker in desktop mode -> token passed via env ONLY, never leaked; stop revokes token!
    idle_handler = tmp_path / "noop_handler.py"
    idle_handler.write_text("import sys; print('{}')\n", encoding="utf-8")
    try:
        start_ok = client.post(
            f"{API}/agent-bridge/worker/start",
            headers=t_hdr,
            json={
                "runner": "exec",
                "exec_cmd": f'"{sys.executable}" "{idle_handler}"',
                "subjects": ["physics"],
                "interval": 2.0,
                "max_retries": 3,
            },
        )
        assert start_ok.status_code == 200, start_ok.text
        ws = start_ok.json()
        assert ws["running"] is True and ws["pid"] and ws["runner"] == "exec"
        assert ws["token_id"] is not None
        assert "lxag_" not in start_ok.text

        # Tenant isolation: another tenant sees running=False and ZERO logs from Tenant 1!
        _, _tid2, t2_hdr = _register_teacher(client, "worker_iso")
        other_ws = client.get(f"{API}/agent-bridge/worker/status", headers=t2_hdr).json()
        assert other_ws["running"] is False and other_ws["logs"] == [] and other_ws["pid"] is None

        time.sleep(0.3)
        stop_res = client.post(f"{API}/agent-bridge/worker/stop", headers=t_hdr)
        assert stop_res.status_code == 200
        assert stop_res.json()["running"] is False

        with _db_ctx() as db:
            tok_row = db.get(AgentToken, ws["token_id"])
            assert tok_row is not None and tok_row.revoked is True
    finally:
        stop_all_managed_workers()


def test_student_only_print_zip_excludes_teacher_keys_for_class_and_draft(client, school):
    teacher, st1, stu_hdr, _ = school
    me = client.get(f"{API}/auth/me", headers=teacher).json()
    tid = int(me["tenants"][0]["id"])
    t_hdr = {**teacher, "X-Tenant-Id": str(tid)}

    # Add second student in same classroom so class ZIP packs 2 distinct students
    st2 = client.post(
        f"{API}/students",
        headers=t_hdr,
        json={"name": "李华", "classroom_id": st1["classroom_id"]},
    ).json()

    created = client.post(
        f"{API}/papers",
        headers=t_hdr,
        json={"mode": "personal", "classroom_id": st1["classroom_id"], "subject": "math", "count": 4},
    )
    assert created.status_code == 200, created.text
    papers = created.json()
    assert len(papers) == 2
    p1_id = papers[0]["id"]

    # Student MUST be forbidden from downloading class print ZIP
    assert client.get(f"{API}/papers/{p1_id}/pdf/zip_student", headers=stu_hdr).status_code == 403

    # Teacher downloads student-only class print ZIP (both kind=zip_student and zip?student_only=true)
    for url in (
        f"{API}/papers/{p1_id}/pdf/zip_student?layout=a3_double&spacing=writing",
        f"{API}/papers/{p1_id}/pdf/zip?layout=a3_double&spacing=writing&student_only=true",
    ):
        res = client.get(url, headers=t_hdr)
        assert res.status_code == 200, res.text
        with zipfile.ZipFile(io.BytesIO(res.content)) as zf:
            names = zf.namelist()
            assert len([n for n in names if "-student.pdf" in n]) == 2
            assert len([n for n in names if "-sheet-" in n]) == 2
            assert not any("-key" in n for n in names), f"Teacher key leaked into student-only ZIP: {names}"
            for nm in names:
                if nm.endswith(".pdf") and "-student.pdf" in nm:
                    txt = _extract_pdf_text(zf.read(nm))
                    assert "【参考答案与解析】" not in txt and "采分点" not in txt

    # Draft student-only ZIP also strictly excludes key
    draft = client.post(
        f"{API}/paper-drafts",
        headers=t_hdr,
        json={"stage": "junior", "subject": "math", "count": 4},
    ).json()
    dz = client.get(f"{API}/paper-drafts/{draft['id']}/pdf/zip_student?layout=a4_single", headers=t_hdr)
    assert dz.status_code == 200
    with zipfile.ZipFile(io.BytesIO(dz.content)) as zf:
        dnames = zf.namelist()
        assert any("-student.pdf" in n for n in dnames) and any("-sheet-" in n for n in dnames)
        assert not any("-key" in n for n in dnames)


def test_bad_formula_returns_http_422_with_question_number_and_isotopes_compile(client, school):
    teacher, st, _stu_hdr, _ = school
    me = client.get(f"{API}/auth/me", headers=teacher).json()
    tid = int(me["tenants"][0]["id"])
    t_hdr = {**teacher, "X-Tenant-Id": str(tid)}

    # 1. Isotope & nested-brace nth-root compile cleanly in native Typst math without fallback
    pdf_ok, src_ok = _compile_exam_typst_with_source(
        "理化生特殊公式回归",
        "满分：10 分",
        [
            {
                "lines": [
                    {
                        "text": r"1. （5 分）标记 $^{15}\text{N}$ 与 $^{14}\text{N}$ 及 $^1\text{H-NMR}$，计算 $c(\text{OH}^-)=\sqrt[3]{10^{-38}/10^{-5}}=10^{-11}\text{ mol/L}$。"
                    },
                    {"spacer": True},
                ]
            }
        ],
        layout="a4_single",
    )
    assert len(pdf_ok) > 1000 and "root(3," in src_ok
    txt_ok = _extract_pdf_text(pdf_ok)
    assert "$" not in txt_ok and "\\sqrt" not in txt_ok

    # 2. Paper with unexpanded placeholder in Q2 returns HTTP 422 (NOT 500!) naming '第 2 题' and '{foo}'
    with _db_ctx() as db:
        node = db.query(KnowledgeNode).filter_by(stage="senior", subject="math").first()
        items = ensure_item_identities(
            align_scores(
                [
                    {
                        "node": node.id, "code": node.code, "name": node.name, "module": node.module,
                        "tier": "basic", "kind": "number", "points": 5, "unit": "",
                        "stem": r"计算 $\dfrac{1}{2} + \dfrac{1}{2}$。", "choices": [], "key": "1", "solution": "1",
                    },
                    {
                        "node": node.id, "code": node.code, "name": node.name, "module": node.module,
                        "tier": "basic", "kind": "number", "points": 5, "unit": "",
                        "stem": r"若不等式解集写作 $x>{foo}$，求参数。", "choices": [], "key": "2", "solution": "2",
                    },
                ]
            )
        )
        exam = Exam(
            tenant_id=tid, classroom_id=st["classroom_id"], stage="senior", subject="math",
            source_mode="single", created_by=me["id"], title="坏公式422定位卷", total_score=10,
        )
        p = Paper(student_id=st["id"], exam=exam, items=items, token="bf" + uuid4().hex[:18])
        stamp_paper_manifest(p)
        db.add(p)
        db.commit()
        pid = p.id

    r_meta = client.get(f"{API}/papers/{pid}/preview-meta?kind=student&layout=a4_single", headers=t_hdr)
    assert r_meta.status_code == 422
    assert "第 2 题" in r_meta.json()["detail"] and "{foo}" in r_meta.json()["detail"]

    r_pdf = client.get(f"{API}/papers/{pid}/pdf/student?layout=a4_single", headers=t_hdr)
    assert r_pdf.status_code == 422
    assert "第 2 题" in r_pdf.json()["detail"] and "{foo}" in r_pdf.json()["detail"]


def test_all_32_depth_extension_templates_and_blind_eval_harness():
    assert len(DEPTH_TEMPLATES) == 32
    for code, tier, _book, _p, style, _unit, fn in DEPTH_TEMPLATES:
        for seed in (11, 37, 73):
            raw = fn(random.Random(seed))
            assert raw.get("stem") and raw.get("solution"), (code, style, seed)
            subs = raw.get("sub_questions") or []
            if style == "essay_multi_part":
                assert len(subs) == 3, (code, len(subs))
            elif style == "experiment":
                assert len(subs) >= 4, (code, len(subs))
            elif style == "multi_choice":
                assert len(set(raw.get("choices") or [])) == 4, (code, raw.get("choices"))
                assert len(str(raw.get("key") or "")) >= 2
            item = {
                **raw,
                "code": code,
                "node": 1,
                "tier": tier,
                "question_kind": style,
                "kind": "choice" if style == "multi_choice" else ("multi_blank" if style == "experiment" else "manual"),
                "points": sum(int(s["points"]) for s in subs) if subs else 6,
            }
            verify_scores(align_scores([item]))

    # Run built-in offline blind benchmark harness end-to-end
    from scripts.blind_eval_harness import run_builtin_benchmark

    bench = run_builtin_benchmark()
    assert bench["ok"] is True, bench
    assert bench["omr_stress"]["false_auto_confirms"] == 0
    assert bench["stem_grading_blind"]["false_full_credits"] == 0
    assert bench["stem_grading_blind"]["accuracy"] == 1.0
