"""Generate, enrich and validate a planned paper before any student copy is created."""
import random
from collections import Counter, defaultdict

from fastapi import HTTPException
from sqlalchemy.orm import Session, joinedload

from app.models.entities import Exam, ExamSubmission, QuestionRecord, Tenant
from app.models.learning import Paper, PaperDraft, TeacherQuestionBankItem
from app.services.ai_variant import VariantUnavailable, generate_verified_ai_variant, supports_ai_variant
from app.services.diagnosis.mastery import confirmed_submission_clause
from app.services.paper_items import _tier_band
from app.services.paper_plan import (
    expand_blueprint_sections, normalize_planned_slot, validate_generated_items,
    validate_planned_slots_feasibility,
)
from app.services.paper_plan.builder import _section_specs_from_planned, build_paper_plan
from app.services.paper_scoring import (
    align_scores,
    find_legacy_defect_reason,
    validate_auto_item_keys,
    validate_item_key_detail,
    verify_scores,
)
from app.services.paper_variations import _is_replacement_compatible
from app.services.variants import (
    _scale_rubric, _scale_sub_questions, book_of, generate, inject_innovation_items, stem_family,
)


def _mistake_signals(db, student_ids, subject, tenant_id):
    if not student_ids or tenant_id is None:
        return {}
    from app.services.grading_evidence import collect_question_assessments

    sig_by_node: dict[int, list[str]] = defaultdict(list)
    recent_wrong = (
        db.query(QuestionRecord)
        .join(ExamSubmission, QuestionRecord.submission_id == ExamSubmission.id)
        .join(Exam, ExamSubmission.exam_id == Exam.id)
        .options(
            joinedload(QuestionRecord.knowledge_links),
            joinedload(QuestionRecord.evidence),
            joinedload(QuestionRecord.appeals),
            joinedload(QuestionRecord.submission).joinedload(ExamSubmission.exam),
        )
        .filter(
            ExamSubmission.student_id.in_(student_ids),
            ExamSubmission.tenant_id == Exam.tenant_id,
            confirmed_submission_clause(),
            Exam.subject == subject,
            Exam.tenant_id == tenant_id,
            QuestionRecord.is_correct.is_(False),
        )
        .order_by(QuestionRecord.id.desc())
        .limit(40)
        .all()
    )
    subs = list({rq.submission.id: rq.submission for rq in recent_wrong if rq.submission}.values())
    excluded_qids, _ = collect_question_assessments(db, subs)
    for rq in recent_wrong:
        if rq.id in excluded_qids:
            continue
        sigs = []
        if rq.error_type:
            sigs.append(f"易错类型：{rq.error_type}")
        if rq.evidence and rq.evidence.hits:
            for h in rq.evidence.hits:
                if h.get("status") in ("miss", "partial") and h.get("name"):
                    sigs.append(f"漏写步骤：{h['name']}")
        for lnk in rq.knowledge_links:
            sig_by_node[lnk.knowledge_node_id].extend(sigs)
    return sig_by_node


def _ai_item(db, node, old, tier, excluded, signals, base_url, model):
    ai = generate_verified_ai_variant(
        db, node, tier=tier, choice=bool(old.get("choices")), source_item=old,
        excluded_families=excluded, require_ai=True, mistake_signals=signals,
        base_url_override=base_url, model_override=model,
    )
    if (not str(ai.get("provider") or "").startswith("ai-verified:") or not ai.get("verified")
            or not ai.get("solution") or not str(ai.get("key") or "").strip()
            or not _is_replacement_compatible(ai, old, excluded)):
        raise VariantUnavailable("AI 未返回合格的同考点新题，已保留原题。")
    # Only copy slot metadata. Old grading rules, source notes and diagrams may contain answers.
    item = {key: old[key] for key in (
        "node", "code", "name", "module", "book", "points", "kind", "question_kind",
        "section", "section_note", "duration_min", "exam_tag", "p", "difficulty_p",
    ) if key in old}
    item.update({key: ai[key] for key in (
        "stem", "choices", "key", "unit", "solution", "provider", "sandbox_checks",
        "sandbox_attempts", "verified", "figure_svg", "figure_caption", "figure_spec",
    ) if key in ai})
    item.update(tier=tier, verified=False, arithmetic_verified=True, needs_teacher_review=True,
                teacher_approved=False, verify_expr=ai.get("verify_expr"), verification_status="arithmetic_only")
    item["rubric"] = _scale_rubric(ai["rubric"], int(old.get("points") or 5), node.name, ai["key"], ai.get("unit", "")) if ai.get("rubric") else []
    if old.get("choices"):
        item["unit"] = ""
    return item


def _recent_30d_stem_families(
    db: Session,
    *,
    tenant_id: int | None,
    subject: str,
    student_ids: list[int],
    created_by: int | None = None,
    days: int = 30,
) -> set[str]:
    """Collect stem_family hashes from recent 30-day confirmed papers/submissions (or teacher drafts) for dedup."""
    from datetime import UTC, datetime, timedelta
    from sqlalchemy import func

    cutoff = datetime.now(UTC) - timedelta(days=days)
    seen: set[str] = set()
    if student_ids:
        recent_papers = (
            db.query(Paper)
            .join(Exam, Paper.exam_id == Exam.id)
            .filter(
                Paper.student_id.in_(student_ids),
                Exam.subject == subject,
                Exam.created_at >= cutoff,
            )
            .all()
        )
        for rp in recent_papers:
            for it in rp.items or []:
                s = str(it.get("stem") or "").strip()
                if s:
                    seen.add(stem_family(s))
        prov_lower = func.lower(func.coalesce(ExamSubmission.parser_provider, ""))
        recent_subs = (
            db.query(ExamSubmission)
            .join(Exam, ExamSubmission.exam_id == Exam.id)
            .options(joinedload(ExamSubmission.questions))
            .filter(
                ExamSubmission.student_id.in_(student_ids),
                Exam.subject == subject,
                ExamSubmission.status == "confirmed",
                ~prov_lower.like("demo%"),
                ~prov_lower.like("seed-demo%"),
                ExamSubmission.created_at >= cutoff,
            )
            .all()
        )
        for rs in recent_subs:
            for q in rs.questions:
                s = str(q.stem_latex or "").strip()
                if s:
                    seen.add(stem_family(s))
    elif tenant_id is not None and created_by is not None:
        recent_drafts = (
            db.query(PaperDraft)
            .join(Exam, PaperDraft.exam_id == Exam.id)
            .filter(
                Exam.tenant_id == tenant_id,
                Exam.created_by == created_by,
                Exam.subject == subject,
                Exam.created_at >= cutoff,
            )
            .all()
        )
        for rd in recent_drafts:
            for it in rd.items or []:
                s = str(it.get("stem") or "").strip()
                if s:
                    seen.add(stem_family(s))
    return seen


def _merge_retrieved_into_slot(old: dict, cand: dict) -> dict:
    """Place a retrieved School Bank or Open Bank item into an existing slot preserving blueprint invariants."""
    out = dict(cand)
    points = int(old.get("points") or out.get("points") or 5)
    out["points"] = points
    for k in ("section", "section_note", "duration_min", "exam_tag", "slot_id", "p", "difficulty_p"):
        if old.get(k) is not None and (k in ("section", "section_note", "duration_min", "exam_tag", "slot_id") or out.get(k) is None):
            out[k] = old[k]
    if out.get("sub_questions"):
        subs = _scale_sub_questions(out["sub_questions"], points)
        out["sub_questions"] = subs
        if out.get("kind") == "manual":
            out["rubric"] = [
                {"name": f"{s.get('label', '')} {r['name']}".strip()[:120], "points": int(r["points"])}
                for s in subs
                for r in (s.get("rubric") or [])
            ]
    return out


def build_items(
    db,
    b,
    bp,
    slots,
    pool,
    stage,
    target,
    default_total,
    weights,
    *,
    allow_ai,
    student_ids,
    full_catalog: list | None = None,
    ai_base_url: str | None = None,
    ai_model: str | None = None,
    tenant_id: int | None = None,
    created_by: int | None = None,
):
    try:
        sec_specs = bp.get("sections") if bp else None
        dur_min = bp.get("duration_min") if bp else None
        ex_tag = bp.get("exam_tag") if bp else None
        inn_only = bool(bp and bp.get("innovation_only"))
        eff_inn_ratio = b.innovation_ratio if b.innovation_ratio > 0 else (0.2 if b.include_innovation else 0.0)

        if b.planned_slots:
            if len(b.planned_slots) < 1 or len(b.planned_slots) > 30:
                raise HTTPException(422, "命题计划题量须在 1~30 题之间")
            pool_by_id = {n.id: n for n in pool}
            catalog_by_id = {n.id: n for n in (full_catalog or pool)}
            default_sk = "choice" if b.choice else ("essay" if b.paper_format == "all_essay" else "blank")
            bp_meta_list = (
                expand_blueprint_sections(bp, slots, len(b.planned_slots), default_total, b.choice)
                if bp
                else None
            )
            selection = []
            norm_specs: list[dict] = []
            locked_inn_indices: list[int] = []
            band_shift = int(target) - int(b.target)
            sec_counts: Counter[tuple[str, str]] = Counter()
            for idx, sl in enumerate(b.planned_slots):
                nd = catalog_by_id.get(sl.node_id)
                if not nd:
                    raise HTTPException(422, "命题计划中包含非当前学段/学科的知识点")
                if nd.id not in pool_by_id or not (b.book_from <= book_of(nd) <= b.book):
                    raise HTTPException(422, "命题计划中的知识点超出当前教材或选题范围")
                bp_meta = bp_meta_list[idx] if (bp_meta_list and idx < len(bp_meta_list)) else None
                raw_dict = sl.model_dump()
                sec_key = (str(raw_dict.get("slot_kind") or default_sk), str(raw_dict.get("section") or ""))
                sec_pos = sec_counts[sec_key]
                sec_counts[sec_key] += 1
                spec = normalize_planned_slot(
                    raw_dict,
                    idx,
                    default_slot_kind=(slots[idx] if slots and idx < len(slots) else default_sk),
                    blueprint_meta=bp_meta,
                    code=nd.code,
                    section_pos=sec_pos,
                )
                if inn_only:
                    spec["is_innovation"] = True
                base_band = sl.band if sl.band is not None else _tier_band(sl.tier)
                eff_band = max(35, min(90, int(base_band) + band_shift))
                selection.append((nd, eff_band))
                norm_specs.append(spec)
                if spec["is_innovation"]:
                    locked_inn_indices.append(idx)

            validate_planned_slots_feasibility(norm_specs, pool, stage, b.subject, innovation_only=inn_only)
            explicit_slots = [s["slot_kind"] for s in norm_specs]
            explicit_qks = [s["question_kind"] for s in norm_specs]
            explicit_points = [int(s["points"]) for s in norm_specs]
            custom_secs = _section_specs_from_planned(norm_specs)
            generated_items = generate(
                selection,
                target,
                all(sk == "choice" for sk in explicit_slots),
                slots=explicit_slots,
                slot_question_kinds=explicit_qks,
                total_score=sum(explicit_points),
                section_specs=custom_secs,
                duration_min=dur_min,
                exam_tag=ex_tag,
                explicit_points=explicit_points,
            )
            if locked_inn_indices or inn_only:
                generated_items = inject_innovation_items(
                    generated_items,
                    pool,
                    stage,
                    b.subject,
                    innovation_ratio=eff_inn_ratio,
                    innovation_only=inn_only,
                    locked_indices=locked_inn_indices if locked_inn_indices else None,
                    slot_specs=norm_specs,
                    strict_slot_node=True,
                )
            validate_generated_items(generated_items, norm_specs, strict_innovation=True)
        else:
            plan_res = build_paper_plan(b, bp, slots, pool, stage, target, default_total, weights)
            pool_by_id = {n.id: n for n in pool}
            norm_specs = list(plan_res["slots"])
            selection = [(pool_by_id[row["node_id"]], row["band"]) for row in norm_specs]
            locked_inn_indices = [row["index"] for row in norm_specs if row["is_innovation"]]
            explicit_slots = [row["slot_kind"] for row in norm_specs]
            explicit_qks = [row["question_kind"] for row in norm_specs]
            explicit_points = [int(row["points"]) for row in norm_specs]
            generated_items = generate(
                selection,
                target,
                b.choice,
                slots=explicit_slots,
                slot_question_kinds=explicit_qks,
                total_score=sum(explicit_points),
                section_specs=sec_specs,
                duration_min=dur_min,
                exam_tag=ex_tag,
                explicit_points=explicit_points,
            )
            if locked_inn_indices or inn_only:
                generated_items = inject_innovation_items(
                    generated_items,
                    pool,
                    stage,
                    b.subject,
                    innovation_ratio=eff_inn_ratio,
                    innovation_only=inn_only,
                    locked_indices=locked_inn_indices if locked_inn_indices else None,
                    slot_specs=norm_specs,
                    strict_slot_node=True,
                )
            validate_generated_items(generated_items, norm_specs, strict_innovation=True)
    except ValueError as exc:
        raise HTTPException(422, str(exc))

    # --- Unified Bank Retrieval during automatic paper assembly ---
    node_by_id_all = {n.id: n for n in (full_catalog or pool)}
    live_fams = {stem_family(str(row.get("stem") or "")) for row in generated_items if row.get("stem")}
    recent_30d_fams = (
        _recent_30d_stem_families(
            db,
            tenant_id=tenant_id,
            subject=b.subject,
            student_ids=list(student_ids or []),
            created_by=created_by,
        )
        if (getattr(b, "use_teacher_bank", True) or getattr(b, "use_open_bank", False))
        else set()
    )
    filled_by_bank: set[int] = set()

    # 1) School / Teacher Private Bank priority retrieval (strict tenant & sharing isolation + 30-day dedup)
    if getattr(b, "use_teacher_bank", True) and tenant_id is not None:
        tb_rows = (
            db.query(TeacherQuestionBankItem)
            .filter(
                TeacherQuestionBankItem.tenant_id == tenant_id,
                TeacherQuestionBankItem.stage == stage,
                TeacherQuestionBankItem.subject == b.subject,
            )
            .all()
        )
        tb_rows = [
            r for r in tb_rows
            if r.shared_in_tenant or (created_by is not None and r.created_by == created_by)
        ]
        if tb_rows:
            tb_by_code: dict[str, list[TeacherQuestionBankItem]] = defaultdict(list)
            tb_by_nid: dict[int, list[TeacherQuestionBankItem]] = defaultdict(list)
            for r in tb_rows:
                if "AI 待核准" in (r.tags or []) and not allow_ai:
                    continue
                if r.node_code:
                    tb_by_code[str(r.node_code).upper()].append(r)
                if r.node_id:
                    tb_by_nid[int(r.node_id)].append(r)
            rng_tb = random.Random()
            for idx, it in enumerate(generated_items):
                nd = node_by_id_all.get(it.get("node"))
                if not nd:
                    continue
                slot_qk = str(
                    it.get("question_kind")
                    or ("essay_multi_part" if it.get("sub_questions") else ("single_choice" if it.get("choices") else "blank"))
                )
                want_inn = bool(it.get("is_innovation"))
                cands_raw = list({
                    r.id: r for r in (*tb_by_nid.get(nd.id, ()), *tb_by_code.get(nd.code.upper(), ()))
                }.values())
                if not cands_raw:
                    continue
                rng_tb.shuffle(cands_raw)
                for row in cands_raw:
                    if want_inn and not row.is_innovation:
                        continue
                    r_qk = str(row.question_kind or ("single_choice" if row.choices else "blank"))
                    if r_qk != slot_qk:
                        continue
                    if it.get("sub_questions") and not row.sub_questions:
                        continue
                    sf = stem_family(row.stem)
                    if sf in live_fams or sf in recent_30d_fams:
                        continue
                    cand: dict = {
                        "node": nd.id,
                        "code": nd.code,
                        "name": nd.name,
                        "module": nd.module,
                        "book": book_of(nd),
                        "stem": row.stem,
                        "kind": row.kind,
                        "question_kind": r_qk,
                        "points": int(it.get("points") or 5),
                        "tier": str(getattr(row, "tier", None) or it.get("tier") or "medium"),
                        "choices": list(row.choices or []),
                        "key": row.key or "",
                        "unit": str(getattr(row, "unit", "") or ""),
                        "solution": row.solution or "",
                        "rubric": list(row.rubric or []),
                        "sub_questions": list(row.sub_questions or []),
                        "partial_credit": r_qk == "multi_choice",
                        "verified": "AI 待核准" not in (row.tags or []),
                        "needs_teacher_review": "AI 待核准" in (row.tags or []),
                        "provider": f"teacher-bank:{row.id}",
                    }
                    if row.figure_svg:
                        cand["figure_svg"] = row.figure_svg
                        cand["figure_caption"] = row.figure_caption or ""
                    if row.is_innovation:
                        cand["is_innovation"] = True
                        cand["innovation_type"] = row.innovation_type
                        cand["innovation_label"] = row.innovation_label
                        cand["context_carrier"] = row.context_carrier
                        cand["scaffolding_hints"] = list(row.scaffolding_hints or [])
                    generated_items[idx] = _merge_retrieved_into_slot(it, cand)
                    live_fams.add(sf)
                    filled_by_bank.add(idx)
                    break

    # 2) Local 107k Open-Bank clean solved retrieval (strict code + kind + solution + 30-day dedup +待核对 tag)
    if getattr(b, "use_open_bank", False):
        from app.services.open_bank import sample_clean_open_bank_items

        ob_budget = max(2, len(generated_items) // 2)
        rng_ob = random.Random()
        # Prioritize multi_choice first (thinnest built-in pool), then single_choice & essay_multi_part
        eligible_indices: list[tuple[int, int, str]] = []
        for idx, it in enumerate(generated_items):
            if idx in filled_by_bank or it.get("is_innovation"):
                continue
            qk = str(
                it.get("question_kind")
                or ("essay_multi_part" if it.get("sub_questions") else ("single_choice" if it.get("choices") else "blank"))
            )
            if qk not in ("multi_choice", "single_choice", "essay_multi_part"):
                continue
            prio = 0 if qk == "multi_choice" else (1 if qk == "single_choice" else 2)
            eligible_indices.append((prio, idx, qk))
        eligible_indices.sort(key=lambda x: (x[0], x[1]))

        used_ob = 0
        for _, idx, qk in eligible_indices:
            if used_ob >= ob_budget:
                break
            it = generated_items[idx]
            nd = node_by_id_all.get(it.get("node"))
            if not nd:
                continue
            picked = sample_clean_open_bank_items(
                nd,
                qk,
                points=int(it.get("points") or 5),
                tier=str(it.get("tier") or "medium"),
                exclude_stem_families=live_fams | recent_30d_fams,
                limit=1,
                rng=rng_ob,
            )
            if not picked:
                continue
            cand = picked[0]
            generated_items[idx] = _merge_retrieved_into_slot(it, cand)
            live_fams.add(stem_family(cand["stem"]))
            filled_by_bank.add(idx)
            used_ob += 1

    if b.use_ai_variants and allow_ai:
        from app.services.agent_bridge import has_active_agent_route

        t_obj = db.get(Tenant, tenant_id) if tenant_id else None
        if t_obj is not None and (
            t_obj.ai_execution_mode == "agent_only"
            or has_active_agent_route(
                db,
                t_obj,
                job_type="ai_variant",
                subject=b.subject,
                draft_owner_id=created_by if not student_ids else None,
                student_id=student_ids[0] if len(student_ids) == 1 else None,
            )
        ):
            # When Agent routing or agent_only mode is active, never call cloud API Key during paper assembly.
            allow_ai = False
    if b.use_ai_variants and allow_ai:
        signals = _mistake_signals(db, student_ids, b.subject, tenant_id)
        node_by_id = {n.id: n for n in pool}
        ai_budget = 3
        for idx, it in enumerate(generated_items):
            if not ai_budget:
                break
            nd = node_by_id.get(it["node"])
            if not nd or not supports_ai_variant(it):
                continue
            ai_budget -= 1
            try:
                generated_items[idx] = _ai_item(
                    db, nd, it, it.get("tier") or "medium",
                    {stem_family(row["stem"]) for row in generated_items},
                    signals.get(nd.id, []), ai_base_url, ai_model,
                )
            except VariantUnavailable:
                # The original local item already fulfils the blueprint.
                continue
    if b.weak_practice:
        if len(generated_items) != b.count or {it["node"] for it in generated_items} != {n.id for n in pool}:
            raise HTTPException(422, "未能覆盖所选薄弱点，请调整题型或题量")
    # Bounded same-node regeneration guard so internal generation never emits invalid/corrupt keys
    node_lookup = {n.id: n for n in (full_catalog or pool)}
    for idx, it in enumerate(generated_items):
        if validate_item_key_detail(it, require_choices_for_dispatch=True) is None and find_legacy_defect_reason(it) is None:
            continue
        nd = node_lookup.get(it.get("node"))
        if nd is not None:
            repaired = None
            pts = int(it.get("points") or 5)
            sk = "choice" if it.get("choices") else ("essay" if it.get("kind") == "manual" else "blank")
            qk = it.get("question_kind")
            for _ in range(2):
                try:
                    cands = generate(
                        [(nd, int(it.get("p") or target or 65))],
                        target,
                        bool(it.get("choices")),
                        slots=[sk],
                        slot_question_kinds=[qk] if qk else None,
                        total_score=pts,
                        explicit_points=[pts],
                    )
                except Exception:
                    continue
                if cands and validate_item_key_detail(cands[0], require_choices_for_dispatch=True) is None and find_legacy_defect_reason(cands[0]) is None:
                    repaired = _merge_retrieved_into_slot(it, cands[0])
                    break
            if repaired is not None:
                generated_items[idx] = repaired
    validate_auto_item_keys(generated_items, reject_legacy_defects=True)
    generated_items = align_scores(generated_items)
    verify_scores(generated_items)
    return generated_items
