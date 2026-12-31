"""Scoring invariants shared by creation, revision, dispatch and grading."""
from copy import deepcopy
from fractions import Fraction
from math import isfinite
import re

from fastapi import HTTPException

from app.services.question_bank.common import sub_rubric, split_points


def _steps(raw, points):
    if not isinstance(raw, list) or any(
        not isinstance(step, dict) or not isinstance(step.get("name"), str) or not step["name"].strip()
        or type(step.get("points")) not in (float, int) or not isfinite(step["points"]) or step["points"] <= 0
        for step in raw
    ):
        raise HTTPException(422, "请检查解答题的采分点名称及分值")
    if raw and sum(step["points"] for step in raw) == points:
        return [dict(name=s["name"], points=s["points"]) for s in raw]
    return sub_rubric(points, raw)


_MATH_SPAN_RE = re.compile(r"(\$[^$\n]+\$)")


def _clip_math_safe(text: str, limit: int) -> str:
    """Truncate text near ``limit`` without ever slicing inside a ``$...$`` LaTeX span."""
    raw = str(text or "").strip()
    if len(raw) <= limit:
        return raw
    parts = _MATH_SPAN_RE.split(raw)
    out: list[str] = []
    acc = 0
    for tok in parts:
        if not tok:
            continue
        is_math = len(tok) >= 2 and tok.startswith("$") and tok.endswith("$")
        if is_math:
            # Never split a LaTeX math span; allow modest overflow to keep formula intact,
            # or stop cleanly before it if we already have prefix text.
            if acc + len(tok) <= limit + 40 or acc == 0:
                out.append(tok)
                acc += len(tok)
            else:
                break
        else:
            rem = limit - acc
            if rem <= 0:
                break
            if len(tok) <= rem:
                out.append(tok)
                acc += len(tok)
            else:
                out.append(tok[:rem].rstrip())
                acc = limit
                break
    return "".join(out).strip()


def _sub_blank_rubric_name(idx: int, part: dict) -> str:
    label = str(part.get("label") or f"({idx})").strip()
    prompt = " ".join(str(part.get("prompt") or "").split())
    ans = str(part.get("answer") or part.get("key") or "").strip()
    unit = str(part.get("unit") or "").strip()
    ans_txt = f"{ans} {unit}".strip() if ans else ""
    if prompt and ans_txt:
        return _clip_math_safe(f"{label} {_clip_math_safe(prompt, 64)}（答：{_clip_math_safe(ans_txt, 32)}）", 180)
    if ans_txt:
        return _clip_math_safe(f"{label} 正确填写：{_clip_math_safe(ans_txt, 48)}", 180)
    if prompt:
        return _clip_math_safe(f"{label} {_clip_math_safe(prompt, 72)}", 180)
    return f"{label} 填空正确"


def _build_flat_sub_rubric(parts: list[dict]) -> list[dict]:
    """Derive top-level display rubric from already-validated sub-questions without altering any part points."""
    flat: list[dict] = []
    for idx_p, part in enumerate(parts, 1):
        if part.get("rubric"):
            for step in part["rubric"]:
                flat.append(
                    {
                        "name": _clip_math_safe(f"{part.get('label', '')} {step['name']}".strip(), 180),
                        "points": step["points"],
                    }
                )
        else:
            flat.append(
                {
                    "name": _sub_blank_rubric_name(idx_p, part),
                    "points": int(part["points"]) if int(part["points"]) == part["points"] else part["points"],
                }
            )
    return flat


def _valid_rubric_rows(rows: object, total: object) -> bool:
    if not isinstance(rows, list) or not rows:
        return False
    if type(total) not in (int, float) or not isfinite(total) or total <= 0:
        return False
    acc = 0.0
    for step in rows:
        if not isinstance(step, dict):
            return False
        w = step.get("points")
        if type(w) not in (int, float) or not isfinite(w) or w <= 0:
            return False
        acc += w
    return acc == total


def _align_single_item_rubric(item: dict, pts: int) -> None:
    """Align top-level rubric of a single-part item strictly to ``pts``."""
    if item.get("choices"):
        if item.get("question_kind") == "multi_choice":
            item["rubric"] = [
                {"name": f"全部选对得 {pts} 分，少选且无错选按规则得部分分，有错选得 0 分", "points": pts}
            ]
        else:
            item["rubric"] = [
                {"name": f"选对唯一正确选项得 {pts} 分，错选或不选得 0 分", "points": pts}
            ]
        return
    raw_rubric = item.get("rubric")
    if raw_rubric or item.get("kind") == "manual":
        try:
            item["rubric"] = _steps(raw_rubric or [], pts)
        except HTTPException:
            item["rubric"] = [{"name": "写出正确表达式与答案", "points": pts}]


def align_scores(items: list[dict]) -> list[dict]:
    """Never mutate the JSON loaded from an existing paper or its history."""
    out = deepcopy(items)
    for i, item in enumerate(out, 1):
        parts = item.get("sub_questions") or []
        is_structured = bool(parts) or item.get("kind") == "manual"
        pts = item.get("points")
        if is_structured:
            if type(pts) not in (float, int) or not isfinite(pts) or pts < 1 or int(pts) != pts:
                raise HTTPException(422, f"第 {i} 题满分须为正整数")
            pts_int = int(pts)
            if not isinstance(parts, list) or len(parts) > pts_int or any(not isinstance(q, dict) for q in parts):
                raise HTTPException(422, f"第 {i} 题需要为每个小问保留至少 1 分")
            if parts:
                weights = [p.get("points", 1) for p in parts]
                if any(type(w) not in (float, int) or not isfinite(w) or w <= 0 for w in weights):
                    raise HTTPException(422, f"第 {i} 题小问分值不合法")
                for part, value in zip(parts, split_points(pts_int, weights)):
                    part["points"] = value
                    if part.get("rubric") or item.get("kind") == "manual":
                        part["rubric"] = _steps(part.get("rubric") or [], value)
                # Always derive top-level rubric from aligned sub-questions so PDF/Word keys,
                # answer sheets, and auto-grading share one exact point source of truth.
                item["rubric"] = _build_flat_sub_rubric(parts)
            else:
                item["rubric"] = _steps(item.get("rubric") or [], pts_int)
        elif type(pts) in (float, int) and isfinite(pts) and pts >= 1 and int(pts) == pts:
            _align_single_item_rubric(item, int(pts))
    return out


def prepare_persisted_items(items: list[dict]) -> list[dict]:
    """Read-only compatibility adapter for legacy persisted papers/drafts during submit or dispatch.

    - Never mutates the caller's list or persisted DB JSON.
    - NEVER auto-rescales manual rubrics, sub-question points, or sub-step rubrics; any real scoring
      conflict still raises HTTP 409 via strict ``verify_scores``.
    - Only rebuilds mismatched top-level display ``rubric`` on auto-graded items whose true scoring
      fields (points, sub_questions, nested rubrics) are already strictly valid.
    """
    out = deepcopy(items)
    for item in out:
        if not isinstance(item, dict):
            continue
        if item.get("kind") == "manual":
            # Manual items rely directly on rubric for teacher scoring: never auto-repair.
            continue
        pts = item.get("points")
        pts_valid_int = type(pts) in (int, float) and isfinite(pts) and pts >= 1 and int(pts) == pts
        parts = item.get("sub_questions")
        if parts:
            # Auto-graded multi_blank / experiment: ONLY repair missing/mismatched top-level display rubric
            # when sub-question points & any nested sub-rubrics are ALREADY strictly valid.
            if not pts_valid_int or not isinstance(parts, list) or any(not isinstance(q, dict) for q in parts):
                continue
            part_pts = [q.get("points") for q in parts]
            if any(type(w) not in (int, float) or not isfinite(w) or w <= 0 for w in part_pts):
                continue
            if sum(part_pts) != pts:
                continue
            nested_ok = all(
                _valid_rubric_rows(q["rubric"], q.get("points"))
                for q in parts
                if q.get("rubric")
            )
            if not nested_ok:
                continue
            if not _valid_rubric_rows(item.get("rubric"), pts):
                item["rubric"] = _build_flat_sub_rubric(parts)
        elif pts_valid_int and item.get("rubric") and not _valid_rubric_rows(item.get("rubric"), pts):
            # Auto-graded single item (choice / blank / formula / reaction / interval): rebuild top-level display rubric only.
            _align_single_item_rubric(item, int(pts))
    verify_scores(out)
    return out


def aligned_rubric_for_display(item: dict) -> list[dict]:
    """Return a display-ready rubric whose point sum strictly matches ``item['points']``."""
    pts = item.get("points")
    raw = item.get("rubric") or []
    parts = item.get("sub_questions") or []
    if type(pts) in (int, float) and isfinite(pts) and pts >= 1 and int(pts) == pts:
        pts_int = int(pts)
        # If sub_questions exist, verify both total sum AND step/part alignment
        if parts:
            try:
                aligned = align_scores([item])[0]
                return aligned.get("rubric") or []
            except HTTPException:
                pass
        elif raw and all(
            isinstance(s, dict) and type(s.get("points")) in (int, float) and isfinite(s["points"]) and s["points"] > 0
            for s in raw
        ) and sum(s["points"] for s in raw) == pts_int:
            return raw
        else:
            try:
                aligned = align_scores([item])[0]
                return aligned.get("rubric") or []
            except HTTPException:
                pass
    return raw


_SP10_E_RE = re.compile(r"E\s*=\s*([0-9]+(?:\.[0-9]+)?)")
_SP10_R_RE = re.compile(r"(?<![A-Za-z0-9_])r\s*=\s*([0-9]+(?:\.[0-9]+)?)")
_SP10_R0_RE = re.compile(r"R_0\s*=\s*([0-9]+(?:\.[0-9]+)?)")
_SP10_CHOICE_P_RE = re.compile(r"最大值(?:为)?\s*\$?\s*([0-9]+(?:\.[0-9]+)?)\s*(?:\\text\{\s*W\s*\}|W)")

_SP01_D_RE = re.compile(r"d\s*=\s*([0-9]+(?:\.[0-9]+)?)\s*(?:\\text\{\s*cm\s*\}|cm)")
_SP01_L_RE = re.compile(r"L\s*=\s*([0-9]+(?:\.[0-9]+)?)\s*(?:\\text\{\s*m\s*\}|m)")
_SP01_T1_RE = re.compile(r"t_1\s*=\s*([0-9]+(?:\.[0-9]+)?)\s*(?:\\text\{\s*s\s*\}|s)")
_SP01_T2_RE = re.compile(r"t_2\s*=\s*([0-9]+(?:\.[0-9]+)?)\s*(?:\\text\{\s*s\s*\}|s)")


def _norm_choice_key(raw: str) -> str:
    return "".join(sorted(set(re.sub(r"[^A-D]", "", str(raw or "").upper()))))


def _nonempty_key_str(val: object) -> str:
    """Convert a standard answer key to stripped string without treating numeric 0 as empty."""
    if val is None:
        return ""
    return str(val).strip()


def _parse_choice_key_strict(raw_key: str) -> str | None:
    """Strip ONLY benign choice separators (preserving invalid letters & duplicates for strict validation)."""
    s = re.sub(
        r"^(?:(?:参考)?答案(?:是|为|选)?|选项(?:是|为)?|故选|应选|当选|选择|全选|选填|选|为|是)[:：\s]*",
        "",
        str(raw_key or "").strip().upper(),
    )
    # Fullwidth ASCII A-Z -> ASCII A-Z
    s = "".join(chr(ord(ch) - 0xFEE0) if 0xFF21 <= ord(ch) <= 0xFF3A else ch for ch in s)
    s = re.sub(r"[\s,，、;；.。()（）\[\]【】和与及]+", "", s)
    return s or None


def _validate_single_auto_key(
    item: dict,
    *,
    require_choices_for_dispatch: bool,
    parent_stem: str = "",
    parent_item: dict | None = None,
    blank_index: int | None = None,
) -> tuple[str, str] | None:
    """Validate one auto-graded item (or sub-blank) using pure parsers — zero DB/network/evaluate_score calls."""
    from app.services.grading import (
        _compare_formula,
        _reaction_multiple_policy,
        _reduced_reaction_species,
        interval,
        polynomial,
        reaction_with_condition,
    )
    from app.services.variants import choice_identity, parse_standard_numeric

    kind = item.get("kind") or ("choice" if item.get("choices") else "number")
    qk = item.get("question_kind") or ""
    if kind == "manual" or kind == "open_constraint" or item.get("open_constraints"):
        return None

    key_raw = item.get("key")
    if key_raw is None and "answer" in item:
        key_raw = item.get("answer")
    key_str = _nonempty_key_str(key_raw)
    if not key_str:
        return ("invalid_key", "缺少标准答案")

    if kind == "choice" or qk in ("single_choice", "multi_choice"):
        choices = item.get("choices")
        has_choices_list = isinstance(choices, list) and len(choices) > 0
        if require_choices_for_dispatch or has_choices_list:
            if not isinstance(choices, list) or len(choices) < 2:
                return ("invalid_key", "选择题至少需要 2 个非空且不重复的选项")
            cleaned_opts = [str(c).strip() if c is not None else "" for c in choices]
            if any(not opt for opt in cleaned_opts):
                return ("invalid_key", "选择题存在空白选项")
            if len(set(cleaned_opts)) != len(cleaned_opts) or len(set(map(choice_identity, cleaned_opts))) != len(cleaned_opts):
                return ("invalid_key", "选择题存在重复选项")
            valid_letters = "ABCDEFGH"[: len(cleaned_opts)]
        else:
            valid_letters = "ABCD"

        seq = _parse_choice_key_strict(key_str)
        if not seq:
            return ("invalid_key", "选择题标准答案为空")
        if any(ch not in valid_letters for ch in seq):
            return ("invalid_key", f"选择题标准答案「{key_str}」超出有效选项范围（{valid_letters[0]}~{valid_letters[-1]}）")
        if len(set(seq)) != len(seq):
            return ("invalid_key", f"选择题标准答案「{key_str}」包含重复选项")
        if qk == "single_choice" and len(seq) != 1:
            return ("invalid_key", f"单选题标准答案「{key_str}」只能包含 1 个有效选项")
        if qk == "multi_choice" and len(seq) < 2:
            return ("invalid_key", f"多选题标准答案「{key_str}」至少需要 2 个不同选项")
        return None

    if kind == "number":
        unit_str = str(item.get("unit") or "").strip()
        try:
            parse_standard_numeric(key_raw, unit_str)
        except Exception as exc:
            detail = str(exc).strip()
            return ("invalid_key", detail or f"数值标准答案「{key_str}」无法解析或与单位「{unit_str}」量纲不匹配")
        return None

    if kind == "text":
        if any(not part.strip() for part in key_str.split("|")):
            return ("invalid_key", "短答题同义标准答案包含空白项")
        return None

    if kind == "interval":
        try:
            interval(key_str)
        except Exception:
            return ("invalid_key", f"区间标准答案「{key_str}」格式无效")
        return None

    if kind == "polynomial":
        try:
            polynomial(key_str)
        except Exception:
            return ("invalid_key", f"多项式标准答案「{key_str}」格式无效")
        return None

    if kind == "formula":
        try:
            ok = _compare_formula(key_str, key_str, physics=item.get("subject") in (None, "physics"))
            if ok is False:
                return ("invalid_key", f"公式标准答案「{key_str}」格式无效")
        except Exception:
            return ("invalid_key", f"公式标准答案「{key_str}」格式无效")
        return None

    if kind == "reaction":
        try:
            k_spec, _ = reaction_with_condition(key_str)
        except Exception as exc:
            return ("invalid_key", f"化学方程式标准答案无效：{exc or '格式或守恒不成立'}")
        stem_str = str(item.get("stem") or item.get("prompt") or "")
        if parent_item is not None and blank_index is not None:
            from app.services.grading import resolve_multi_blank_reaction_policies

            subs = list(parent_item.get("sub_questions") or [])
            policies = resolve_multi_blank_reaction_policies(parent_stem, subs, parent_item)
            eff_pol = policies[blank_index - 1] if 1 <= blank_index <= len(policies) else _reaction_multiple_policy(stem_str, item)
            if eff_pol == "conflict":
                return ("chemistry_rule_conflict", "化学方程式最简比/倍数规则存在自相矛盾")
        else:
            eff_pol = _reaction_multiple_policy(stem_str, item)
            if eff_pol == "conflict":
                return ("chemistry_rule_conflict", "化学方程式最简比/倍数规则存在自相矛盾")
        if eff_pol != "allow" and k_spec != _reduced_reaction_species(k_spec):
            return ("invalid_key", "化学方程式标准答案未化为最简整数比（当前未允许整体倍数）")
        return None

    return None


def validate_item_key_detail(
    item: dict,
    *,
    require_choices_for_dispatch: bool = True,
) -> tuple[str, str] | None:
    """Single authoritative read-only validator shared by save, dispatch, legacy detection, and evaluate_score.

    Returns ``(reason_code, detail_message)`` if invalid, or ``None`` if valid.
    """
    if not isinstance(item, dict):
        return ("invalid_key", "题目数据格式异常")
    kind = item.get("kind") or ("choice" if item.get("choices") else "number")
    qk = item.get("question_kind") or ""
    if kind == "manual" or kind == "open_constraint" or item.get("open_constraints"):
        return None

    subs = item.get("sub_questions") or []
    is_compound = kind in ("multi_blank", "experiment") or qk in ("multi_blank", "experiment") or bool(subs)
    if is_compound:
        if not isinstance(subs, list) or not subs:
            return ("invalid_key", "复合填空或实验题缺少子空及标准答案")
        parent_stem = str(item.get("stem") or "")
        for idx, sub in enumerate(subs, 1):
            if not isinstance(sub, dict):
                return ("invalid_key", f"第 {idx} 空格式异常")
            if sub.get("kind") == "manual":
                continue
            sub_issue = _validate_single_auto_key(
                sub,
                require_choices_for_dispatch=require_choices_for_dispatch,
                parent_stem=parent_stem,
                parent_item=item,
                blank_index=idx,
            )
            if sub_issue is not None:
                return (sub_issue[0], f"第 {idx} 空{sub_issue[1]}")
        return None

    return _validate_single_auto_key(item, require_choices_for_dispatch=require_choices_for_dispatch)


def find_legacy_defect_reason(item: dict) -> str | None:
    """Detect known historical pre-fix persisted items (e.g. SP-10 truncated power, SP-01 rounded photogate).

    Pure, read-only check verified strictly against printed stem/choice parameters (zero false positives on healthy
    same-family items).
    """
    if not isinstance(item, dict):
        return None
    stem = str(item.get("stem") or "")
    choices = item.get("choices") or []
    subs = item.get("sub_questions") or []

    # Known legacy defect 1: pre-v1.2.4-fix SP-10 circuit multi-choice truncated P_Rm (e.g. 4.5W -> 4W, 13.5W -> 13W)
    if len(choices) >= 2 and "平行板电容器" in stem and "滑动变阻器" in stem:
        m_e = _SP10_E_RE.search(stem)
        m_r = _SP10_R_RE.search(stem)
        m_r0 = _SP10_R0_RE.search(stem)
        m_p = _SP10_CHOICE_P_RE.search(str(choices[1] or ""))
        norm_k = _norm_choice_key(str(item.get("key") or ""))
        if m_e and m_r and m_r0 and m_p and "B" in norm_k:
            try:
                e_val = Fraction(m_e.group(1))
                r_val = Fraction(m_r.group(1))
                r0_val = Fraction(m_r0.group(1))
                p_printed = Fraction(m_p.group(1))
                if (r_val + r0_val) > 0:
                    p_exact = (e_val * e_val) / (4 * (r_val + r0_val))
                    if abs(p_printed - p_exact) > Fraction(1, 100):
                        return "历史版本电路多选题 B 选项最大功率数值与参考答案存在误差（已保留原卷），请教师复核更正"
            except (ValueError, ZeroDivisionError):
                pass

    # Known legacy defect 2: pre-v1.2.4-fix SP-01 photogate lab rounded t2/v2/a inconsistently with printed readings
    if isinstance(subs, list) and len(subs) >= 3 and "两个光电门" in stem:
        m_d = _SP01_D_RE.search(stem)
        m_l = _SP01_L_RE.search(stem)
        m_t1 = _SP01_T1_RE.search(stem)
        m_t2 = _SP01_T2_RE.search(stem)
        if m_d and m_l and m_t1 and m_t2:
            try:
                d_m = Fraction(m_d.group(1)) / 100
                l_m = Fraction(m_l.group(1))
                t1 = Fraction(m_t1.group(1))
                t2 = Fraction(m_t2.group(1))
                if t1 > 0 and t2 > 0 and l_m > 0:
                    v1_exact = d_m / t1
                    v2_exact = d_m / t2
                    a_exact = (v2_exact * v2_exact - v1_exact * v1_exact) / (2 * l_m)
                    stored_raw = [
                        _nonempty_key_str(
                            subs[idx].get("answer") if subs[idx].get("answer") is not None else subs[idx].get("key")
                        )
                        for idx in range(3)
                    ]
                    stored_vals = [Fraction(s) for s in stored_raw]
                    if any(abs(sv - ex) > Fraction(1, 200) for sv, ex in zip(stored_vals, (v1_exact, v2_exact, a_exact))):
                        return "历史版本光电门实验题参考答案与题干读数存在舍入偏差（已保留原卷），请教师复核更正"
            except (ValueError, ZeroDivisionError):
                pass

    return None


def find_corrupt_auto_item_reason(item: dict) -> str | None:
    """Detect auto-graded items that cannot safely be auto-scored (invalid key/options or known legacy answer defects).

    - Pure, read-only check; never mutates the item or persisted paper revision/manifest.
    - Healthy items of the same family return ``None`` and continue auto-grading normally.
    """
    key_issue = validate_item_key_detail(item, require_choices_for_dispatch=True)
    if key_issue is not None:
        return f"{key_issue[1]}，无法自动评分，已转交教师复核"
    return find_legacy_defect_reason(item)


def validate_auto_item_keys(items: list[dict], *, reject_legacy_defects: bool = False) -> None:
    """Validate that every auto-graded item (and sub-blank) has a valid standard answer before save or dispatch."""
    for i, item in enumerate(items, 1):
        key_issue = validate_item_key_detail(item, require_choices_for_dispatch=True)
        if key_issue is not None:
            raise HTTPException(422, f"第 {i} 题{key_issue[1]}，请修正后再保存或派发")
        if reject_legacy_defects:
            legacy_reason = find_legacy_defect_reason(item)
            if legacy_reason is not None:
                raise HTTPException(409, f"第 {i} 题存在历史参考答案异常，请换题或修正后再派发：{legacy_reason}")


def verify_scores(items):
    for i, item in enumerate(items, 1):
        parts = item.get("sub_questions") or []
        groups = [(parts, item.get("points"))] if parts else []
        if item.get("kind") == "manual" or parts:
            groups.append((item.get("rubric") or [], item.get("points")))
        elif item.get("rubric") and item.get("points") is not None:
            groups.append((item.get("rubric") or [], item.get("points")))
        groups.extend((p["rubric"], p.get("points")) for p in parts if p.get("rubric"))
        for rows, total in groups:
            weights = [s.get("points") for s in rows]
            if (not rows or any(type(w) not in (int, float) or not isfinite(w) or w <= 0 for w in weights)
                    or sum(weights) != total):
                raise HTTPException(409, f"第 {i} 题采分点或小问与满分不符，请教师重新保存分值后再继续")


def inconsistent_rubric(sub):
    if sub.parser_provider != "rubric":
        return []
    return [q for q in sub.questions if q.evidence and
            sum(h["points"] for h in q.evidence.hits) != q.max_score]


def reset_inconsistent_rubric(sub):
    """Only called after an explicit teacher decision on a pending submission."""
    if sub.status != "review_needed":
        raise HTTPException(409, "已确认的成绩需先重开复核")
    audit = []
    for question in inconsistent_rubric(sub):
        hits = question.evidence.hits
        points = question.max_score
        if not hits or points <= 0 or int(points) != points:
            raise HTTPException(422, "原始评分标准不完整，无法按比例重分")
        steps = _steps(hits, int(points))
        audit.append({"question": question.id, "before": [h["points"] for h in hits],
                      "after": [step["points"] for step in steps], "previous_score": question.obtained_score})
        question.evidence.hits = [dict(step, status="pending", score=0, evidence="") for step in steps]
        question.teacher_verified = False
        question.obtained_score = 0
        question.is_correct = False
        question.confidence = 0
        question.error_type = "待阅卷"
    if not audit:
        raise HTTPException(409, "当前没有需要重新分配的采分点")
    sub.total_obtained = round(sum(q.obtained_score for q in sub.questions), 2)
    return audit


def needs_approval(item: dict) -> bool:
    return bool(item.get("needs_teacher_review")) or (
        str(item.get("provider") or "").startswith(("agent:", "ai-verified:", "ai-innovation:"))
        and not item.get("teacher_approved")
    )
