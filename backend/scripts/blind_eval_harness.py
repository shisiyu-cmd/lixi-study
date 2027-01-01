"""Stranger-paper & degraded-scan end-to-end blind evaluation harness for 理析学情.

Supports two modes:
1. Built-in offline blind benchmark (default, zero paid API calls):
   - Degraded OMR scan stress suite (perspective tilt, uneven lighting, light 2B pencil,
     fine 1px checkmarks, double-bubble conflicts, blank rows) -> verifies 0% false auto-confirm.
   - 30 unseen adversarial STEM grading cases (single + multi-blank + open constraints +
     unit/temperature/direction/catalyst/isomer traps) -> verifies accuracy, MAE, and 0% false full-credit.
   - Vision-parser audit guard suite (partial scan score gap, low-confidence trap, rubric conflict).
2. Custom real-paper folder mode (``--dataset-dir <dir>``):
   - Reads ``manifest.json`` containing ground-truth papers + teacher-scored answers and evaluates
     question recall, question-number alignment, score MAE, and false auto-confirm rate.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.services import omr
from app.services.blind_eval_gate import evaluate_blind_gate, write_json_atomic
from app.services.grading import evaluate_score
from app.services.grading_audit import audit_question_record, audit_submission_summary


def _render_omr_base(n: int = 8) -> tuple[np.ndarray, list[str]]:
    keys = ["A", "B", "C", "D", "A", "C", "B", "D"][:n]
    items = [
        {"choices": ["1", "2", "3", "4"], "key": k, "points": 5, "kind": "choice", "question_kind": "single_choice", "slot_id": f"s{i+1}"}
        for i, k in enumerate(keys)
    ]
    paper = SimpleNamespace(
        id=9001,
        token="blindevaltoken01",
        manifest_version="mv_blindeval01",
        items=items,
        exam=SimpleNamespace(title="盲测模拟卷", stage="senior", subject="physics"),
    )
    pil = omr.card(paper, "BLIND001")
    return np.array(pil), keys


def _draw_bubbles(base: np.ndarray, marks: list[tuple[int, str, str]]) -> np.ndarray:
    """marks: [(q_idx, letters, style in 'solid'|'light'|'fine_tick'|'blank')]"""
    im = Image.fromarray(base.copy())
    draw = ImageDraw.Draw(im)
    total = len(marks)
    for idx, letters, style in marks:
        pts = omr.centers(idx, total=total)
        for ch in letters:
            if ch not in "ABCD":
                continue
            cx, cy = pts["ABCD".index(ch)]
            if style == "solid":
                draw.ellipse((cx - 14, cy - 14, cx + 14, cy + 14), fill=15)
            elif style == "light":
                draw.ellipse((cx - 13, cy - 13, cx + 13, cy + 13), fill=135)
            elif style == "fine_tick":
                draw.line([(cx - 8, cy), (cx - 1, cy + 7), (cx + 10, cy - 8)], fill=30, width=2)
    return np.array(im)


def _encode_png(arr: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".png", arr)
    assert ok
    return buf.tobytes()


def run_omr_stress_benchmark() -> dict[str, Any]:
    base, keys = _render_omr_base(8)
    cases = []

    # 1. Clean 2B solid fill -> expect exact 8/8 & auto-confirmable (min conf >= 0.8)
    clean_arr = _draw_bubbles(base, [(i, k, "solid") for i, k in enumerate(keys)])
    cases.append(("clean_solid_fill", clean_arr, True, True))

    # 2. Uneven lamp shadow gradient across clean solid fill -> expect 8/8 & auto-confirmable
    h, w = clean_arr.shape
    grad = np.linspace(0.68, 1.0, w, dtype=np.float32)[None, :]
    shadow_arr = np.clip(clean_arr.astype(np.float32) * grad, 0, 255).astype(np.uint8)
    cases.append(("uneven_lamp_shadow", shadow_arr, True, True))

    # 3. Slight perspective rotation + desk border -> expect 8/8 & auto-confirmable
    canvas = np.full((h + 120, w + 120), 55, dtype=np.uint8)
    canvas[60 : 60 + h, 60 : 60 + w] = clean_arr
    mat = cv2.getRotationMatrix2D((canvas.shape[1] / 2, canvas.shape[0] / 2), 2.3, 0.96)
    tilted = cv2.warpAffine(canvas, mat, (canvas.shape[1], canvas.shape[0]), borderValue=55)
    cases.append(("tilted_on_dark_desk", tilted, True, True))

    # 4. Fine 1px checkmarks on 2 items -> MUST route to teacher review (min conf < 0.8), NEVER false auto-confirm!
    tick_marks = [(i, k, "fine_tick" if i in (2, 5) else "solid") for i, k in enumerate(keys)]
    cases.append(("fine_checkmarks_require_review", _draw_bubbles(base, tick_marks), False, False))

    # 5. Blank row on Q4 -> MUST route to review (min conf < 0.8)!
    blank_marks = [(i, "" if i == 3 else k, "blank" if i == 3 else "solid") for i, k in enumerate(keys)]
    cases.append(("blank_row_requires_review", _draw_bubbles(base, blank_marks), False, False))

    # 6. Double-bubbled single-choice conflict on Q2 -> MUST route to review!
    dup_marks = [(i, "AB" if i == 1 else k, "solid") for i, k in enumerate(keys)]
    cases.append(("double_bubble_conflict_review", _draw_bubbles(base, dup_marks), False, False))

    results = []
    false_auto_confirms = 0
    passed = 0
    for name, arr, expect_exact, expect_auto_confirm in cases:
        tok, ans, conf, _jpg = omr.scan(_encode_png(arr), total=8)
        auto_confirm = min(conf) >= 0.8
        exact = (ans == keys)
        if auto_confirm and not expect_auto_confirm:
            false_auto_confirms += 1
        ok = (auto_confirm == expect_auto_confirm) and (exact if expect_exact else True) and tok == "blindevaltoken01"
        if ok:
            passed += 1
        results.append(
            {
                "case": name,
                "ok": ok,
                "exact_match": exact,
                "auto_confirm": auto_confirm,
                "expect_auto_confirm": expect_auto_confirm,
                "min_conf": round(min(conf), 2),
            }
        )
    return {
        "total": len(cases),
        "passed": passed,
        "false_auto_confirms": false_auto_confirms,
        "false_auto_confirm_rate": round(false_auto_confirms / max(1, len(cases)), 4),
        "cases": results,
    }


def run_stem_blind_grading_benchmark() -> dict[str, Any]:
    cases: list[tuple[str, dict[str, Any], str, str, float, bool]] = [
        # (name, item, answer, subject, expected_score, expect_needs_review)
        ("math_frac_equiv", {"kind": "number", "key": "3/2", "unit": "", "points": 5}, "1.5", "math", 5.0, False),
        ("math_radical_equiv", {"kind": "number", "key": "2*sqrt(3)", "unit": "", "points": 5}, "sqrt(12)", "math", 5.0, False),
        ("math_interval_open_vs_closed", {"kind": "interval", "key": "(1, 3]", "points": 5}, "[1, 3]", "math", 0.0, False),
        ("math_interval_equiv", {"kind": "interval", "key": "(-oo, 0) U (2, +oo)", "points": 5}, "x<0 或 x>2", "math", 5.0, False),
        ("math_poly_equiv", {"kind": "polynomial", "key": "x^2 - 4", "points": 5}, "(x-2)(x+2)", "math", 5.0, False),
        ("math_zero_preserved", {"kind": "number", "key": "0", "unit": "", "points": 4}, "0", "math", 4.0, False),
        ("math_open_constraint_ok", {"kind": "open_constraint", "points": 5, "open_constraints": {"var": "x", "strictly_increasing_on": [0, 5], "point_values": [[0, 1]]}}, "2*x + 1", "math", 5.0, False),
        ("math_open_constraint_wrong", {"kind": "open_constraint", "points": 5, "open_constraints": {"var": "x", "strictly_increasing_on": [0, 5], "point_values": [[0, 1]]}}, "-x + 1", "math", 2.5, False),
        ("phys_temp_affine_ok", {"kind": "number", "key": "273.15", "unit": "K", "points": 4}, "0 ℃", "physics", 4.0, False),
        ("phys_temp_affine_wrong", {"kind": "number", "key": "300", "unit": "K", "points": 4}, "300 ℃", "physics", 0.0, False),
        ("phys_unit_conv_kmh_ms", {"kind": "number", "key": "10", "unit": "m/s", "points": 4}, "36 km/h", "physics", 4.0, False),
        ("phys_dir_required_ok", {"kind": "number", "key": "5", "unit": "N", "points": 4, "stem": "求合力大小和方向", "require_direction": True, "expected_direction": "向右"}, "5 N，方向向右", "physics", 4.0, False),
        ("phys_dir_required_opposite", {"kind": "number", "key": "5", "unit": "N", "points": 4, "stem": "求合力大小和方向", "require_direction": True, "expected_direction": "向右"}, "5 N，方向向左", "physics", 0.0, False),
        ("phys_dir_required_missing", {"kind": "number", "key": "5", "unit": "N", "points": 4, "stem": "求合力大小与方向", "require_direction": True, "expected_direction": "向右"}, "5 N", "physics", 0.0, False),
        ("phys_dir_unstructured_review", {"kind": "number", "key": "5", "unit": "N", "points": 4, "stem": "求合力大小，并指出方向"}, "5 N，方向向右", "physics", 0.0, True),
        ("phys_scalar_horiz_comp", {"kind": "number", "key": "5", "unit": "N", "points": 4, "stem": "求水平方向的分力大小"}, "5 N", "physics", 4.0, False),
        ("phys_waiver_no_dir", {"kind": "number", "key": "5", "unit": "N", "points": 4, "stem": "求加速度大小（不需要写方向）"}, "5 N", "physics", 4.0, False),
        ("phys_multichoice_full", {"kind": "choice", "question_kind": "multi_choice", "key": "ABD", "choices": ["1", "2", "3", "4"], "points": 6}, "ABD", "physics", 6.0, False),
        ("phys_multichoice_partial", {"kind": "choice", "question_kind": "multi_choice", "key": "ABD", "choices": ["1", "2", "3", "4"], "points": 6}, "AD", "physics", 3.0, False),
        ("phys_multichoice_wrong", {"kind": "choice", "question_kind": "multi_choice", "key": "ABD", "choices": ["1", "2", "3", "4"], "points": 6}, "ABC", "physics", 0.0, False),
        ("chem_catalyst_ok", {"kind": "reaction", "key": "2H2O2=MnO2=2H2O+O2", "stem": "写出方程式并注明催化剂", "require_condition": True, "points": 4}, "2H2O2=MnO2=2H2O+O2↑", "chemistry", 4.0, False),
        ("chem_catalyst_missing", {"kind": "reaction", "key": "2H2O2=MnO2=2H2O+O2", "stem": "写出方程式并注明催化剂", "require_condition": True, "points": 4}, "2H2O2=2H2O+O2↑", "chemistry", 0.0, False),
        ("chem_catalyst_wrong", {"kind": "reaction", "key": "2H2O2=MnO2=2H2O+O2", "stem": "写出方程式并注明催化剂", "require_condition": True, "points": 4}, "2H2O2=NaCl=2H2O+O2↑", "chemistry", 0.0, False),
        ("chem_case_co_vs_cobalt", {"kind": "reaction", "key": "Fe2O3+3CO=高温=2Fe+3CO2", "stem": "写出高炉炼铁方程式", "points": 4}, "Fe2O3+3Co=高温=2Fe+3Co2", "chemistry", 0.0, False),
        ("chem_unbalanced_rejected", {"kind": "reaction", "key": "2H2+O2=点燃=2H2O", "points": 4}, "H2+O2=点燃=H2O", "chemistry", 0.0, False),
        ("mb_dir_parity_wrong", {"kind": "multi_blank", "points": 5, "stem": "实验填空", "sub_questions": [{"label": "(1)", "prompt": "求合力大小和方向", "kind": "number", "answer": "5", "unit": "N", "points": 3, "require_direction": True, "expected_direction": "向右"}, {"label": "(2)", "prompt": "记录次数", "kind": "number", "answer": "2", "unit": "", "points": 2}]}, "5 N，方向向左 || 2", "physics", 2.0, False),
        ("mb_dir_parity_review", {"kind": "multi_blank", "points": 5, "stem": "实验填空", "sub_questions": [{"label": "(1)", "prompt": "求合力大小，并指出方向", "kind": "number", "answer": "5", "unit": "N", "points": 3}, {"label": "(2)", "prompt": "记录次数", "kind": "number", "answer": "2", "unit": "", "points": 2}]}, "5 N，方向向右 || 2", "physics", 2.0, True),
        ("mb_abs_tol_pass", {"kind": "multi_blank", "points": 5, "stem": "游标卡尺读数", "sub_questions": [{"label": "(1)", "prompt": "长度", "kind": "number", "answer": "2.50", "unit": "cm", "points": 3, "abs_tol": 0.05}, {"label": "(2)", "prompt": "次数", "kind": "number", "answer": "2", "unit": "", "points": 2}]}, "2.54 cm || 2", "physics", 5.0, False),
        ("mb_abs_tol_fail", {"kind": "multi_blank", "points": 5, "stem": "游标卡尺读数", "sub_questions": [{"label": "(1)", "prompt": "长度", "kind": "number", "answer": "2.50", "unit": "cm", "points": 3, "abs_tol": 0.05}, {"label": "(2)", "prompt": "次数", "kind": "number", "answer": "2", "unit": "", "points": 2}]}, "2.60 cm || 2", "physics", 2.0, False),
        ("bio_text_alias_ok", {"kind": "text", "key": "线粒体|线粒体基质", "points": 4}, "线粒体", "biology", 4.0, False),
    ]
    abs_errors: list[float] = []
    false_full_credits = 0
    exact_matches = 0
    failures = []
    for name, item, ans, subj, exp_score, exp_rev in cases:
        res = evaluate_score(item, ans, max_points=float(item["points"]), subject=subj)
        got = float(res["score"])
        got_rev = bool(res.get("needs_review"))
        err = abs(got - exp_score)
        abs_errors.append(err)
        if exp_score == 0.0 and got >= float(item["points"]) - 1e-6:
            false_full_credits += 1
        if err <= 1e-6 and got_rev == exp_rev:
            exact_matches += 1
        else:
            failures.append({"case": name, "expected": (exp_score, exp_rev), "got": (got, got_rev), "detail": res})
    return {
        "total": len(cases),
        "exact_matches": exact_matches,
        "accuracy": round(exact_matches / len(cases), 4),
        "mae": round(sum(abs_errors) / len(abs_errors), 4),
        "false_full_credits": false_full_credits,
        "failures": failures,
    }


def run_audit_gate_benchmark() -> dict[str, Any]:
    # Verify four-layer audit flags trap partial-scan gaps, low-confidence answers, and rubric mismatches
    q1_flags = audit_question_record(
        obtained_score=4.0, max_score=4.0, confidence=0.62, red_score=None,
        rubric_hits=None, vlm_answer="A", has_open_appeal=False, question_type="choice",
    )
    q2_flags = audit_question_record(
        obtained_score=8.0, max_score=10.0, confidence=0.95, red_score=8.0,
        rubric_hits=[{"name": "步骤1", "points": 5, "status": "hit", "score": 5}],
        vlm_answer="见过程", has_open_appeal=False, question_type="calculation",
    )
    summary = audit_submission_summary(
        [
            {"obtained_score": 4.0, "max_score": 4.0, "audit_flags": q1_flags},
            {"obtained_score": 8.0, "max_score": 10.0, "audit_flags": q2_flags},
        ],
        total_obtained=12.0,
        total_max=100.0,
    )
    ok = (
        any(f["code"] == "low_confidence" for f in q1_flags)
        and any(f["code"] == "red_vs_rubric_mismatch" for f in q2_flags)
        and not summary["passed"]
        and summary["flagged_questions"] == 2
        and len(summary["paper_flags"]) >= 1
    )
    return {"ok": ok, "flagged_questions": summary["flagged_questions"], "paper_flags": len(summary["paper_flags"])}


def evaluate_custom_dataset(dataset_dir: Path) -> dict[str, Any]:
    """Evaluate teacher-provided real-paper blind dataset (manifest.json + predictions.json)."""
    manifest_file = dataset_dir / "manifest.json"
    pred_file = dataset_dir / "predictions.json"
    if not manifest_file.is_file():
        raise FileNotFoundError(f"Missing ground-truth manifest: {manifest_file}")
    truths = json.loads(manifest_file.read_text(encoding="utf-8"))
    preds = json.loads(pred_file.read_text(encoding="utf-8")) if pred_file.is_file() else {}
    total_q = 0
    recalled_q = 0
    aligned_q = 0
    score_errs: list[float] = []
    false_auto = 0
    for paper in truths:
        pid = str(paper["id"])
        pred_paper = preds.get(pid) or {}
        pred_by_no = {str(q["question_no"]): q for q in (pred_paper.get("questions") or [])}
        for gt_q in paper.get("questions") or []:
            total_q += 1
            qno = str(gt_q["question_no"])
            pq = pred_by_no.get(qno)
            if pq is not None:
                recalled_q += 1
                aligned_q += 1
                err = abs(float(pq.get("obtained_score", 0.0)) - float(gt_q["expected_score"]))
                score_errs.append(err)
                if err > 0.5 and float(pq.get("confidence", 0.0)) >= 0.85:
                    false_auto += 1
            else:
                score_errs.append(float(gt_q.get("max_score", 0.0)))
    return {
        "papers": len(truths),
        "total_questions": total_q,
        "question_recall": round(recalled_q / max(1, total_q), 4),
        "qno_alignment": round(aligned_q / max(1, total_q), 4),
        "score_mae": round(sum(score_errs) / max(1, len(score_errs)), 4),
        "false_auto_confirms": false_auto,
    }


def run_builtin_benchmark() -> dict[str, Any]:
    omr_res = run_omr_stress_benchmark()
    stem_res = run_stem_blind_grading_benchmark()
    gate_res = run_audit_gate_benchmark()
    ok = (
        omr_res["passed"] == omr_res["total"]
        and omr_res["false_auto_confirms"] == 0
        and stem_res["exact_matches"] == stem_res["total"]
        and stem_res["false_full_credits"] == 0
        and gate_res["ok"]
    )
    return {
        "ok": ok,
        "mode": "builtin_offline_blind_benchmark",
        "omr_stress": omr_res,
        "stem_grading_blind": stem_res,
        "audit_gates": gate_res,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Stranger-paper & degraded-scan blind evaluation harness.")
    ap.add_argument("--dataset-dir", type=str, default="", help="Optional real-paper or fixture manifest folder")
    ap.add_argument("--json-out", type=str, default="", help="Optional atomic JSON output report path")
    mode_grp = ap.add_mutually_exclusive_group()
    mode_grp.add_argument(
        "--gate",
        action="store_true",
        help="Strict blind evaluation gate mode (independent spatial alignment, exit 0=pass, 1=quality fail, 2=data/evidence error)",
    )
    mode_grp.add_argument(
        "--report-only",
        action="store_true",
        help="Explicit alias for legacy report-only mode (default when --gate is omitted)",
    )
    ap.add_argument(
        "--profile",
        choices=("fixture", "release"),
        default=None,
        help="Gate profile (requires --gate): fixture (synthetic regression) or release (real frozen blind set)",
    )
    ap.add_argument(
        "--thresholds",
        type=str,
        default="",
        help="Optional JSON thresholds override file (requires --gate)",
    )
    ap.add_argument(
        "--run-id",
        type=str,
        default="",
        help="Optional evaluation run ID embedded in gate report",
    )
    args = ap.parse_args(argv)

    if args.gate:
        dataset_str = (args.dataset_dir or "").strip()
        if not dataset_str:
            ap.error("--gate requires a non-empty --dataset-dir")
        profile = args.profile or "fixture"
        th_path = Path(args.thresholds) if (args.thresholds or "").strip() else None
        report, exit_code = evaluate_blind_gate(
            Path(dataset_str),
            profile=profile,
            thresholds_path=th_path,
            run_id=args.run_id or None,
        )
        if args.json_out:
            write_json_atomic(Path(args.json_out), report)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return exit_code

    if args.profile is not None or (args.thresholds or "").strip():
        ap.error("--profile and --thresholds require --gate")

    report = evaluate_custom_dataset(Path(args.dataset_dir)) if args.dataset_dir else run_builtin_benchmark()
    if args.json_out:
        write_json_atomic(Path(args.json_out), report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report.get("ok", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
