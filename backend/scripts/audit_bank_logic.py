"""Full-bank structural, placeholder, rubric, grading-key, and Typst-math integrity auditor.

Scans every registered template across all 252 PEP knowledge nodes (multiple seeds per template)
without modifying any database or calling any external API.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import typst

from app.services.grading import evaluate_score
from app.services.paper_scoring import align_scores, verify_scores
from app.services.typeset import (
    _detect_unsubstituted_placeholders,
    latex_to_typst_math,
    tokenize_math_text,
)
from app.services.variants import question_bank_templates


def _check_text_placeholders(text: str) -> list[str]:
    found: list[str] = []
    for kind, content, _disp in tokenize_math_text(str(text or "")):
        if kind == "math":
            found.extend(_detect_unsubstituted_placeholders(content))
    return found


def run_bank_audit(*, seeds: tuple[int, ...] = (11, 37, 73), compile_typst: bool = True) -> dict[str, Any]:
    reg = question_bank_templates()
    total_templates = 0
    total_samples = 0
    issues: list[dict[str, Any]] = []
    unique_math_fragments: dict[tuple[str, bool], str] = {}

    for code, tmpls in sorted(reg.items()):
        for t_idx, tmpl in enumerate(tmpls):
            total_templates += 1
            for seed in seeds:
                total_samples += 1
                rng = random.Random(seed)
                try:
                    raw = tmpl.generator(rng)
                except Exception as exc:
                    issues.append({"code": code, "idx": t_idx, "seed": seed, "error": f"generator raised {type(exc).__name__}: {exc}"})
                    continue
                if not isinstance(raw, dict):
                    issues.append({"code": code, "idx": t_idx, "seed": seed, "error": "generator did not return dict"})
                    continue
                stem = str(raw.get("stem") or "").strip()
                sol = str(raw.get("solution") or "").strip()
                if not stem:
                    issues.append({"code": code, "idx": t_idx, "seed": seed, "error": "empty stem"})
                if not sol:
                    issues.append({"code": code, "idx": t_idx, "seed": seed, "error": "empty solution"})

                # Collect all strings for placeholder & Typst math checks
                texts = [stem, sol]
                choices = raw.get("choices") or []
                if choices:
                    if len(choices) != 4 or len({str(c).strip() for c in choices}) < 4:
                        issues.append({"code": code, "idx": t_idx, "seed": seed, "error": f"invalid choices: {choices!r}"})
                    texts.extend(str(c) for c in choices)
                subs = raw.get("sub_questions") or []
                for sq in subs:
                    if isinstance(sq, dict):
                        texts.append(str(sq.get("prompt") or ""))
                        texts.append(str(sq.get("answer") or ""))

                for txt in texts:
                    ph = _check_text_placeholders(txt)
                    if ph:
                        issues.append({"code": code, "idx": t_idx, "seed": seed, "error": f"unsubstituted placeholder {ph} in {txt[:60]!r}"})
                    for kind, content, is_disp in tokenize_math_text(txt):
                        if kind == "math":
                            unique_math_fragments.setdefault((content, is_disp), f"{code}[{t_idx}]")

                # Verify score & rubric alignment on normalized item copy
                item = dict(raw)
                item.setdefault("code", code)
                item.setdefault("node", 1)
                if "points" not in item:
                    item["points"] = sum(int(s.get("points") or 1) for s in subs) if subs else (6 if tmpl.question_style == "multi_choice" else 5)
                if "kind" not in item:
                    if choices:
                        item["kind"] = "choice"
                    elif tmpl.question_style == "experiment":
                        item["kind"] = "multi_blank"
                    elif tmpl.question_style == "essay_multi_part":
                        item["kind"] = "manual"
                    else:
                        item["kind"] = str(raw.get("answer_kind") or "number")
                item.setdefault("question_kind", tmpl.question_style)
                try:
                    aligned = align_scores([item])
                    verify_scores(aligned)
                except Exception as exc:
                    issues.append({"code": code, "idx": t_idx, "seed": seed, "error": f"score/rubric mismatch: {exc}"})

                # Self-grading sanity check on auto-graded templates (multi_choice & experiment)
                if tmpl.question_style == "multi_choice" and choices and raw.get("key"):
                    res = evaluate_score(aligned[0], str(raw["key"]), max_points=6)
                    if not res["correct"] or res["score"] != 6.0:
                        issues.append({"code": code, "idx": t_idx, "seed": seed, "error": f"multi_choice self-grade failed: {res}"})
                elif tmpl.question_style == "experiment" and subs:
                    def _sample_sub_ans(s: dict) -> str:
                        val = str(s.get("answer") if s.get("answer") is not None else s.get("key", ""))
                        if (s.get("kind") or s.get("answer_kind") or "text") == "text" and "|" in val:
                            return val.split("|", 1)[0].strip()
                        return val

                    ans = " || ".join(_sample_sub_ans(s) for s in subs)
                    pts = float(aligned[0]["points"])
                    res = evaluate_score(aligned[0], ans, max_points=pts)
                    if not res["correct"] or abs(res["score"] - pts) > 1e-6:
                        issues.append({"code": code, "idx": t_idx, "seed": seed, "error": f"experiment self-grade failed: {res}"})

    # Batch-compile EVERY unique math fragment in Typst math environment (binary search if any fails)
    typst_failures: list[dict[str, Any]] = []
    if compile_typst and unique_math_fragments:
        items_list = list(unique_math_fragments.items())
        with tempfile.TemporaryDirectory() as td:
            probe_file = Path(td) / "probe.typ"

            def _compile_batch(batch: list[tuple[tuple[str, bool], str]]) -> bool:
                lines = [
                    '#set text(font: ("SimSun", "Songti SC", "Microsoft YaHei", "Noto Sans CJK SC"), size: 10pt)',
                    "#set page(width: 210mm, height: auto, margin: 10mm)",
                ]
                for (content, is_disp), _loc in batch:
                    tm = latex_to_typst_math(content)
                    if not tm:
                        continue
                    lines.append(f"[$ {tm} $]" if is_disp else f"[${tm}$]")
                probe_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
                try:
                    typst.compile(str(probe_file))
                    return True
                except typst.TypstError:
                    return False

            def _bisect(batch: list[tuple[tuple[str, bool], str]]) -> None:
                if not batch or _compile_batch(batch):
                    return
                if len(batch) == 1:
                    (content, is_disp), loc = batch[0]
                    typst_failures.append({"loc": loc, "latex": content, "typst": latex_to_typst_math(content)})
                    return
                mid = len(batch) // 2
                _bisect(batch[:mid])
                _bisect(batch[mid:])

            # Chunk in groups of 250 for fast compilation
            for start in range(0, len(items_list), 250):
                _bisect(items_list[start : start + 250])

    return {
        "nodes": len(reg),
        "templates": total_templates,
        "samples_checked": total_samples,
        "unique_math_fragments": len(unique_math_fragments),
        "structural_issues_count": len(issues),
        "typst_failures_count": len(typst_failures),
        "issues": issues[:50],
        "typst_failures": typst_failures[:50],
        "ok": len(issues) == 0 and len(typst_failures) == 0,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit all 252-node question bank templates.")
    ap.add_argument("--json-out", type=str, default="")
    ap.add_argument("--skip-typst", action="store_true")
    args = ap.parse_args()
    report = run_bank_audit(compile_typst=not args.skip_typst)
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k not in ("issues", "typst_failures")}, ensure_ascii=False))
    if not report["ok"]:
        print("ISSUES:", json.dumps(report["issues"][:10], ensure_ascii=False))
        print("TYPST_FAILURES:", json.dumps(report["typst_failures"][:10], ensure_ascii=False))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
