"""Teacher-only candidate preview & atomic application service with TTL, RBAC binding,
idempotent operations, real-difficulty preservation, and no silent cycle-back (M1-B2)."""

from __future__ import annotations

import random
import secrets
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.services import shared_candidates
from app.services.paper_items import _tier_band
from app.models.entities import KnowledgeNode, Tenant
from app.models.learning import Paper, PaperDraft, TeacherQuestionBankItem
from app.services.diagrams import build_question_figure, resolve_figure_spec
from app.services.paper_snapshot import ensure_item_identities
from app.services.question_catalog import describe_question_focus, family_id_of, source_label_of
from app.services.variants import (
    _format_innovation_entry,
    _scale_sub_questions,
    book_of,
    choice_identity,
    stem_family,
)

CANDIDATE_TTL_SECONDS = 900
_MAX_STORE_SIZE = 2000


@dataclass
class _StoredCandidate:
    candidate_id: str
    tenant_id: int
    actor_id: int
    resource_kind: str  # "draft" | "paper"
    resource_id: int
    slot_index: int
    slot_id: str | None
    base_revision: int
    mode: str
    requested_tier: str
    actual_tier: str
    family_id: str
    item: dict[str, Any]
    expires_at: float


_LOCK = threading.Lock()
_CANDIDATES: dict[str, _StoredCandidate] = {}
_IDEMPOTENCY: dict[tuple[int, int, str, int, str], tuple[float, dict[str, Any]]] = {}


def _prune_locked(now: float) -> None:
    expired = [cid for cid, c in _CANDIDATES.items() if c.expires_at <= now]
    for cid in expired:
        _CANDIDATES.pop(cid, None)
    if len(_CANDIDATES) > _MAX_STORE_SIZE:
        oldest = sorted(_CANDIDATES.items(), key=lambda kv: kv[1].expires_at)
        for cid, _ in oldest[: len(_CANDIDATES) - _MAX_STORE_SIZE]:
            _CANDIDATES.pop(cid, None)
    exp_ops = [k for k, (ts, _) in _IDEMPOTENCY.items() if ts <= now]
    for k in exp_ops:
        _IDEMPOTENCY.pop(k, None)


def clear_candidate_store() -> None:
    """Test helper to reset in-memory candidate & idempotency caches."""
    with _LOCK:
        _CANDIDATES.clear()
        _IDEMPOTENCY.clear()


def resolve_item_index(items: list[dict[str, Any]], item_ref: str | int) -> int:
    """Accept either a 0-based numeric index or a unique stable slot_id (e.g. 's7')."""
    if isinstance(item_ref, int):
        idx = item_ref
    else:
        raw = str(item_ref).strip()
        if raw.isdigit():
            idx = int(raw)
        else:
            matches = [i for i, it in enumerate(items) if str(it.get("slot_id") or "") == raw]
            if len(matches) > 1:
                raise HTTPException(409, f"试卷题位标识 {raw} 存在重复冲突，请刷新试卷后重试")
            idx = matches[0] if matches else -1
    if idx < 0 or idx >= len(items):
        raise HTTPException(422, "题号或题位标识超出范围")
    return idx


def _prepare_candidate_item(
    cand: dict[str, Any],
    old: dict[str, Any],
    node: KnowledgeNode,
    *,
    mode: str,
    preserve_actual_tier: bool = True,
) -> dict[str, Any]:
    """Attach slot metadata & point scaling WITHOUT overwriting the candidate's true actual_tier."""
    points = int(old.get("points") or 5)
    out = dict(cand)
    actual_tier = str(out.get("tier") or old.get("tier") or "medium")
    out.pop("template_tier", None)
    if actual_tier not in ("basic", "medium", "hard"):
        actual_tier = "medium"

    if mode != "same_module":
        out["node"] = node.id
        out["code"] = node.code
        out["name"] = node.name
        out["module"] = node.module
        out["book"] = book_of(node)

    out["points"] = points
    if preserve_actual_tier:
        out["tier"] = actual_tier
        if out.get("p") is None:
            b_val = _tier_band(actual_tier)
            out["p"] = b_val
            out["difficulty_p"] = round(min(0.95, max(0.05, b_val / 100.0)), 2)

    for k in ("section", "section_note", "duration_min", "exam_tag", "slot_id"):
        if old.get(k) is not None and out.get(k) is None:
            out[k] = old[k]
        elif k in ("section", "section_note", "duration_min", "exam_tag", "slot_id") and old.get(k) is not None:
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
    if old.get("external_id") and out.get("external_id") == old.get("external_id") and out.get("stem") != old.get("stem"):
        out.pop("external_id", None)
        out.pop("source_note", None)
        if out.get("figure_svg") == old.get("figure_svg"):
            out.pop("figure_svg", None)
    out["family_id"] = family_id_of(out)
    return out


def _collect_same_node_candidates(
    db: Session,
    p: Paper | PaperDraft,
    node: KnowledgeNode,
    requested_tier: str,
    old: dict[str, Any],
    paper_stems: set[str],
    blocked_families: set[str],
    *,
    limit: int = 3,
    allow_cross_tier: bool = False,
    include_open_bank: bool = False,
    prefer_families: list[str] | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """Collect up to `limit` distinct-family compatible candidates on the same node,
    preserving each candidate's real `actual_tier`. Returns (candidates, cross_tier_available_count)."""
    from app.services.paper_variations import (
        _format_original_row,
        _generate_single_item,
        _is_replacement_compatible,
    )
    from app.services.question_bank.concept_checks import APPLIED, CHECKS
    from app.services.question_bank.innovation_bank import list_innovation_pool
    from app.services.question_bank.junior_cases import CASES as JUNIOR_CASES, COUNT as JUNIOR_COUNT
    from app.services.question_bank.science_caps import junior_row, review_rows
    from app.services.variants import generate as generate_variants, question_bank_templates

    rng = random.Random()
    points = int(old.get("points") or 5)
    found: list[dict[str, Any]] = []
    seen_fams = set(blocked_families)
    seen_family_ids: set[str] = {family_id_of(old)}
    cross_tier_found: list[dict[str, Any]] = []
    prefer_list = [f for f in (prefer_families or []) if isinstance(f, str)]
    prefer_set = set(prefer_list)
    collect_cap = max(limit, limit + len(prefer_set)) if prefer_set else limit

    def accept(raw_cand: dict[str, Any], actual_tier: str) -> bool:
        if not _is_replacement_compatible(raw_cand, old, seen_fams):
            return False
        opts = raw_cand.get("choices") or []
        if len(set(map(choice_identity, opts))) != len(opts):
            return False
        if old.get("sub_questions") and not raw_cand.get("sub_questions"):
            return False
        sf = stem_family(raw_cand["stem"])
        fid = family_id_of(raw_cand)
        if sf in seen_fams or fid in seen_family_ids:
            return False
        cand_copy = dict(raw_cand)
        cand_copy["tier"] = actual_tier
        prepared = _prepare_candidate_item(cand_copy, old, node, mode="same_node", preserve_actual_tier=True)
        seen_fams.add(sf)
        seen_family_ids.add(fid)
        if actual_tier == requested_tier or allow_cross_tier:
            found.append(prepared)
        else:
            cross_tier_found.append(prepared)
        return len(found) >= collect_cap

    # 1) Innovation items on THIS exact node
    if old.get("question_kind") != "multi_choice":
        inn_pool = [r for r in list_innovation_pool(stage=node.stage, subject=node.subject) if r[2] == node.code]
        for idx_r, (_, _, _, itype, fn) in enumerate(inn_pool):
            if len(found) >= collect_cap:
                break
            try:
                raw_inn = dict(fn(random.Random(rng.randint(1, 10**6) + idx_r)))
                cand = _format_innovation_entry(raw_inn, old, node, seed_idx=rng.randint(1, 10**5) + idx_r)
                t_real = str(cand.get("tier") or ("hard" if itype == "new_definition" else "medium"))
                accept(cand, t_real)
            except Exception:
                continue

    # 2) Structured bank: iterate EVERY registered template deterministically first (eliminating random misses!)
    tiers_order = [requested_tier] + [t for t in ("medium", "hard", "basic") if t != requested_tier]
    node_templates = list(question_bank_templates().get(node.code) or [])
    for t_cand in tiers_order:
        if len(found) >= collect_cap and (allow_cross_tier or len(cross_tier_found) >= 1):
            break
        allow_basic = t_cand == "basic"
        tier_tmpls = [tm for tm in node_templates if getattr(tm, "tier", "") == t_cand]
        for tm in tier_tmpls:
            if len(found) >= collect_cap and t_cand == requested_tier and not prefer_set:
                break
            try:
                raw_data = tm.generator(random.Random(rng.randint(1, 10**6)))
                if not isinstance(raw_data, dict) or not raw_data.get("stem"):
                    continue
                is_choice_old = bool(old.get("choices"))
                raw_qk = str(
                    raw_data.get("question_kind")
                    or getattr(tm, "question_style", "")
                    or ("essay_multi_part" if raw_data.get("sub_questions") else ("single_choice" if raw_data.get("choices") else "blank"))
                )
                if raw_qk == "multi_choice":
                    cand = {
                        "node": node.id,
                        "code": node.code,
                        "name": node.name,
                        "module": node.module,
                        "book": book_of(node),
                        "stem": raw_data["stem"],
                        "choices": list(raw_data.get("choices") or []),
                        "key": str(raw_data.get("key") or raw_data.get("answer") or ""),
                        "solution": str(raw_data.get("solution") or ""),
                        "unit": "",
                        "rubric": list(raw_data.get("rubric") or []),
                        "kind": "choice",
                        "question_kind": "multi_choice",
                        "partial_credit": True,
                        "points": points,
                        "verified": True,
                    }
                elif raw_data.get("sub_questions"):
                    cand = {
                        "node": node.id,
                        "code": node.code,
                        "name": node.name,
                        "module": node.module,
                        "book": book_of(node),
                        "stem": raw_data["stem"],
                        "choices": [],
                        "key": str(raw_data.get("key") or raw_data.get("answer") or ""),
                        "solution": str(raw_data.get("solution") or ""),
                        "unit": str(raw_data.get("unit") or ""),
                        "rubric": list(raw_data.get("rubric") or []),
                        "sub_questions": list(raw_data.get("sub_questions") or []),
                        "kind": "multi_blank" if raw_qk in ("experiment", "multi_blank") else "manual",
                        "question_kind": raw_qk,
                        "points": points,
                        "verified": True,
                    }
                elif is_choice_old and raw_data.get("choices"):
                    cand = {
                        "node": node.id,
                        "code": node.code,
                        "name": node.name,
                        "module": node.module,
                        "book": book_of(node),
                        "stem": raw_data["stem"],
                        "choices": list(raw_data.get("choices") or []),
                        "key": str(raw_data.get("key") or raw_data.get("answer") or ""),
                        "solution": str(raw_data.get("solution") or ""),
                        "unit": "",
                        "rubric": list(raw_data.get("rubric") or []),
                        "kind": "choice",
                        "question_kind": "single_choice",
                        "points": points,
                        "verified": True,
                    }
                else:
                    continue
                if raw_data.get("figure_spec"):
                    fig = build_question_figure(node.code, cand["stem"], figure_spec=raw_data["figure_spec"])
                    if fig:
                        cand["figure_spec"] = raw_data["figure_spec"]
                        cand["figure_svg"], cand["figure_caption"] = fig
                accept(cand, t_cand)
            except Exception:
                continue
        for _ in range(6):
            if len(found) >= collect_cap and t_cand == requested_tier:
                break
            try:
                cand = _generate_single_item(
                    node,
                    t_cand,
                    old,
                    exclude_stems=paper_stems,
                    allow_basic_structured=allow_basic,
                    accept_stem=lambda stem, _sf=seen_fams: stem_family(stem) not in _sf,
                )
            except ValueError:
                break
            if not cand:
                break
            real_tier = str(cand.get("template_tier") or t_cand)
            accept(cand, real_tier)

    # 3) Original verified multi-part / concept checks
    if len(found) < collect_cap and old.get("question_kind") != "multi_choice":
        if old.get("sub_questions") and node.code in JUNIOR_CASES:
            for num in rng.sample(range(1, JUNIOR_COUNT + 1), min(12, JUNIOR_COUNT)):
                if len(found) >= collect_cap:
                    break
                row = junior_row(node.code, num)
                cand = _format_original_row(row, node, old, rng)
                accept(cand, "hard")
        if old.get("sub_questions"):
            for row in [r for r in review_rows() if r.get("code") == node.code]:
                if len(found) >= collect_cap:
                    break
                cand = _format_original_row(row, node, old, rng)
                accept(cand, "hard")
        if old.get("choices"):
            for check_map in (CHECKS, APPLIED):
                if len(found) >= collect_cap:
                    break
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
                accept(cand, "medium")

    # 4) Teacher private / tenant-shared question bank (strict tenant & actor isolation!)
    if len(found) < collect_cap:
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
        for row in rows:
            if len(found) >= collect_cap:
                break
            cand = {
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
                "unit": str(getattr(row, "unit", "") or ""),
                "solution": row.solution or "",
                "rubric": list(row.rubric or []),
                "sub_questions": list(row.sub_questions or []),
                "verified": "AI 待核准" not in (row.tags or []),
                "needs_teacher_review": "AI 待核准" in (row.tags or []),
                "provider": f"teacher-bank:{row.id}",
            }
            if row.figure_svg:
                cand["figure_svg"] = row.figure_svg
                cand["figure_caption"] = row.figure_caption
            accept(cand, str(getattr(row, "tier", None) or requested_tier))

    # 4.5) Local 107k open-bank clean solved items: when teacher explicitly enables `include_open_bank`,
    # fill remaining slots OR reserve 1 slot (when limit >= 2) so enabling the toggle always surfaces a clean option.
    if include_open_bank:
        from app.services.open_bank import sample_clean_open_bank_items

        qk_ob = str(
            old.get("question_kind")
            or ("essay_multi_part" if old.get("sub_questions") else ("single_choice" if old.get("choices") else "blank"))
        )
        need_ob = max(1, collect_cap - len(found))
        ob_cands = sample_clean_open_bank_items(
            node,
            qk_ob,
            points=points,
            tier=requested_tier,
            exclude_stem_families=seen_fams,
            limit=need_ob + 2,
            rng=rng,
        )
        added_ob: list[dict[str, Any]] = []
        for raw_ob in ob_cands:
            if len(found) < collect_cap:
                before_n = len(found)
                accept(raw_ob, requested_tier)
                if len(found) > before_n:
                    added_ob.append(found[-1])
            elif not added_ob and limit >= 2:
                before_n = len(found)
                accept(raw_ob, requested_tier)
                if len(found) > before_n:
                    added_ob.append(found[-1])
                    break
        if added_ob and not any(str(c.get("provider") or "").startswith("open-bank:") for c in found[:limit]):
            ob_item = added_ob[0]
            rest = [c for c in found if c is not ob_item]
            found = rest[: max(0, limit - 1)] + [ob_item] + rest[max(0, limit - 1) :]

    # 5) Basic parametric BANK fallback (distinct family from current stem)
    if len(found) < collect_cap and not old.get("sub_questions") and old.get("question_kind") != "multi_choice":
        try:
            is_choice = bool(old.get("choices"))
            sk = "choice" if is_choice else ("essay" if old.get("kind") == "manual" else "blank")
            cand = generate_variants(
                [(node, 80)],
                80,
                is_choice,
                slots=[sk],
                total_score=points,
                exclude_stems=paper_stems,
                explicit_points=[points],
                allow_basic_structured=False,
            )[0]
            accept(cand, "basic")
        except ValueError:
            pass

    if prefer_set and len(found) > limit:
        # When teacher explicitly asked to review previously seen items (allow_seen=True),
        # deterministically preserve recent families inside the returned window.
        preferred = [it for it in found if stem_family(str(it.get("stem") or "")) in prefer_set]
        others = [it for it in found if stem_family(str(it.get("stem") or "")) not in prefer_set]
        found = (preferred + others)[:limit]
    return found[:limit], len(cross_tier_found)


def preview_candidates(
    db: Session,
    p: Paper | PaperDraft,
    *,
    tenant_id: int,
    actor_id: int,
    item_ref: str | int,
    mode: str = "same_node",
    tier: str | None = None,
    limit: int = 3,
    allow_seen: bool = False,
    allow_cross_tier: bool = False,
    include_open_bank: bool = False,
    expected_revision: int | None = None,
) -> dict[str, Any]:
    """Read-only preview of up to `limit` distinct candidate items for a slot. Never mutates DB."""
    from app.services.paper_assembly import _ai_item, _mistake_signals
    from app.services.paper_variations import _generate_single_item, _is_replacement_compatible, _renumber
    from app.services.ai_variant import VariantUnavailable, supports_ai_variant

    if isinstance(p, Paper) and p.submission_id:
        raise HTTPException(409, "这份练习已提交，禁止修改")
    cur_rev = int(getattr(p, "revision", 1) or 1)
    if expected_revision is not None and expected_revision != cur_rev:
        raise HTTPException(409, "试卷版本已更新，请重新加载后再预览候选。")

    raw_items = list(p.items or [])
    items = ensure_item_identities(raw_items)
    idx = resolve_item_index(items, item_ref)
    old = dict(items[idx])
    node = db.get(KnowledgeNode, old.get("node"))
    if not node:
        raise HTTPException(422, "原题知识点不存在")
    if node.subject != p.exam.subject or node.stage != p.exam.stage:
        raise HTTPException(422, "题目学科或学段不一致")

    plan_tier = str(old.get("tier") or "medium")
    tmpl_tier = str(old.get("template_tier") or "") if old.get("template_tier") in ("basic", "medium", "hard") else ""
    default_tier = tmpl_tier or plan_tier
    requested_tier = tier or default_tier
    if requested_tier not in ("basic", "medium", "hard"):
        requested_tier = "medium"

    paper_stems = {str(it.get("stem", "")).strip() for it in items if it.get("stem")}
    paper_stem_keys = {stem_family(s) for s in paper_stems}
    history = old.get("_recent_families")
    recent = [k for k in history[-4:] if isinstance(k, str) and len(k) == 64] if isinstance(history, list) else []
    raw_snaps = old.get("_recent_snapshots")
    restorable_snaps: list[dict[str, Any]] = []
    if isinstance(raw_snaps, list):
        seen_snap_fams: set[str] = set()
        for snap in reversed(raw_snaps[-3:]):
            if not isinstance(snap, dict) or not snap.get("stem"):
                continue
            if snap.get("node") != old.get("node"):
                continue
            sf = stem_family(str(snap["stem"]))
            if sf in paper_stem_keys or sf in seen_snap_fams:
                continue
            if not _is_replacement_compatible(snap, old, paper_stem_keys):
                continue
            seen_snap_fams.add(sf)
            restorable_snaps.append(_prepare_candidate_item(dict(snap), old, node, mode="same_node"))

    resource_kind = "draft" if isinstance(p, PaperDraft) else "paper"
    resource_id = p.exam_id if isinstance(p, PaperDraft) else p.id
    old_focus = describe_question_focus(old)
    old_fid = family_id_of(old)
    from app.services.open_bank import count_clean_open_bank, inspect_open_bank_status

    old_qk_for_ob = str(
        old.get("question_kind")
        or ("essay_multi_part" if old.get("sub_questions") else ("single_choice" if old.get("choices") else "blank"))
    )
    open_bank_status = inspect_open_bank_status(node.stage, node.subject)
    open_bank_available_count = (
        count_clean_open_bank(node.stage, node.subject, node.code, old_qk_for_ob, external_only=True)
        if open_bank_status["available"]
        else 0
    )
    candidates_raw: list[dict[str, Any]] = []
    seen_available_count = 0
    cross_tier_available_count = 0
    reason_code: str | None = None
    message: str | None = None

    if mode == "renumber":
        try:
            rerolled = _renumber(node, str(old.get("tier") or requested_tier), old, paper_stems)
            candidates_raw = [_prepare_candidate_item(rerolled, old, node, mode="renumber")]
        except HTTPException as exc:
            reason_code = "renumber_unavailable"
            message = str(exc.detail)
    elif mode == "ai_variant":
        if not supports_ai_variant(old):
            reason_code = "ai_unsupported_kind"
            message = "AI 智能变式仅支持单选题和数值填空题，原题已保留。"
        else:
            from app.services.agent_bridge import has_active_agent_route

            tenant = db.get(Tenant, p.exam.tenant_id)
            if tenant is not None and (
                tenant.ai_execution_mode == "agent_only"
                or has_active_agent_route(
                    db,
                    tenant,
                    job_type="ai_variant",
                    subject=node.subject,
                    draft_owner_id=(p.exam.created_by if isinstance(p, PaperDraft) else None),
                    student_id=(p.student_id if isinstance(p, Paper) else None),
                )
            ):
                reason_code = "agent_only_mode" if tenant.ai_execution_mode == "agent_only" else "agent_routed"
                message = "当前已启用 Agent 路由（免 API Key），请使用「请 Agent 生成变式」通过所选 Agent 协作完成，已阻止传统云端 API 调用。"
            else:
                students = [p.student_id] if isinstance(p, Paper) else []
                signals = _mistake_signals(db, students, node.subject, p.exam.tenant_id)
                try:
                    ai_cand = _ai_item(
                        db, node, old, requested_tier, paper_stem_keys, signals.get(node.id, []),
                        tenant.vision_base_url if tenant else None, tenant.vision_model if tenant else None,
                    )
                    candidates_raw = [_prepare_candidate_item(ai_cand, old, node, mode="ai_variant")]
                except VariantUnavailable as exc:
                    reason_code = "ai_unavailable"
                    message = str(exc)
    elif mode == "same_module":
        pool = (
            db.query(KnowledgeNode)
            .filter_by(stage=node.stage, subject=node.subject, module=node.module)
            .all()
        )
        others = [n for n in pool if n.id != node.id]
        random.shuffle(others)
        seen_fams = set(paper_stem_keys)
        for target_node in others[:16]:
            if len(candidates_raw) >= limit:
                break
            try:
                cand = _generate_single_item(target_node, requested_tier, old, exclude_stems=paper_stems)
            except ValueError:
                continue
            if _is_replacement_compatible(cand, old, seen_fams):
                seen_fams.add(stem_family(cand["stem"]))
                candidates_raw.append(_prepare_candidate_item(cand, old, target_node, mode="same_module"))
        if not candidates_raw:
            reason_code = "module_exhausted"
            message = "当前模块在相同题型和分值下暂无更多不重复题目，原题已保留。"
    elif include_open_bank and not open_bank_status["available"]:
        # Teacher explicitly requested external open-bank source, but packs are missing/empty/corrupt.
        # Refuse silent substitution with local-only templates; explain clearly so teacher can switch off toggle.
        reason_code = open_bank_status["reason_code"] or "open_bank_unavailable"
        message = open_bank_status["message"] or "所选外部题包不可用，已拒绝静默替换，原题已保留。"
    else:
        blocked = set(paper_stem_keys) if allow_seen else paper_stem_keys.union(recent)
        candidates_raw, cross_tier_available_count = _collect_same_node_candidates(
            db,
            p,
            node,
            requested_tier,
            old,
            paper_stems,
            blocked,
            limit=limit,
            allow_cross_tier=allow_cross_tier,
            include_open_bank=include_open_bank,
            prefer_families=recent if allow_seen else None,
        )
        if allow_seen and restorable_snaps:
            # Guarantee teachers can ALWAYS restore the exact previously replaced original item
            # (exact family_id, sub_questions, and figure_spec), taking precedence over re-sampled draws.
            snap_items = [{**s, "_is_restore_snapshot": True} for s in restorable_snaps]
            snap_stem_fams = {stem_family(str(s.get("stem") or "")) for s in snap_items}
            snap_fids = {family_id_of(s) for s in snap_items}
            remaining = [
                c
                for c in candidates_raw
                if stem_family(str(c.get("stem") or "")) not in snap_stem_fams
                and family_id_of(c) not in snap_fids
            ]
            candidates_raw = (snap_items + remaining)[:limit]
        if not candidates_raw and not allow_seen and (recent or restorable_snaps):
            seen_cands, _ = _collect_same_node_candidates(
                db,
                p,
                node,
                requested_tier,
                old,
                paper_stems,
                set(paper_stem_keys),
                limit=limit,
                allow_cross_tier=allow_cross_tier,
                include_open_bank=include_open_bank,
            )
            seen_fams_all = {stem_family(str(c.get("stem") or "")) for c in seen_cands}
            seen_fams_all |= {stem_family(str(s.get("stem") or "")) for s in restorable_snaps}
            seen_available_count = len(seen_fams_all)
        if not candidates_raw:
            qk_cn = {
                "multi_choice": "多选题",
                "experiment": "实验题",
                "essay_multi_part": "多问解答题",
                "single_choice": "单选题",
                "blank": "填空题",
            }.get(str(old.get("question_kind") or ""), "同题型题目")
            tier_cn = {"basic": "基础", "medium": "中档", "hard": "压轴"}.get(requested_tier, requested_tier)
            tmpl_cn = {"basic": "基础", "medium": "中档", "hard": "压轴"}.get(tmpl_tier, "")
            if seen_available_count > 0:
                reason_code = "only_seen_remaining"
                message = f"这个考点本轮未看过的新问法已用完（有 {seen_available_count} 道之前换过的题可回看还原）。原题已保留。"
            elif cross_tier_available_count > 0 and not allow_cross_tier:
                reason_code = "only_cross_tier_remaining"
                if tmpl_tier and tmpl_tier != requested_tier:
                    message = (
                        f"该考点在「{tier_cn}」档暂无另一道 {int(old.get('points') or 5)} 分{qk_cn}"
                        f"（当前母题实际为「{tmpl_cn}」档，其他难度档有 {cross_tier_available_count} 道，可主动放宽难度查看）。原题已保留。"
                    )
                else:
                    message = f"该考点在当前难度档暂无另一道 {int(old.get('points') or 5)} 分{qk_cn}（其他难度档有 {cross_tier_available_count} 道，可主动放宽难度查看）。原题已保留。"
            else:
                reason_code = "no_candidate"
                message = f"这个考点暂时没有另一道 {int(old.get('points') or 5)} 分{qk_cn}。原题已保留，可补充校本题库或换同模块其他考点。"

    now = time.time()
    expires_ts = now + CANDIDATE_TTL_SECONDS
    expires_iso = datetime.fromtimestamp(expires_ts, tz=UTC).isoformat()
    cards: list[dict[str, Any]] = []
    remote = bool(get_settings().REDIS_URL.strip())
    pending_cache = []
    with _LOCK:
        _prune_locked(now)
        for cand_item in candidates_raw:
            is_restore = bool(cand_item.pop("_is_restore_snapshot", False))
            cid = "cand_" + secrets.token_urlsafe(12)
            actual_tier = str(cand_item.get("template_tier") or cand_item.get("tier") or requested_tier)
            cand_focus = describe_question_focus(cand_item)
            cand_fid = family_id_of(cand_item)
            reused = is_restore or stem_family(cand_item["stem"]) in recent
            if is_restore:
                diff_txt = f"还原此前替换掉的原题（{cand_focus}）"
            elif mode == "renumber":
                diff_txt = "同一问法，更换参数数据并重算答案与解析"
            elif mode == "same_module":
                diff_txt = f"同模块换考点：{node.code} {node.name} → {cand_item.get('code')} {cand_item.get('name')}"
            elif mode == "ai_variant":
                diff_txt = f"AI 情境变式：{old_focus} → {cand_focus}"
            elif cand_focus != old_focus:
                diff_txt = f"由「{old_focus}」换为「{cand_focus}」"
            else:
                diff_txt = f"同考点另一独立问法（{cand_focus}）"

            stored = _StoredCandidate(
                candidate_id=cid,
                tenant_id=tenant_id,
                actor_id=actor_id,
                resource_kind=resource_kind,
                resource_id=resource_id,
                slot_index=idx,
                slot_id=str(old.get("slot_id") or "") or None,
                base_revision=cur_rev,
                mode=mode,
                requested_tier=requested_tier,
                actual_tier=actual_tier,
                family_id=cand_fid,
                item=cand_item,
                expires_at=expires_ts,
            )
            if remote:
                pending_cache.append(stored)
            else:
                _CANDIDATES[cid] = stored
            cards.append(
                {
                    "candidate_id": cid,
                    "family_id": cand_fid,
                    "source_label": source_label_of(cand_item),
                    "actual_tier": actual_tier,
                    "requested_tier": requested_tier,
                    "tier_matched": actual_tier == requested_tier,
                    "focus": cand_focus,
                    "change_summary": diff_txt,
                    "reused_seen": reused,
                    "expires_at": expires_iso,
                    "item": cand_item,
                }
            )

    if pending_cache:
        shared_candidates.save(pending_cache, CANDIDATE_TTL_SECONDS)
    tier_mismatch_note = None
    if tmpl_tier and tmpl_tier != plan_tier:
        plan_cn = {"basic": "基础", "medium": "中档", "hard": "压轴"}.get(plan_tier, plan_tier)
        tmpl_cn = {"basic": "基础", "medium": "中档", "hard": "压轴"}.get(tmpl_tier, tmpl_tier)
        tier_mismatch_note = f"目标难度为「{plan_cn}」，当前实际母题为「{tmpl_cn}」"

    return {
        "resource": f"{'paper-drafts' if resource_kind == 'draft' else 'papers'}/{resource_id}",
        "slot_index": idx,
        "slot_id": old.get("slot_id") or f"s{idx + 1}",
        "base_revision": cur_rev,
        "mode": mode,
        "current": {
            "code": node.code,
            "name": node.name,
            "module": node.module,
            "family_id": old_fid,
            "focus": old_focus,
            "tier": plan_tier,
            "template_tier": tmpl_tier or plan_tier,
            "effective_tier": requested_tier,
            "tier_mismatch_note": tier_mismatch_note,
            "points": int(old.get("points") or 5),
            "question_kind": old.get("question_kind") or ("single_choice" if old.get("choices") else "blank"),
        },
        "candidates": cards,
        "exhausted": len(cards) == 0,
        "seen_available_count": seen_available_count,
        "cross_tier_available_count": cross_tier_available_count,
        "open_bank_available_count": open_bank_available_count,
        "open_bank_status": open_bank_status,
        "include_open_bank": include_open_bank,
        "reason_code": reason_code,
        "message": message,
    }


def apply_candidate(
    db: Session,
    p: Paper | PaperDraft,
    *,
    tenant_id: int,
    actor_id: int,
    item_ref: str | int,
    candidate_id: str,
    expected_revision: int,
    operation_id: str | None = None,
) -> dict[str, Any]:
    """Atomically apply a previously previewed candidate bound to (tenant, actor, resource, slot, revision)."""
    from app.services.paper_documents import _commit_with_revision, summary

    if isinstance(p, Paper) and p.submission_id:
        raise HTTPException(409, "这份练习已提交，禁止修改")

    resource_kind = "draft" if isinstance(p, PaperDraft) else "paper"
    resource_id = p.exam_id if isinstance(p, PaperDraft) else p.id
    op_clean = (operation_id or "").strip() or None
    op_key = (tenant_id, actor_id, resource_kind, resource_id, op_clean) if op_clean else None

    now = time.time()
    remote = bool(get_settings().REDIS_URL.strip())
    signature = [candidate_id, str(item_ref), expected_revision]
    if remote:
        receipt, raw = shared_candidates.read(candidate_id, op_key)
        stored = _StoredCandidate(**raw) if raw else None
    else:
        with _LOCK:
            _prune_locked(now)
            receipt = _IDEMPOTENCY[op_key][1] if op_key and op_key in _IDEMPOTENCY else None
            stored = _CANDIDATES.get(candidate_id)
    if receipt:
        if receipt["signature"] != signature:
            raise HTTPException(409, "该请求标识已用于其他题位、版本或候选")
        return receipt["result"]

    if stored is None or stored.expires_at <= now:
        raise HTTPException(410, "候选预览已过期，请重新获取候选。")

    if (
        stored.tenant_id != tenant_id
        or stored.actor_id != actor_id
        or stored.resource_kind != resource_kind
        or stored.resource_id != resource_id
    ):
        raise HTTPException(403, "无权应用该候选，请重新获取当前试卷的候选。")

    items = ensure_item_identities(list(p.items or []))
    idx = resolve_item_index(items, item_ref)
    if idx != stored.slot_index:
        raise HTTPException(409, "题位顺序已变动，请重新预览候选。")

    cur_rev = int(getattr(p, "revision", 1) or 1)
    if expected_revision != cur_rev or stored.base_revision != cur_rev:
        raise HTTPException(
            409,
            f"试卷版本已更新（当前第 {cur_rev} 版，候选基于第 {stored.base_revision} 版），请重新加载后再换题。",
        )

    old = dict(items[idx])
    new_item = dict(stored.item)
    other_fams = {
        stem_family(str(it.get("stem") or ""))
        for i, it in enumerate(items)
        if i != idx and it.get("stem")
    }
    if stored.mode != "renumber" and stem_family(str(new_item.get("stem") or "")) in other_fams:
        raise HTTPException(409, "本卷其他题位已包含相同问法，请重新获取候选。")

    if stored.mode != "same_module":
        history = old.get("_recent_families")
        recent = [k for k in history[-4:] if isinstance(k, str) and len(k) == 64] if isinstance(history, list) else []
        old_snaps = [
            s for s in (old.get("_recent_snapshots") or [])
            if isinstance(s, dict) and s.get("stem")
        ]
        if stored.mode != "renumber" and old.get("stem"):
            old_sf = stem_family(str(old["stem"]))
            recent.append(old_sf)
            clean_old_snap = {
                k: v for k, v in old.items()
                if k not in ("_recent_families", "_recent_snapshots")
            }
            old_snaps = [
                s for s in old_snaps
                if stem_family(str(s["stem"])) != old_sf
            ]
            old_snaps.append(clean_old_snap)
        if recent:
            new_item["_recent_families"] = recent[-4:]
        if old_snaps:
            # Drop snapshot matching the newly applied item itself
            new_sf = stem_family(str(new_item.get("stem") or ""))
            kept_snaps = [s for s in old_snaps if stem_family(str(s["stem"])) != new_sf][-3:]
            if kept_snaps:
                new_item["_recent_snapshots"] = kept_snaps

    if isinstance(p, Paper) and (stored.mode == "ai_variant" or (
        str(new_item.get("provider") or "").startswith(("ai-verified:", "ai-innovation:", "agent:"))
        and not new_item.get("teacher_approved")
    )):
        from app.services.agent_bridge import stage_direct_variant
        result = stage_direct_variant(db, p, actor_id, idx, new_item)
    else:
        items[idx] = new_item
        _commit_with_revision(db, p, items, expected_revision)
        result = summary(p, "teacher")

    receipt = dict(signature=signature, result=result)
    if remote:
        shared_candidates.finish(candidate_id, op_key, receipt, CANDIDATE_TTL_SECONDS)
    else:
        with _LOCK:
            _CANDIDATES.pop(candidate_id, None)
            if op_key:
                _IDEMPOTENCY[op_key] = (time.time() + CANDIDATE_TTL_SECONDS, receipt)
    return result
