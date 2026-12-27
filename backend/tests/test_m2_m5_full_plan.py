"""End-to-end regression tests for M2 (remaining 20 Pilot-24 + 4 JM essays),
M3 (transfer/consolidation/hint/appeal/retest evidence + personal locked slots),
M4 (frozen manifest_version, same-question class stats, OMR version mismatch guard, real PDF/DOCX/XLSX export checks),
and M5 (content manifest, idempotent old-DB schema migration)."""

from __future__ import annotations

import io
import itertools
import json
import random
from contextlib import closing
from pathlib import Path
from uuid import uuid4

import pypdfium2 as pdfium
from docx import Document
from openpyxl import load_workbook
from sqlalchemy import create_engine, inspect, text

from app.core.database import Base, ensure_schema_migrations, get_db
from app.main import app
from app.models.entities import ExamSubmission, QuestionRecord
from app.models.learning import Paper
from app.services import omr
from app.services.grading import evaluate_score
from app.services.question_bank import junior_math_essays, pilot24_extensions
from app.services.question_catalog import family_id_of
from app.services.variants import _scale_sub_questions

API = "/api/v1"


def _setup_school(client, tag: str, *, stage: str = "senior"):
    uid = f"{tag}_{uuid4().hex[:6]}"
    reg = client.post(
        API + "/auth/register",
        json={
            "phone_or_email": f"{uid}@school.test",
            "password": "Password123!",
            "full_name": f"教研{tag}",
            "portal": "teacher",
            "tenant_name": f"验收校{uid}",
            "tenant_type": "school",
        },
    )
    assert reg.status_code == 200, reg.text
    t_hdr = {"Authorization": "Bearer " + reg.json()["access_token"]}
    cid = client.get(API + "/classrooms", headers=t_hdr).json()[0]["id"]
    stu = client.post(
        API + "/students",
        headers=t_hdr,
        json={
            "classroom_id": cid,
            "name": f"甲同学{tag}",
            "grade_label": "高二" if stage == "senior" else "初三",
            "stage": stage,
        },
    ).json()
    client.put(API + f"/students/{stu['id']}/pin", headers=t_hdr, json={"pin": "123456"})
    stu_tok = client.post(API + "/auth/study", json={"sid": stu["sid"], "pin": "123456"}).json()["access_token"]
    s_hdr = {"Authorization": "Bearer " + stu_tok, "X-Portal": "student"}
    return t_hdr, s_hdr, cid, stu


def test_m2_all_20_pilot24_extensions_and_4_junior_math_essays_quality():
    # 1) All 20 remaining Pilot-24 templates
    assert len(pilot24_extensions.TEMPLATES) == 20
    for code, tier, book, p_est, style, unit, fn in pilot24_extensions.TEMPLATES:
        sample = fn(random.Random(42))
        assert sample["stem"].strip() and sample["solution"].strip()
        if style == "multi_choice":
            assert sample["question_kind"] == "multi_choice"
            assert len(sample["choices"]) == 4 and len(set(sample["choices"])) == 4
            key = sample["key"]
            assert 2 <= len(key) <= 3
            subj = "physics" if code.startswith("SP-") else "math"
            graded_item = dict(sample, points=6, kind="choice")
            kset = set(key)
            # Exhaustive 16-subset grading enumeration
            for r_len in range(5):
                for combo in itertools.combinations("ABCD", r_len):
                    res = evaluate_score(graded_item, "".join(combo), max_points=6, subject=subj)
                    cset = set(combo)
                    if cset == kset:
                        assert res["score"] == 6.0 and res["correct"] is True
                    elif cset and cset < kset:
                        assert 0 < res["score"] < 6.0 and res["correct"] is False
                    else:
                        assert res["score"] == 0.0 and res["correct"] is False
        elif style == "experiment":
            assert sample["question_kind"] == "experiment"
            subs = sample["sub_questions"]
            assert len(subs) == 3 and sum(s["points"] for s in subs) == 8
            graded = dict(sample, points=8, kind="multi_blank")
            all_right = " || ".join(s["answer"].split("|")[0] for s in subs)
            r_ok = evaluate_score(graded, all_right, max_points=8)
            assert r_ok["score"] == 8.0 and r_ok["correct"] is True
            part_right = " || ".join([subs[0]["answer"].split("|")[0], "错误答案ZZZ", "错误答案ZZZ"])
            r_part = evaluate_score(graded, part_right, max_points=8)
            assert 0 < r_part["score"] < 8.0 and r_part["correct"] is False
            r_zero = evaluate_score(graded, "错误1 || 错误2 || 错误3", max_points=8)
            assert r_zero["score"] == 0.0 and r_zero["correct"] is False
        elif style == "essay_multi_part":
            assert sample["question_kind"] == "essay_multi_part"
            subs = sample["sub_questions"]
            assert len(subs) == 3 and sum(s["points"] for s in subs) == 12
            for s in subs:
                assert s["answer"].strip()
                assert sum(r["points"] for r in s["rubric"]) == s["points"]
            for pts in (10, 12, 14):
                scaled = _scale_sub_questions(subs, pts)
                assert sum(s["points"] for s in scaled) == pts
                assert all(sum(r["points"] for r in s["rubric"]) == s["points"] for s in scaled)

    # 2) All 4 Junior Math blank-slot essay nodes (2 independent approaches each = 8 templates)
    assert len(junior_math_essays.TEMPLATES) == 8
    by_code: dict[str, list[str]] = {}
    for code, tier, book, p_est, style, unit, fn in junior_math_essays.TEMPLATES:
        assert style == "essay_multi_part"
        sample = fn(random.Random(17))
        subs = sample["sub_questions"]
        assert len(subs) == 3 and sum(s["points"] for s in subs) == 12
        for s in subs:
            assert s["answer"].strip() and sum(r["points"] for r in s["rubric"]) == s["points"]
        fid = family_id_of({**sample, "code": code})
        by_code.setdefault(code, []).append(fid)
    assert set(by_code) == {"JM-08", "JM-34", "JM-33", "JM-09"}
    for code, fids in by_code.items():
        assert len(fids) == 2 and len(set(fids)) == 2, f"{code} must have 2 distinct essay families"


def test_m3_transfer_vs_same_family_hints_appeals_and_personal_locked_slots(client):
    t_hdr, s_hdr, cid, stu = _setup_school(client, "m3tr", stage="senior")
    nodes = client.get(API + "/catalog?stage=senior&subject=physics", headers=t_hdr).json()
    n0, n1 = nodes[0]["id"], nodes[1]["id"]

    # Step 1: 4 wrong answers on n0 -> mastery 0% (low enough that even after 3 right, mastery < 75% stays in practice_points)
    p0 = client.post(
        API + "/papers",
        headers=t_hdr,
        json={"student_id": stu["id"], "subject": "physics", "paper_format": "all_choice", "count": 4, "node_ids": [n0]},
    ).json()[0]
    assert client.post(API + f"/papers/{p0['id']}/submit", headers=s_hdr, json={"answers": ["Z", "Z", "Z", "Z"]}).is_success

    pts = client.get(API + f"/students/{stu['id']}/practice-points?subject=physics", headers=t_hdr).json()
    p_n0 = next(x for x in pts if x["knowledge_node_id"] == n0)
    assert p_n0["evidence_status"] == "focus"
    assert p_n0["transfer_verified"] is False
    assert p_n0["distinct_families_correct"] == 0
    assert p_n0["reason_text"]

    # Step 2: Same-family renumber twice (answer 2 questions sharing the EXACT SAME family_id correctly, unassisted)
    # Create a single-question paper and clone its exact family via renumber or second paper with same family
    p1 = client.post(
        API + "/papers",
        headers=t_hdr,
        json={"student_id": stu["id"], "subject": "physics", "paper_format": "all_choice", "count": 1, "node_ids": [n0]},
    ).json()[0]
    fam1 = p1["items"][0]["family_id"]
    key1 = p1["items"][0]["key"]
    assert client.post(API + f"/papers/{p1['id']}/submit", headers=s_hdr, json={"answers": [key1]}).is_success

    # Create p2, force its item to share fam1 (simulating renumbered same-template question)
    p2 = client.post(
        API + "/papers",
        headers=t_hdr,
        json={"student_id": stu["id"], "subject": "physics", "paper_format": "all_choice", "count": 1, "node_ids": [n0]},
    ).json()[0]
    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        paper2 = db.get(Paper, p2["id"])
        it = dict(paper2.items[0])
        it["family_id"] = fam1
        paper2.items = [it]
        db.commit()
    finally:
        gen.close()
    assert client.post(API + f"/papers/{p2['id']}/submit", headers=s_hdr, json={"answers": [p2["items"][0]["key"]]}).is_success

    # Same-template repeat MUST NOT mark transfer_verified or recently_correct!
    pts2 = client.get(API + f"/students/{stu['id']}/practice-points?subject=physics", headers=t_hdr).json()
    p_n0_2 = next(x for x in pts2 if x["knowledge_node_id"] == n0)
    assert p_n0_2["same_family_repeat_correct"] is True
    assert p_n0_2["distinct_families_correct"] == 1
    assert p_n0_2["transfer_verified"] is False
    assert p_n0_2["recently_correct"] is False
    assert p_n0_2["recommended_purpose"] == "transfer"

    # Step 3: Request a transfer practice paper -> must pick an UNSEEN family_id != fam1!
    p3 = client.post(
        API + "/papers",
        headers=t_hdr,
        json={
            "student_id": stu["id"],
            "subject": "physics",
            "paper_format": "all_choice",
            "count": 1,
            "node_ids": [n0],
            "weak_practice": True,
            "practice_purpose": "transfer",
        },
    ).json()[0]
    fam3 = p3["items"][0]["family_id"]
    assert fam3 != fam1, "practice_purpose='transfer' should select an unseen family_id"

    # Answer p3 WITH hint_used=True -> assisted does NOT unlock transfer_verified!
    assert client.post(
        API + f"/papers/{p3['id']}/submit",
        headers=s_hdr,
        json={"answers": [p3["items"][0]["key"]], "hints_used": [True]},
    ).is_success
    pts3 = client.get(API + f"/students/{stu['id']}/practice-points?subject=physics", headers=t_hdr).json()
    p_n0_3 = next(x for x in pts3 if x["knowledge_node_id"] == n0)
    assert p_n0_3["assisted_correct_count"] == 1
    assert p_n0_3["distinct_families_correct"] == 1
    assert p_n0_3["transfer_verified"] is False

    # Step 4: Answer another unseen family WITHOUT hint -> now 2 distinct families solved independently!
    p4 = client.post(
        API + "/papers",
        headers=t_hdr,
        json={
            "student_id": stu["id"],
            "subject": "physics",
            "paper_format": "all_choice",
            "count": 1,
            "node_ids": [n0],
            "weak_practice": True,
            "practice_purpose": "transfer",
        },
    ).json()[0]
    assert p4["items"][0]["family_id"] != fam1
    sub4 = client.post(
        API + f"/papers/{p4['id']}/submit",
        headers=s_hdr,
        json={"answers": [p4["items"][0]["key"]], "hints_used": [False]},
    ).json()
    pts4 = client.get(API + f"/students/{stu['id']}/practice-points?subject=physics", headers=t_hdr).json()
    p_n0_4 = next(x for x in pts4 if x["knowledge_node_id"] == n0)
    assert p_n0_4["distinct_families_correct"] == 2
    assert p_n0_4["transfer_verified"] is True
    assert p_n0_4["evidence_status"] == "observe"
    assert p_n0_4["recently_correct"] is True
    assert p_n0_4["next_retest_date"] is not None

    # Step 5: Open appeal on sub4's question -> immediately invalidates transfer_verified!
    q4_id = sub4["questions"][0]["id"]
    assert client.post(API + f"/questions/{q4_id}/appeal", headers=s_hdr, json={"reason": "核对评分"}).is_success
    pts5 = client.get(API + f"/students/{stu['id']}/practice-points?subject=physics", headers=t_hdr).json()
    p_n0_5 = next(x for x in pts5 if x["knowledge_node_id"] == n0)
    assert p_n0_5["transfer_verified"] is False

    # Step 6: Class 'personal' mode with mixed locked common slot + unlocked personal slots
    stu_b = client.post(
        API + "/students",
        headers=t_hdr,
        json={"classroom_id": cid, "name": "乙同学", "grade_label": "高二", "stage": "senior"},
    ).json()
    client.put(API + f"/students/{stu_b['id']}/pin", headers=t_hdr, json={"pin": "123456"})
    tok_b = client.post(API + "/auth/study", json={"sid": stu_b["sid"], "pin": "123456"}).json()["access_token"]
    s_hdr_b = {"Authorization": "Bearer " + tok_b, "X-Portal": "student"}
    pb_err = client.post(
        API + "/papers",
        headers=t_hdr,
        json={"student_id": stu_b["id"], "subject": "physics", "paper_format": "all_choice", "count": 1, "node_ids": [n1]},
    ).json()[0]
    assert client.post(API + f"/papers/{pb_err['id']}/submit", headers=s_hdr_b, json={"answers": ["Z"]}).is_success

    plan_p = client.post(
        API + "/papers/plan",
        headers=t_hdr,
        json={"mode": "personal", "classroom_id": cid, "subject": "physics", "paper_format": "all_choice", "count": 2},
    ).json()
    slots = plan_p["slots"]
    slots[0]["node_id"] = nodes[3]["id"]
    slots[0]["locked"] = True
    slots[1]["locked"] = False
    pers = client.post(
        API + "/papers",
        headers=t_hdr,
        json={
            "mode": "personal",
            "classroom_id": cid,
            "subject": "physics",
            "paper_format": "all_choice",
            "count": 2,
            "planned_slots": slots,
        },
    )
    assert pers.status_code == 200, pers.text
    plist = pers.json()
    assert len(plist) == 2
    # Slot 0 was teacher-locked -> BOTH students share the exact locked common node
    assert all(p["items"][0]["node"] == nodes[3]["id"] for p in plist)


def test_m4_frozen_manifest_same_question_stats_omr_version_guard_and_exports(client):
    t_hdr, s_hdr_a, cid, stu_a = _setup_school(client, "m4snap", stage="senior")
    stu_b = client.post(
        API + "/students",
        headers=t_hdr,
        json={"classroom_id": cid, "name": "乙同学", "grade_label": "高二", "stage": "senior"},
    ).json()
    client.put(API + f"/students/{stu_b['id']}/pin", headers=t_hdr, json={"pin": "123456"})
    tok_b = client.post(API + "/auth/study", json={"sid": stu_b["sid"], "pin": "123456"}).json()["access_token"]
    s_hdr_b = {"Authorization": "Bearer " + tok_b, "X-Portal": "student"}

    created = client.post(
        API + "/papers",
        headers=t_hdr,
        json={"mode": "class", "classroom_id": cid, "subject": "physics", "paper_format": "all_choice", "count": 3},
    )
    assert created.status_code == 200, created.text
    p_a, p_b = sorted(created.json(), key=lambda x: x["student_id"])
    if p_a["student_id"] != stu_a["id"]:
        p_a, p_b = p_b, p_a
    assert p_a["manifest_version"].startswith("mv_")
    assert p_a["manifest_version"] == p_b["manifest_version"]

    # Manifest endpoint: teacher allowed, student denied 403
    man = client.get(API + f"/papers/{p_a['id']}/manifest", headers=t_hdr)
    assert man.status_code == 200, man.text
    mdata = man.json()
    assert mdata["manifest_version"] == p_a["manifest_version"]
    assert mdata["supports_omr"] is True and len(mdata["slots"][0]["omr_bubbles"]) == 4
    assert client.get(API + f"/papers/{p_a['id']}/manifest", headers=s_hdr_a).status_code == 403

    # Generate OLD OMR card for p_b BEFORE editing Q1 on p_b
    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        pb_obj = db.get(Paper, p_b["id"])
        old_card_img = omr.card(pb_obj, stu_b["sid"])
        old_buf = io.BytesIO()
        old_card_img.save(old_buf, format="PNG")
        old_card_bytes = old_buf.getvalue()
    finally:
        gen.close()

    # Teacher replaces Q1 on Student B's paper ONLY -> creates 同号异题 & changes manifest_version!
    prev = client.post(
        API + f"/papers/{p_b['id']}/items/0/candidates",
        headers=t_hdr,
        json={"mode": "same_node"},
    ).json()
    cand0 = prev["candidates"][0]
    p_b_updated = client.post(
        API + f"/papers/{p_b['id']}/items/0/apply-candidate",
        headers=t_hdr,
        json={"candidate_id": cand0["candidate_id"], "expected_revision": p_b["revision"]},
    ).json()
    assert p_b_updated["manifest_version"] != p_a["manifest_version"]

    # Upload OLD OMR card -> MUST be rejected with version mismatch, paper stays unsubmitted!
    omr_res = client.post(
        API + "/omr",
        headers=t_hdr,
        files=[("files", ("stale_card.png", old_card_bytes, "image/png"))],
    )
    assert omr_res.status_code == 200
    sse_line = next(ln for ln in omr_res.text.splitlines() if ln.startswith("data: "))
    sse_msg = json.loads(sse_line.removeprefix("data: "))["message"]
    assert "题卡版本与当前试卷不一致" in sse_msg
    assert client.get(API + f"/papers/{p_b['id']}", headers=t_hdr).json()["submission"] is None

    # Both students submit online -> verify class item stats NEVER merge Q1 (同号异题), while Q2/Q3 merge cleanly!
    assert client.post(
        API + f"/papers/{p_a['id']}/submit",
        headers=s_hdr_a,
        json={"answers": [it["key"] for it in p_a["items"]]},
    ).is_success
    assert client.post(
        API + f"/papers/{p_b['id']}/submit",
        headers=s_hdr_b,
        json={"answers": [it["key"] for it in p_b_updated["items"]], "expected_revision": p_b_updated["revision"]},
    ).is_success

    stats = client.get(API + f"/analytics/exams/{p_a['exam']}", headers=t_hdr)
    assert stats.status_code == 200, stats.text
    sdata = stats.json()
    assert sdata["count"] == 2
    assert sdata["homogeneous"] is False and sdata["mixed_slots"] == 1
    q1_stat, q2_stat = sdata["items"][0], sdata["items"][1]
    assert q1_stat["same_question"] is False and q1_stat["mixed_versions"] is True
    assert q1_stat["variant_count"] == 2 and q1_stat["choices"] == {} and len(q1_stat["variants"]) == 2
    assert q2_stat["same_question"] is True and q2_stat["mixed_versions"] is False and q2_stat["p"] == 1.0

    # Real export verification: open generated PDF, DOCX, and XLSX on a physics innovation draft
    d_inn = client.post(
        API + "/paper-drafts",
        headers=t_hdr,
        json={"stage": "senior", "subject": "physics", "blueprint": "gaokao_physics_innovation"},
    ).json()
    did = d_inn["id"]
    pdf_stu = client.get(API + f"/paper-drafts/{did}/pdf/student?layout=a4_single", headers=t_hdr)
    pdf_key = client.get(API + f"/paper-drafts/{did}/pdf/key?layout=a4_single", headers=t_hdr)
    docx_stu = client.get(API + f"/paper-drafts/{did}/pdf/word", headers=t_hdr)
    xlsx_spec = client.get(API + f"/paper-drafts/{did}/spec.xlsx", headers=t_hdr)
    assert all(r.status_code == 200 and len(r.content) > 1000 for r in (pdf_stu, pdf_key, docx_stu, xlsx_spec))

    with closing(pdfium.PdfDocument(pdf_stu.content)) as doc_s:
        assert len(doc_s) >= 1
        stu_txt = "\n".join(doc_s[i].get_textpage().get_text_bounded() for i in range(len(doc_s)))
        assert "参考答案" not in stu_txt and "教师解析" not in stu_txt
    with closing(pdfium.PdfDocument(pdf_key.content)) as doc_k:
        assert len(doc_k) >= 1
        key_txt = "\n".join(doc_k[i].get_textpage().get_text_bounded() for i in range(len(doc_k)))
        assert "解析" in key_txt or "答案" in key_txt

    doc_w = Document(io.BytesIO(docx_stu.content))
    word_txt = "\n".join(p.text for p in doc_w.paragraphs)
    assert "前沿科技" in word_txt and "参考答案" not in word_txt

    wb = load_workbook(io.BytesIO(xlsx_spec.content))
    assert "逐题细目表" in wb.sheetnames
    ws = wb["逐题细目表"]
    assert ws.max_row >= 9


def test_m5_content_manifest_and_idempotent_legacy_schema_migration(client, tmp_path: Path):
    t_hdr, s_hdr, _, _ = _setup_school(client, "m5man", stage="senior")

    # 1) Content manifest endpoint: teacher allowed, student denied 403
    res = client.get(API + "/system/content-manifest", headers=t_hdr)
    assert res.status_code == 200, res.text
    man = res.json()
    assert man["schema_version"] >= 3
    assert len(man["manifest_digest"]) == 64
    assert man["counts"]["searchable_total"] == 107_342
    assert len(man["open_bank_packs"]) >= 1
    assert all(len(p["sha256"]) == 64 for p in man["open_bank_packs"])
    mods = {m["module"] for m in man["template_modules"]}
    assert "pilot24_extensions.py" in mods and "junior_math_essays.py" in mods
    # Never leaks host file paths or secrets
    raw = json.dumps(man, ensure_ascii=False)
    assert "C:\\" not in raw and "/Users/" not in raw and "SECRET_KEY" not in raw
    assert client.get(API + "/system/content-manifest", headers=s_hdr).status_code == 403

    # 2) Legacy SQLite DB upgrade migration + repeat idempotency check
    legacy_db = tmp_path / "legacy_v1.db"
    eng = create_engine(f"sqlite:///{legacy_db.as_posix()}")
    with eng.begin() as conn:
        conn.execute(text("CREATE TABLE question_records (id INTEGER PRIMARY KEY, stem_latex TEXT NOT NULL DEFAULT '')"))
        conn.execute(text("CREATE TABLE generated_papers (id INTEGER PRIMARY KEY, items TEXT NOT NULL DEFAULT '[]')"))
        conn.execute(text("CREATE TABLE teacher_paper_drafts (exam_id INTEGER PRIMARY KEY, items TEXT NOT NULL DEFAULT '[]')"))
        conn.execute(text("INSERT INTO question_records (id, stem_latex) VALUES (1, '历史原题不可改写')"))
    # Run twice to verify full idempotency
    ensure_schema_migrations(eng)
    ensure_schema_migrations(eng)
    insp = inspect(eng)
    qr_cols = {c["name"] for c in insp.get_columns("question_records")}
    gp_cols = {c["name"] for c in insp.get_columns("generated_papers")}
    dp_cols = {c["name"] for c in insp.get_columns("teacher_paper_drafts")}
    assert {"family_id", "slot_id", "hint_used"} <= qr_cols
    assert {"revision", "manifest_version"} <= gp_cols
    assert {"revision", "manifest_version"} <= dp_cols
    with eng.connect() as conn:
        row = conn.execute(text("SELECT stem_latex, family_id, hint_used FROM question_records WHERE id = 1")).fetchone()
        assert row[0] == "历史原题不可改写" and row[1] is None and row[2] == 0
    eng.dispose()
