"""Generate and validate alternative items without accessing HTTP routes."""
import random

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.entities import KnowledgeNode
from app.models.learning import TeacherQuestionBankItem
from app.services.diagrams import build_question_figure, resolve_figure_spec
from app.services.paper_items import _tier_band
from app.services.variants import (
    _format_innovation_entry, _scale_rubric, _scale_sub_questions, book_of,
    choice_identity, generate, same_numeric_template, stem_family,
)


def _generate_single_item(
    node: KnowledgeNode,
    tier: str | None,
    like: dict,
    *,
    exclude_stems: set[str] | None = None,
    allow_basic_structured: bool = False,
    accept_stem=None,
) -> dict:
    """Generate one replacement item matching the old item's 题型/分值 while avoiding excluded stems."""
    band = _tier_band(tier)
    points = int(like.get("points") or 5)
    qk = like.get("question_kind")
    is_mc = qk == "multi_choice"
    is_exp = qk == "experiment" or like.get("kind") == "multi_blank"
    is_essay = like.get("kind") == "manual" or qk == "essay_multi_part"
    is_text = like.get("kind") == "text"

    kw = dict(
        exclude_stems=exclude_stems,
        explicit_points=[points],
        allow_basic_structured=allow_basic_structured,
        accept_stem=accept_stem,
    )
    if is_mc:
        sec = [{"slot": "choice", "title": "多项选择与综合辨析", "note": "", "count": 1, "points": [points]}]
        item = generate([(node, band)], band, True, total_score=points, section_specs=sec, **kw)[0]
    elif is_exp:
        sec = [{"slot": "blank", "title": "实验探究题", "note": "", "count": 1, "points": [points]}]
        item = generate([(node, band)], band, False, total_score=points, section_specs=sec, **kw)[0]
    elif is_essay:
        sec = [{"slot": "essay", "title": "解答题", "note": "", "count": 1, "points": [points]}]
        item = generate([(node, band)], band, False, total_score=points, section_specs=sec, **kw)[0]
    elif tier != "basic" and is_text:
        sec = [{"slot": "blank", "title": "填空题", "note": "", "count": 1, "points": [points]}]
        item = generate([(node, band)], band, False, total_score=points, section_specs=sec, **kw)[0]
    elif like.get("choices") and not is_mc:
        item = generate([(node, band)], band, True, **kw)[0]
        item["kind"] = "choice"
    else:
        item = generate([(node, band)], band, False, **kw)[0]
        if not is_text:
            item["kind"] = "number"
    item["points"] = points
    item["book"] = book_of(node)
    if tier:
        item["tier"] = tier
    if not item.get("kind"):
        item["kind"] = "number"
    for k in ("section", "section_note", "duration_min", "exam_tag"):
        if like.get(k) is not None:
            item[k] = like[k]
    return item


def _is_replacement_compatible(cand: dict | None, old: dict, paper_stem_keys: set[str]) -> bool:
    """Validate freshness against ALL paper stems, unique options, and question-style compatibility."""
    if not cand or not str(cand.get("stem", "")).strip():
        return False
    if stem_family(cand["stem"]) in paper_stem_keys:
        return False
    opts = cand.get("choices") or []
    if opts and len(set(map(choice_identity, opts))) != len(opts):
        return False
    old_qk = old.get("question_kind")
    cand_qk = cand.get("question_kind")
    if old_qk == "multi_choice":
        return cand_qk == "multi_choice" and len(opts) >= 4
    if old.get("choices"):
        return (len(opts) == 4 and cand_qk in ("single_choice", None)
                and cand.get("key") in ("A", "B", "C", "D"))
    if old.get("kind") == "multi_blank" or old_qk in ("experiment", "multi_blank"):
        return bool(cand.get("sub_questions")) and cand.get("kind") == "multi_blank" and cand_qk == old_qk
    if old.get("kind") == "manual" and cand.get("kind") != "manual":
        return False
    if not old.get("sub_questions") and cand.get("sub_questions"):
        return False
    if old.get("sub_questions"):
        if not cand.get("sub_questions"):
            return False
        if old.get("kind") == "manual":
            return cand.get("kind") == "manual" or cand_qk == "essay_multi_part"
        return True
    if opts:
        return False
    if old.get("kind") in ("number", "text", "formula", "reaction"):
        return old["kind"] == cand.get("kind", "number")
    return True


def _format_original_row(row: dict, node: KnowledgeNode, old: dict, rng: random.Random) -> dict:
    """Convert one verified 理析原创 row into a full paper item matching slot points and metadata."""
    points = int(old.get("points") or row.get("points") or 5)
    qk = row.get("question_kind") or ("single_choice" if row.get("choices") else "essay_multi_part")
    item: dict = {
        "node": node.id,
        "code": node.code,
        "name": node.name,
        "module": node.module,
        "book": book_of(node),
        "stem": row["stem"],
        "unit": str(row.get("unit") or ""),
        "solution": str(row.get("solution") or ""),
        "question_kind": qk,
        "points": points,
        "verified": True,
        "choices": list(row.get("choices") or []),
        "key": str(row.get("key") or ""),
        "rubric": list(row.get("rubric") or []),
    }
    if qk == "essay_multi_part" or row.get("sub_questions"):
        subs = _scale_sub_questions(row.get("sub_questions") or [], points)
        item["kind"] = "manual"
        item["key"] = ""
        item["sub_questions"] = subs
        item["rubric"] = [
            {"name": f"{s.get('label', '')} {r['name']}".strip()[:120], "points": int(r["points"])}
            for s in subs
            for r in (s.get("rubric") or [])
        ]
    elif item["choices"]:
        # Shuffle choices while preserving correct key
        if item["key"] in ("A", "B", "C", "D") and len(item["choices"]) == 4:
            correct_text = item["choices"]["ABCD".index(item["key"])]
            shuffled = list(item["choices"])
            rng.shuffle(shuffled)
            item["choices"] = shuffled
            item["key"] = "ABCD"[shuffled.index(correct_text)]
        item["kind"] = "choice"
    else:
        item["kind"] = "number"
    fspec = resolve_figure_spec(node.code, item["stem"])
    if fspec:
        fig = build_question_figure(node.code, item["stem"], figure_spec=fspec)
        if fig:
            item["figure_spec"] = fspec
            item["figure_svg"], item["figure_caption"] = fig
    return item


def _pick_same_node_replacement(
    db: Session,
    p,
    node: KnowledgeNode,
    tier: str,
    old: dict,
    paper_stems: set[str],
    paper_stem_keys: set[str],
    include_open_bank: bool = False,
) -> dict | None:
    """Multi-source strictly same-node replacement avoiding EVERY stem currently on the paper."""
    from app.services.question_bank.concept_checks import APPLIED, CHECKS
    from app.services.question_bank.innovation_bank import list_innovation_pool
    from app.services.question_bank.junior_cases import CASES as JUNIOR_CASES, COUNT as JUNIOR_COUNT
    from app.services.question_bank.science_caps import junior_row, review_rows

    rng = random.Random()
    points = int(old.get("points") or 5)

    def try_innovation() -> dict | None:
        if old.get("question_kind") == "multi_choice":
            return None
        inn_pool = [r for r in list_innovation_pool(stage=node.stage, subject=node.subject) if r[2] == node.code]
        if not inn_pool:
            return None
        rng.shuffle(inn_pool)
        for _, _, _, _, fn in inn_pool:
            for attempt in range(6):
                try:
                    raw_inn = dict(fn(random.Random(rng.randint(1, 10**7))))
                    cand = _format_innovation_entry(raw_inn, old, node, seed_idx=rng.randint(1, 10**6) + attempt)
                except Exception:
                    continue
                if _is_replacement_compatible(cand, old, paper_stem_keys):
                    return cand
        return None

    def try_structured(tiers_to_try: list[str], allow_basic_struct: bool) -> dict | None:
        for t_cand in tiers_to_try:
            for _ in range(4):
                try:
                    cand = _generate_single_item(
                        node,
                        t_cand,
                        old,
                        exclude_stems=paper_stems,
                        allow_basic_structured=allow_basic_struct,
                        accept_stem=lambda stem: stem_family(stem) not in paper_stem_keys,
                    )
                except ValueError:
                    break
                if _is_replacement_compatible(cand, old, paper_stem_keys):
                    return cand
        return None

    def try_original_verified() -> dict | None:
        if old.get("question_kind") == "multi_choice":
            return None
        # 1) Junior science 200-variant original verified multi-part cases
        if old.get("sub_questions") and node.code in JUNIOR_CASES:
            sample_nums = rng.sample(range(1, JUNIOR_COUNT + 1), min(24, JUNIOR_COUNT))
            for num in sample_nums:
                row = junior_row(node.code, num)
                cand = _format_original_row(row, node, old, rng)
                if _is_replacement_compatible(cand, old, paper_stem_keys):
                    return cand
        # 2) Original verified capstone review rows (LX / LI / LJ)
        if old.get("sub_questions"):
            matching_rows = [r for r in review_rows() if r.get("code") == node.code]
            rng.shuffle(matching_rows)
            for row in matching_rows:
                cand = _format_original_row(row, node, old, rng)
                if _is_replacement_compatible(cand, old, paper_stem_keys):
                    return cand
        # 3) Original concept checks for single-choice items
        if old.get("choices"):
            for check_map in (CHECKS, APPLIED):
                chk = check_map.get(node.code)
                if not chk:
                    continue
                item_data = chk.generate(rng)
                cand = {
                    "node": node.id,
                    "code": node.code,
                    "name": node.name,
                    "module": node.module,
                    "book": book_of(node),
                    "stem": item_data["stem"],
                    "choices": list(item_data["choices"]),
                    "key": item_data["key"],
                    "solution": item_data["solution"],
                    "unit": "",
                    "rubric": item_data.get("rubric") or [],
                    "kind": "choice",
                    "question_kind": "single_choice",
                    "points": points,
                    "verified": True,
                }
                if item_data.get("figure_spec"):
                    fig = build_question_figure(node.code, cand["stem"], figure_spec=item_data["figure_spec"])
                    if fig:
                        cand["figure_spec"] = item_data["figure_spec"]
                        cand["figure_svg"], cand["figure_caption"] = fig
                if _is_replacement_compatible(cand, old, paper_stem_keys):
                    return cand
        return None

    def try_teacher_bank() -> dict | None:
        rows = (
            db.query(TeacherQuestionBankItem)
            .filter(
                TeacherQuestionBankItem.tenant_id == p.exam.tenant_id,
                TeacherQuestionBankItem.stage == node.stage,
                TeacherQuestionBankItem.subject == node.subject,
                (TeacherQuestionBankItem.node_id == node.id) | (TeacherQuestionBankItem.node_code == node.code),
            )
            .all()
        )
        rows = [r for r in rows if r.shared_in_tenant or r.created_by == p.exam.created_by]
        rng.shuffle(rows)
        for row in rows:
            cand: dict = {
                "node": node.id,
                "code": node.code,
                "name": node.name,
                "module": node.module,
                "book": book_of(node),
                "stem": row.stem,
                "kind": row.kind,
                "question_kind": row.question_kind,
                "points": points,
                "choices": list(row.choices or []),
                "key": row.key or "",
                "solution": row.solution or "",
                "unit": "",
                "rubric": list(row.rubric or []),
                "verified": "AI 待核准" not in (row.tags or []),
                "needs_teacher_review": "AI 待核准" in (row.tags or []),
            }
            if row.sub_questions:
                subs = _scale_sub_questions(row.sub_questions, points)
                cand["sub_questions"] = subs
                if cand["kind"] == "manual":
                    cand["rubric"] = [
                        {"name": f"{s.get('label', '')} {r['name']}".strip()[:120], "points": int(r["points"])}
                        for s in subs
                        for r in (s.get("rubric") or [])
                    ]
            elif cand["kind"] == "manual":
                cand["rubric"] = _scale_rubric(cand["rubric"], points, node.name, cand["key"], "")
            if row.figure_svg:
                cand["figure_svg"] = row.figure_svg
                cand["figure_caption"] = row.figure_caption or ""
            if row.is_innovation:
                cand["is_innovation"] = True
                cand["innovation_type"] = row.innovation_type
                cand["innovation_label"] = row.innovation_label
                cand["context_carrier"] = row.context_carrier
                cand["scaffolding_hints"] = list(row.scaffolding_hints or [])
            if _is_replacement_compatible(cand, old, paper_stem_keys):
                return cand
        return None

    def try_parametric_bank() -> dict | None:
        if old.get("sub_questions") or old.get("question_kind") in ("multi_choice", "experiment") or old.get("kind") == "multi_blank":
            return None
        is_choice = bool(old.get("choices"))
        is_essay = old.get("kind") == "manual" or old.get("question_kind") == "essay_multi_part"
        slot_kind = "choice" if is_choice else ("essay" if is_essay else "blank")
        try:
            cand = generate(
                [(node, 80)],
                80,
                is_choice,
                slots=[slot_kind],
                total_score=points,
                exclude_stems=paper_stems,
                explicit_points=[points],
                allow_basic_structured=False,
            )[0]
        except ValueError:
            return None
        return cand if _is_replacement_compatible(cand, old, paper_stem_keys) else None

    # Search strictly on THIS node across all verified same-node sources
    if old.get("is_innovation"):
        found = try_innovation()
        if found:
            return found

    found = try_structured([tier], allow_basic_struct=False)
    if found:
        return found
    if tier == "basic":
        found = try_structured(["basic"], allow_basic_struct=True)
        if found:
            return found

    if not old.get("is_innovation"):
        found = try_innovation()
        if found:
            return found

    found = try_original_verified()
    if found:
        return found

    found = try_teacher_bank()
    if found:
        return found

    if include_open_bank:
        from app.services.open_bank import sample_clean_open_bank_items

        qk_ob = str(
            old.get("question_kind")
            or ("essay_multi_part" if old.get("sub_questions") else ("single_choice" if old.get("choices") else "blank"))
        )
        ob_cands = sample_clean_open_bank_items(
            node,
            qk_ob,
            points=points,
            tier=tier,
            exclude_stem_families=paper_stem_keys,
            limit=3,
            rng=rng,
        )
        for cand in ob_cands:
            if _is_replacement_compatible(cand, old, paper_stem_keys):
                return cand

    other_tiers = [t for t in ("medium", "hard", "basic") if t != tier]
    found = try_structured(other_tiers, allow_basic_struct=True)
    if found:
        return found

    return try_parametric_bank()


def _renumber(node, tier: str, old: dict, paper_stems: set[str]) -> dict:
    """Replay a matching local generator. Never edit arbitrary numerals in a stem or answer."""
    if (old.get("external_id") or old.get("is_innovation") or str(old.get("provider") or "").startswith("ai-")
            or old.get("kind") not in (None, "", "number", "choice", "multi_blank", "manual")
            or old.get("question_kind") == "multi_choice" or old.get("open_constraints")):
        raise HTTPException(422, "该题不支持本地改数，已保留原题。")
    original = old["stem"]
    for _ in range(4):
        try:
            cand = _generate_single_item(
                node, tier, old, exclude_stems=paper_stems, allow_basic_structured=True,
                accept_stem=lambda stem: same_numeric_template(original, stem),
            )
        except ValueError:
            break
        if not _is_replacement_compatible(cand, old, set()) or not same_numeric_template(original, cand["stem"]):
            continue
        # A multipart template must keep every prompt, mark allocation and answer format.
        def structure(item):
            return [(stem_family(s.get("prompt", "")), s.get("points"), s.get("kind"))
                    for s in item.get("sub_questions") or []]

        if structure(cand) != structure(old) or not cand.get("solution"):
            continue
        if old.get("figure_svg") and not cand.get("figure_svg"):
            # Old rate-only questions sometimes carried an unrelated equilibrium chart.
            if node.code != "SC-19" or (old.get("figure_spec") or {}).get("type") != "chem_curve":
                continue
        return cand
    raise HTTPException(422, "没有匹配的可改数模板或新参数，已保留原题。")
