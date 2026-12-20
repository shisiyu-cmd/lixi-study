"""Phase-2 tests: 252-node structured question bank, multi-choice / multi-blank grading,
strict diagram whitelist + precision figures, single-item replace, paper item editing, spec.xlsx."""

from __future__ import annotations

import random
from io import BytesIO

from openpyxl import load_workbook

from app.core.database import get_db
from app.main import app
from app.models.entities import KnowledgeNode
from app.models.learning import Paper
from app.seeds.knowledge_graph import KNOWLEDGE_NODES_SEED
from app.services.diagrams import FIGURE_TYPES, build_question_figure, resolve_figure_spec
from app.services.grading import Item, evaluate_multi_blank, evaluate_multi_choice, evaluate_score, split_multi_answer
from app.services.question_bank import build_question_bank_templates
from app.services.tiered_bank import TierTemplate
from app.services.variants import equal

API = "/api/v1"


def _register_school(client, tag: str = "p2"):
    reg = client.post(
        API + "/auth/register",
        json={
            "phone_or_email": f"{tag}_teacher@test.com",
            "full_name": "王老师",
            "password": "password123",
            "portal": "teacher",
            "tenant_name": "理析二阶段测试班",
            "tenant_type": "school",
        },
    ).json()
    t = {"Authorization": "Bearer " + reg["access_token"]}
    cid = client.get(API + "/classrooms", headers=t).json()[0]["id"]
    s = client.post(
        API + "/students",
        headers=t,
        json={"name": "小华", "classroom_id": cid, "stage": "senior", "grade_label": "高二"},
    ).json()
    client.put(API + f"/students/{s['id']}/pin", headers=t, json={"pin": "123456"})
    stu_tok = client.post(API + "/auth/study", json={"sid": s["sid"], "pin": "123456"}).json()["access_token"]
    u = {"Authorization": "Bearer " + stu_tok, "X-Portal": "student"}
    return t, s, u


def test_question_bank_covers_all_252_nodes_with_medium_hard():
    bank = build_question_bank_templates(TierTemplate)
    expected = {n[0] for n in KNOWLEDGE_NODES_SEED}
    assert len(expected) == 252
    assert set(bank) == expected

    style_counts = {}
    for code, tmpls in bank.items():
        tiers = {t.tier for t in tmpls}
        assert {"medium", "hard"} <= tiers, f"{code} 缺少中档或压轴模板: {tiers}"
        for t in tmpls:
            g = getattr(t, "generator")
            data = g(random.Random(7))
            assert data.get("stem") and data.get("solution")
            assert data.get("rubric") or data.get("sub_questions")
            style_counts[t.question_style] = style_counts.get(t.question_style, 0) + 1
            if t.question_style == "number":
                assert equal(str(data["answer"]), data["answer"]), f"{code} 数值验算失败"
            if t.question_style == "multi_choice":
                assert len(data["choices"]) == 4 and len(set(data["choices"])) == 4
                assert 2 <= len(data["key"]) <= 3 and data["key"] == "".join(sorted(set(data["key"])))
            if t.question_style == "experiment":
                assert data.get("sub_questions") and len(data["sub_questions"]) >= 2
                ans = " || ".join(str(s["answer"]).split("|")[0] for s in data["sub_questions"])
                res = evaluate_score({"kind": "multi_blank", "sub_questions": data["sub_questions"]}, ans)
                assert res["correct"], f"{code} 实验多空答案自检失败: {res}"
            if t.question_style == "essay_multi_part":
                subs = data.get("sub_questions") or []
                assert len(subs) >= 2
                for s in subs:
                    assert sum(r["points"] for r in s.get("rubric", [])) == s["points"]

    # Real multi-choice ≥25 each for senior math & senior physics
    mc_math = sum(1 for code, ts in bank.items() if code.startswith("SM-") for t in ts if t.question_style == "multi_choice")
    mc_phys = sum(1 for code, ts in bank.items() if code.startswith("SP-") for t in ts if t.question_style == "multi_choice")
    assert mc_math >= 25 and mc_phys >= 25
    exp_phys_s = sum(1 for code, ts in bank.items() if code.startswith("SP-") for t in ts if t.question_style == "experiment")
    exp_phys_j = sum(1 for code, ts in bank.items() if code.startswith("JP-") for t in ts if t.question_style == "experiment")
    assert exp_phys_s >= 12 and exp_phys_j >= 8
    assert style_counts.get("experiment", 0) >= 30
    assert style_counts.get("essay_multi_part", 0) >= 6


def test_multi_choice_partial_credit_and_multi_blank_grading():
    # full correct
    r = evaluate_multi_choice("ABD", "ABD", max_points=6, partial_credit=True)
    assert r["correct"] and r["score"] == 6.0
    # subset gets proportional partial credit
    r1 = evaluate_multi_choice("B", "ABD", max_points=6, partial_credit=True)
    assert not r1["correct"] and r1["score"] == 2.0 and abs(r1["ratio"] - 1 / 3) < 1e-6
    r2 = evaluate_multi_choice("AD", "ABD", max_points=6, partial_credit=True)
    assert not r2["correct"] and r2["score"] == 4.0
    # any wrong option -> 0
    r3 = evaluate_multi_choice("AC", "ABD", max_points=6, partial_credit=True)
    assert not r3["correct"] and r3["score"] == 0.0
    assert "错选" in (r3["error"] or "")
    # empty -> 0
    assert evaluate_multi_choice("", "ABD", max_points=6)["score"] == 0.0
    # partial credit disabled -> subset 0
    r4 = evaluate_multi_choice("B", "ABD", max_points=6, partial_credit=False)
    assert not r4["correct"] and r4["score"] == 0.0

    # Item model accepts real multi-choice key
    item = Item(
        node=1,
        kind="choice",
        question_kind="multi_choice",
        stem="下列说法正确的有（　　）",
        choices=["甲", "乙", "丙", "丁"],
        key="bd",
        points=6,
        partial_credit=True,
    )
    assert item.key == "BD" and item.partial_credit is True

    # multi-blank per-blank grading
    mb = {
        "kind": "multi_blank",
        "question_kind": "experiment",
        "points": 6,
        "sub_questions": [
            {"label": "(1)", "prompt": "生成 CO₂ 质量/g", "points": 2, "kind": "number", "answer": "44", "unit": "g"},
            {"label": "(2)", "prompt": "验满位置", "points": 2, "kind": "text", "answer": "瓶口|瓶口处", "unit": ""},
            {"label": "(3)", "prompt": "透镜类型", "points": 2, "kind": "text", "answer": "凹", "unit": ""},
        ],
    }
    ok = evaluate_score(mb, "44 || 瓶口处 || 凹", max_points=6)
    assert ok["correct"] and ok["score"] == 6.0 and all(d["status"] == "hit" for d in ok["details"])
    partial = evaluate_score(mb, "44 || 漏答 || 凸", max_points=6)
    assert not partial["correct"] and partial["score"] == 2.0
    assert [d["status"] for d in partial["details"]] == ["hit", "miss", "miss"]
    assert evaluate_multi_blank(mb, "44")["details"] == []
    assert split_multi_answer('["44","瓶口","凹"]', 3) == ["44", "瓶口", "凹"]


def test_strict_diagram_whitelist_and_precision_figures():
    # Pure algebra / set / sequence / calculus questions must NOT be given unrelated figures
    for code, stem in (
        ("SM-01", "已知集合 $A=\\{1,2,3\\}$，$B=\\{2,3,4\\}$，求 $A\\cap B$。"),
        ("SM-10", "已知等差数列首项为 2，公差为 3，求第 8 项。"),
        ("SM-19", "命题 $\\forall x, x^2+x+1>0$ 的否定是什么？"),
        ("SM-06", "求函数 $f(x)=\\ln x-x$ 的最大值。"),
        ("JM-01", "计算 $(-3)^2 + 2\\times(-4)$。"),
    ):
        assert resolve_figure_spec(code, stem) is None, f"{code} 不应配图"
        assert build_question_figure(code, stem) is None

    # Geometry / conic figures are parameter-bound
    svg, cap = build_question_figure("SM-14", "求圆 $x^2+y^2=25$ 的圆心到直线 $3x+4y-10=0$ 的距离。")
    assert "<svg" in svg and "r=5" in cap and "d=2" in cap
    svg, cap = build_question_figure("SM-15", "椭圆的长半轴长为 $6$，半焦距为 $3$，求椭圆的离心率。")
    assert "<svg" in svg and "a=6" in cap and "c=3" in cap and "e=0.50" in cap
    svg, cap = build_question_figure("SM-16", r"已知椭圆 $C:\dfrac{x^2}{4}+\dfrac{y^2}{3}=1$，求离心率。")
    assert "<svg" in svg and "a=2" in cap and "c=1" in cap and "e=0.50" in cap

    # Convex lens computed from u and f
    lens = "凸透镜焦距 $f=10\\text{ cm}$，将物体放在距透镜 $u=30\\text{ cm}$ 处，求像距 $v$。"
    svg, cap = build_question_figure("JP-01", lens)
    assert "<svg" in svg and "v=15.0" in cap and "倒立" in cap and "缩小" in cap
    svg, cap = build_question_figure("JP-01", "凸透镜焦距 $f=10\\text{ cm}$，物距 $u=15\\text{ cm}$，求像距 $v$。")
    assert "v=30.0" in cap and "放大" in cap
    svg, cap = build_question_figure("JP-01", "凸透镜焦距 $f=10\\text{ cm}$，物距 $u=5\\text{ cm}$，成什么像？")
    assert "v=-10.0" in cap and "虚像" in cap and "正立" in cap

    # New precision figures render with bound parameters
    checks = [
        ({"type": "vernier_caliper", "params": {"main_mm": 21, "vernier_idx": 3}, "strict_match": True}, "21.30 mm"),
        ({"type": "micrometer", "params": {"fixed_mm": 5.5, "thimble_div": 23}, "strict_match": True}, "5.730 mm"),
        ({"type": "multimeter", "params": {"reading": 7.5, "range": 15, "kind": "直流电压"}, "strict_match": True}, "7.5"),
        ({"type": "gas_apparatus", "params": {"gas": "CO2"}, "strict_match": True}, "CO₂"),
        ({"type": "organic_skeletal", "params": {"molecule": "ethanol"}, "strict_match": True}, "乙醇"),
        ({"type": "reflex_arc", "params": {}, "strict_match": True}, "反射弧"),
        ({"type": "solid_coords", "params": {}, "strict_match": True}, "建系"),
        ({"type": "population_curve", "params": {}, "strict_match": True}, "K/2"),
        ({"type": "refraction", "params": {"n": 1.5, "i": 45}, "strict_match": True}, "r=28.1°"),
        ({"type": "parabola_conic", "params": {"four_p": 16}, "strict_match": True}, "F(4,0)"),
    ]
    for spec, needle in checks:
        fig = build_question_figure(None, "", figure_spec=spec)
        assert fig is not None and "<svg" in fig[0] and needle in fig[1], (spec["type"], needle, fig[1] if fig else None)
    # Unknown figure type must be rejected (strict whitelist)
    assert build_question_figure(None, "", figure_spec={"type": "random_irrelevant", "params": {}, "strict_match": True}) is None
    assert len(FIGURE_TYPES) >= 35


def test_phase2_blueprint_replace_edit_and_spec_xlsx_api(client, tmp_path, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "UPLOAD_DIR", str(tmp_path))
    t, s, u = _register_school(client, "p2api")

    paper = client.post(
        API + "/papers",
        headers=t,
        json={"subject": "math", "student_id": s["id"], "mode": "single", "blueprint": "gaokao_math_19"},
    ).json()[0]
    pid = paper["id"]
    items = paper["items"]
    assert len(items) == 19 and sum(it["points"] for it in items) == 150
    sections = [it.get("section") for it in items]
    assert sections.count("一、单项选择题") == 8
    assert sections.count("二、多项选择与综合辨析") == 3
    assert sections.count("三、填空题") == 3
    assert sections.count("四、解答题") == 5
    mc_items = [it for it in items if it.get("question_kind") == "multi_choice"]
    assert len(mc_items) == 3 and all(len(it["key"]) >= 2 and it.get("partial_credit") for it in mc_items)
    assert all(it.get("figure_spec", {}).get("strict_match") or "figure_svg" not in it for it in items)
    # Pure algebra questions in the paper never carry figures
    for it in items:
        if it["code"] in ("SM-01", "SM-04", "SM-20", "SM-10", "SM-03", "SM-05", "SM-17", "SM-06"):
            assert "figure_svg" not in it, f"{it['code']} 不应有图"
    # A visual item in the same paper does carry a parameter-bound figure
    sm14 = next((it for it in items if it["code"] == "SM-14"), None)
    if sm14 is not None:
        assert sm14.get("figure_svg", "").startswith("<svg")
        assert "r=5" in sm14.get("figure_caption", "")

    # ---- POST /items/{index}/replace (same_node, same_module) ----
    old0 = items[0]
    r = client.post(API + f"/papers/{pid}/items/0/replace", headers=t, json={"mode": "same_node", "tier": "medium"})
    assert r.status_code == 200, r.text
    after0 = r.json()["items"][0]
    assert after0["stem"] != old0["stem"] and after0["points"] == old0["points"]
    assert client.post(API + f"/papers/{pid}/items/0/replace", headers=u, json={"mode": "same_node"}).status_code == 403

    r = client.post(API + f"/papers/{pid}/items/1/replace", headers=t, json={"mode": "same_module", "tier": "hard"})
    assert r.status_code == 200, r.text
    after1 = r.json()["items"][1]
    assert after1["code"].startswith("SM-") and after1["stem"] != items[1]["stem"]

    # ---- PUT /items: remove + change points + add ----
    detail = client.get(API + f"/papers/{pid}", headers=t).json()
    cur = detail["items"]
    removed_points = cur[18]["points"]
    first_points = cur[0]["points"]
    node_id = cur[0]["node"]
    before_sum = sum(it["points"] for it in cur)
    r = client.put(
        API + f"/papers/{pid}/items",
        headers=t,
        json={
            "remove": [18],
            "points": {"0": 7},
            "add": [{"node_id": node_id, "tier": "medium", "points": 9, "kind": "number", "section": "四、解答题"}],
        },
    )
    assert r.status_code == 200, r.text
    edited = r.json()
    new_items = edited["items"]
    assert len(new_items) == 19
    assert sum(it["points"] for it in new_items) == before_sum - removed_points - first_points + 7 + 9
    assert edited["total"] == sum(it["points"] for it in new_items)
    assert new_items[-1]["points"] == 9 and new_items[-1]["section"] == "四、解答题"

    # ---- PUT /items: reorder ----
    r = client.put(API + f"/papers/{pid}/items", headers=t, json={"order": list(reversed(range(19)))})
    assert r.status_code == 200, r.text
    reordered = r.json()
    assert len(reordered["items"]) == 19
    assert reordered["items"][0]["stem"] == new_items[-1]["stem"]
    assert reordered["total"] == edited["total"]
    new_items = reordered["items"]

    # Invalid ordering / empty items rejected
    assert client.put(API + f"/papers/{pid}/items", headers=t, json={"order": [0, 1]}).status_code == 422
    assert client.put(API + f"/papers/{pid}/items", headers=t, json={"items": []}).status_code == 422

    # ---- GET /spec.xlsx ----
    assert client.get(API + f"/papers/{pid}/spec.xlsx", headers=u).status_code == 403
    resp = client.get(API + f"/papers/{pid}/spec.xlsx", headers=t)
    assert resp.status_code == 200
    assert "spreadsheetml" in resp.headers.get("content-type", "")
    wb = load_workbook(BytesIO(resp.content))
    assert wb.sheetnames == ["逐题细目表", "模块与难度汇总"]
    ws = wb["逐题细目表"]
    headers = [ws.cell(row=3, column=c).value for c in range(1, 9)]
    assert headers == ["题号", "大题", "题型", "模块", "知识点", "核心素养", "难度系数", "分值"]
    assert ws.cell(row=4, column=1).value == 1
    assert ws.cell(row=4, column=8).value == new_items[0]["points"]
    assert any(ws.cell(row=r, column=1).value == "合计" for r in range(4, ws.max_row + 1))
    ws2 = wb["模块与难度汇总"]
    assert ws2["B2"].value == edited["total"]
    assert any(ws2.cell(row=r, column=1).value == "合计" for r in range(1, ws2.max_row + 1))

    # PDF / Word exports include new question structures without crashing
    for kind in ("student", "key", "word", "answers"):
        rr = client.get(API + f"/papers/{pid}/pdf/{kind}", headers=t)
        assert rr.status_code == 200 and len(rr.content) > 200, (kind, rr.status_code, rr.text[:200])

    # ---- Submitted paper cannot be modified (409) ----
    ans = []
    for it in new_items:
        if it.get("kind") == "manual":
            ans.append("解题步骤略")
        elif it.get("sub_questions") and it.get("kind") == "multi_blank":
            ans.append(" || ".join(str(sub["answer"]).split("|")[0] for sub in it["sub_questions"]))
        else:
            ans.append(str(it.get("key", "")).split("|")[0] or "A")
    sub = client.post(API + f"/papers/{pid}/submit", headers=u, json={"answers": ans})
    assert sub.status_code == 200, sub.text
    assert client.put(API + f"/papers/{pid}/items", headers=t, json={"points": {"0": 8}}).status_code == 409
    assert client.post(API + f"/papers/{pid}/items/0/replace", headers=t, json={"mode": "same_node"}).status_code == 409


def test_physics_std_has_true_multi_choice_and_experiment_multi_blank(client):
    t, s, _ = _register_school(client, "p2phy")
    paper = client.post(
        API + "/papers",
        headers=t,
        json={"subject": "physics", "student_id": s["id"], "mode": "single", "blueprint": "gaokao_physics_std"},
    ).json()[0]
    items = paper["items"]
    assert len(items) == 15 and sum(it["points"] for it in items) == 100
    mc = [it for it in items if it.get("question_kind") == "multi_choice"]
    assert len(mc) == 3 and all(len(it["key"]) >= 2 for it in mc)
    exps = [it for it in items if it.get("kind") == "multi_blank" or it.get("question_kind") == "experiment"]
    assert len(exps) == 2 and all(len(it.get("sub_questions") or []) >= 2 for it in exps)
    for it in items:
        if it.get("figure_svg"):
            assert it.get("figure_spec", {}).get("strict_match") is True
            assert it.get("figure_caption")
    # Pure algebra/calculation items must not carry unrelated figures
    for it in items:
        if it["code"] in ("SP-06", "SP-09", "SP-21", "SP-22", "SP-27", "SP-34"):
            assert "figure_svg" not in it, f"{it['code']} 不应配图"