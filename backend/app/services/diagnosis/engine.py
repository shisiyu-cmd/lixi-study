from collections import Counter, defaultdict
from datetime import date

from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.entities import (
    Exam,
    ExamSubmission,
    KnowledgeEdge,
    KnowledgeNode,
    QuestionKnowledgeLink,
    QuestionRecord,
    Student,
)
from app.models.learning import KnowledgeCard, TenantSetting
from app.schemas.schemas import (
    ModuleMasteryItem,
    PrerequisiteRootCause,
    ScoreTrendItem,
    StudentDiagnosisReport,
    WeakKnowledgeItem,
)
from app.seeds.knowledge_graph import SUBJECT_LABELS
from app.services.diagnosis.cognitive import (
    bayesian_effective_mastery,
    bkt_mastery_probability,
    estimate_irt_2pl_theta,
    estimate_potential_gain,
)

from .transfer import evaluate_transfer_evidence, is_observing
from .dashboard import build_teacher_dashboard as build_teacher_dashboard
from .mastery import (
    _calculate_snapshots,
    _countable_submission_clause,
)
from .mastery import recompute_student_mastery as recompute_student_mastery
from app.services.grading_evidence import collect_question_assessments


def build_student_diagnosis_report(
    db: Session,
    student: Student,
    subject: str,
) -> StudentDiagnosisReport:
    """Build complete individual subject weakness report including prerequisite root-cause tracing."""

    submissions = (
        db.query(ExamSubmission)
        .join(Exam, ExamSubmission.exam_id == Exam.id)
        .options(
            joinedload(ExamSubmission.exam),
            selectinload(ExamSubmission.questions).selectinload(QuestionRecord.appeals),
            selectinload(ExamSubmission.questions).joinedload(QuestionRecord.evidence),
            selectinload(ExamSubmission.questions)
            .selectinload(QuestionRecord.knowledge_links)
            .joinedload(QuestionKnowledgeLink.knowledge_node),
        )
        .filter(
            ExamSubmission.tenant_id == student.tenant_id,
            Exam.tenant_id == student.tenant_id,
            ExamSubmission.student_id == student.id,
            Exam.subject == subject,
            Exam.stage == student.stage,
            _countable_submission_clause(),
        )
        .order_by(Exam.exam_date.asc(), ExamSubmission.created_at.asc())
        .all()
    )

    excluded_qids, _ = collect_question_assessments(db, submissions)
    snapshots = _calculate_snapshots(student, subject, submissions, {}, excluded_qids=excluded_qids)
    score_trend: list[ScoreTrendItem] = []
    valid_trend_rates: list[float] = []
    for sub in submissions:
        valid_qs = [q for q in (sub.questions or []) if q.id not in excluded_qids]
        excl_cnt = len(sub.questions or []) - len(valid_qs)
        if excl_cnt > 0:
            eff_obt = round(sum(float(q.obtained_score or 0.0) for q in valid_qs), 1)
            eff_max = round(sum(float(q.max_score or 0.0) for q in valid_qs), 1)
        else:
            eff_obt = round(float(sub.total_obtained or 0.0), 1)
            eff_max = round(float(sub.total_max or 0.0), 1)
        rate = round(100.0 * eff_obt / eff_max, 1) if eff_max > 0 else 0.0
        if eff_max > 0:
            valid_trend_rates.append(rate)
        score_trend.append(
            ScoreTrendItem(
                submission_id=sub.id,
                exam_title=sub.exam.title,
                exam_date=sub.exam.exam_date,
                obtained_score=eff_obt,
                max_score=eff_max,
                score_rate=rate,
                raw_obtained_score=round(float(sub.total_obtained or 0.0), 1),
                raw_max_score=round(float(sub.total_max or 0.0), 1),
                excluded_question_count=excl_cnt,
            )
        )

    avg_score_rate = (
        round(sum(valid_trend_rates) / len(valid_trend_rates), 1) if valid_trend_rates else 0.0
    )

    # Collect chronological observations per node for BKT & Time-Weighted IRT-3PL cognitive modeling
    today = date.today()
    node_obs: dict[int, list[tuple[bool, float, bool, int, int]]] = defaultdict(list)
    irt_responses: list[tuple[float, int, bool, int]] = []
    for sub in submissions:
        days_ago = max(0, (today - sub.exam.exam_date).days)
        for q in sub.questions:
            if q.max_score <= 0 or q.id in excluded_qids:
                continue
            ratio = max(0.0, min(1.0, q.obtained_score / q.max_score))
            is_ch = q.question_type == "choice"
            linked_diffs = []
            for lnk in q.knowledge_links:
                if lnk.knowledge_node and lnk.knowledge_node.subject == subject and lnk.knowledge_node.stage == student.stage:
                    nid = lnk.knowledge_node_id
                    node_obs[nid].append((bool(q.is_correct), ratio, is_ch, sub.id, days_ago))
                    linked_diffs.append(lnk.knowledge_node.difficulty)
            avg_diff = round(sum(linked_diffs) / len(linked_diffs)) if linked_diffs else 3
            irt_responses.append((ratio, avg_diff, is_ch, days_ago))

    evidence = evaluate_transfer_evidence(
        db,
        student,
        subject,
        submissions=[s for s in submissions if s.status == "confirmed"],
        today=today,
        excluded_qids=excluded_qids,
    )
    recently_correct = {nid for nid, ev in evidence.items() if is_observing(ev)}

    # Aggregate module mastery, weak/strong lists, and error distribution
    module_acc: dict[str, dict] = defaultdict(lambda: {"sum": 0.0, "count": 0, "attempts": 0, "weak": 0})
    error_counter: Counter = Counter()
    all_items: list[WeakKnowledgeItem] = []
    mastery_by_node_id: dict[int, float] = {}
    eff_mastery_by_node_id: dict[int, float] = {}
    errors_by_node_id: dict[int, dict[str, int]] = {}

    for snap in snapshots:
        node = snap.knowledge_node
        if not node:
            continue
        mastery_by_node_id[node.id] = snap.mastery_score
        errors_by_node_id[node.id] = dict(snap.error_type_counts or {})
        top_err = None
        if snap.error_type_counts:
            for k, v in snap.error_type_counts.items():
                error_counter[k] += v
            top_err = max(snap.error_type_counts.items(), key=lambda kv: kv[1])[0]

        score_rate = (
            round(100.0 * snap.total_score_earned / snap.total_score_possible, 1)
            if snap.total_score_possible > 0
            else 0.0
        )
        obs_list = node_obs.get(node.id, [])
        bkt_p, bkt_conf = bkt_mastery_probability(obs_list, difficulty=node.difficulty)
        choice_only = bool(obs_list) and all(o[2] for o in obs_list)
        eff_m = bayesian_effective_mastery(
            snap.mastery_score,
            snap.attempt_count,
            bkt_p if obs_list else None,
            difficulty=node.difficulty,
            choice_only=choice_only,
        )
        eff_mastery_by_node_id[node.id] = eff_m
        is_conquered = node.id in recently_correct and snap.mastery_score >= 75.0
        if node.id in recently_correct and not is_conquered:
            m_status = "近期连对，待巩固"
        elif is_conquered:
            m_status = "已攻克"
        elif snap.attempt_count <= 1 and bkt_conf < 50.0:
            m_status = "样本待确认"
        elif snap.mastery_score < 75.0:
            m_status = "薄弱优先"
        elif eff_m >= 80.0:
            m_status = "优势保持"
        else:
            m_status = "稳步掌握"

        item = WeakKnowledgeItem(
            knowledge_node_id=node.id,
            code=node.code,
            module=node.module,
            chapter=node.chapter,
            name=node.name,
            difficulty=node.difficulty,
            mastery_score=snap.mastery_score,
            attempt_count=snap.attempt_count,
            correct_count=snap.correct_count,
            score_rate=score_rate,
            top_error_type=top_err,
            bkt_mastery=bkt_p if obs_list else None,
            bkt_confidence=bkt_conf if obs_list else None,
            effective_mastery=eff_m,
            mastery_status=m_status,
            conquered=is_conquered,
        )
        all_items.append(item)
        m = module_acc[node.module]
        m["sum"] += snap.mastery_score
        m["count"] += 1
        m["attempts"] += snap.attempt_count
        if snap.mastery_score < 70.0 and node.id not in recently_correct:
            m["weak"] += 1

    overall_mastery = round(sum(s.mastery_score for s in snapshots) / len(snapshots), 1) if snapshots else 0.0

    module_mastery = [
        ModuleMasteryItem(
            module=mod,
            mastery_score=round(acc["sum"] / acc["count"], 1),
            attempt_count=acc["attempts"],
            weak_count=acc["weak"],
        )
        for mod, acc in module_acc.items()
    ]
    module_mastery.sort(key=lambda x: x.mastery_score)

    # Sort weak points using Bayesian effective_mastery + conquered awareness (prevents 1-item fluke from overriding chronic gaps)
    weak_points = sorted(
        [i for i in all_items if i.mastery_score < 75.0 and i.knowledge_node_id not in recently_correct],
        key=lambda x: (
            x.conquered,
            x.effective_mastery if x.effective_mastery is not None else x.mastery_score,
            x.mastery_score,
            -x.attempt_count,
        ),
    )
    # Sort strong points by Bayesian effective_mastery so verified multi-attempt mastery outranks a single lucky guess
    strong_points = sorted(
        [i for i in all_items if i.mastery_score >= 80.0],
        key=lambda x: (
            -(x.effective_mastery if x.effective_mastery is not None else x.mastery_score),
            -x.attempt_count,
            -x.mastery_score,
        ),
    )

    # Prerequisite root-cause backtracking (up to 3 hops, skipping pure careless/habit errors)
    _HABIT_ERR_HINTS = ("计算", "符号", "审题", "单位", "书写", "规范", "粗心", "格式", "精度", "近似")
    edges = db.query(KnowledgeEdge).filter(KnowledgeEdge.relation_type == "prerequisite").all()
    prereqs_of: dict[int, list[int]] = defaultdict(list)
    for e in edges:
        prereqs_of[e.target_node_id].append(e.source_node_id)

    all_nodes_map = {
        n.id: n
        for n in db.query(KnowledgeNode)
        .filter(KnowledgeNode.subject == subject, KnowledgeNode.stage == student.stage)
        .all()
    }
    card_freq_map = {
        c.node_id: float(c.exam_frequency or 0.75)
        for c in db.query(KnowledgeCard).filter(KnowledgeCard.node_id.in_(list(all_nodes_map.keys()) or [-1])).all()
    }

    root_causes: list[PrerequisiteRootCause] = []
    seen_pairs: set[tuple[int, int]] = set()

    for wp in weak_points[:6]:
        if wp.mastery_score >= 70.0 or wp.conquered:
            continue
        node_errs = errors_by_node_id.get(wp.knowledge_node_id) or {}
        # If every recorded miss on this node was purely a careless/habit error (e.g. sign/unit slip),
        # don't falsely diagnose a missing conceptual prerequisite.
        if node_errs and all(any(h in err_k for h in _HABIT_ERR_HINTS) for err_k in node_errs):
            continue
        # BFS up to depth 3
        queue = [(pid, 1) for pid in prereqs_of.get(wp.knowledge_node_id, [])]
        visited = {wp.knowledge_node_id}
        while queue:
            pid, depth = queue.pop(0)
            if pid in visited:
                continue
            visited.add(pid)
            p_node = all_nodes_map.get(pid)
            if not p_node:
                continue
            p_mastery = mastery_by_node_id.get(pid)
            p_eff = eff_mastery_by_node_id.get(pid)
            # Flag if prerequisite is confirmed weak (<75) OR directly adjacent and untested
            if (p_mastery is not None and p_mastery < 75.0 and pid not in recently_correct) or (
                p_mastery is None and depth == 1
            ):
                pair = (wp.knowledge_node_id, pid)
                if pair not in seen_pairs:
                    seen_pairs.add(pair)
                    if p_mastery is not None:
                        suggestion = (
                            f"「{wp.name}」掌握度 {wp.mastery_score:.0f}%，溯源发现前置基础"
                            f"「{p_node.name}」仅 {p_mastery:.0f}%，建议先补齐前置再练综合题。"
                        )
                    else:
                        suggestion = (
                            f"「{wp.name}」掌握度 {wp.mastery_score:.0f}%，其直接前置「{p_node.name}」"
                            f"尚无检测记录，建议先用 2-3 道基础题摸底排查。"
                        )
                    root_causes.append(
                        PrerequisiteRootCause(
                            target_node_id=wp.knowledge_node_id,
                            target_node_name=wp.name,
                            target_mastery=wp.mastery_score,
                            root_node_id=p_node.id,
                            root_node_name=p_node.name,
                            root_module=p_node.module,
                            root_mastery=p_mastery,
                            suggestion=suggestion,
                        )
                    )
            if depth < 3:
                for grand_pid in prereqs_of.get(pid, []):
                    queue.append((grand_pid, depth + 1))

    # Prioritize confirmed weak prerequisites first, then lowest effective mastery & highest exam frequency
    root_causes.sort(
        key=lambda r: (
            r.root_mastery is None,
            eff_mastery_by_node_id.get(r.root_node_id, r.root_mastery or 999.0),
            -card_freq_map.get(r.root_node_id, 0.75),
        )
    )
    root_causes = root_causes[:6]

    # Generate actionable study advice
    subj_cn = SUBJECT_LABELS.get(subject, subject)
    advice: list[str] = []
    if not submissions:
        advice.append(f"该生暂无{subj_cn}试卷记录，请老师或家长先拍照上传最近 1-2 次测验卷即可生成精准诊断。")
    else:
        if weak_points:
            top_names = "、".join(w.name for w in weak_points[:2])
            advice.append(
                f"优先攻坚模块：当前{subj_cn}最薄弱知识点为「{top_names}」，建议本周安排 15-20 分钟专项题组训练。"
            )
        if root_causes and root_causes[0].root_mastery is not None:
            rc = root_causes[0]
            advice.append(
                f"先修断层补救：先回归「{rc.root_module} · {rc.root_node_name}」（当前 {rc.root_mastery:.0f}%），"
                f"夯实后再回头做「{rc.target_node_name}」，提分效率最高。"
            )
        if error_counter:
            top_err, top_cnt = error_counter.most_common(1)[0]
            advice.append(
                f"高频失分习惯：近阶段最常见错因为「{top_err}」（累计 {top_cnt} 次），建议建立专项检查清单并在草稿纸上规范步骤。"
            )
        if strong_points and len(advice) < 3:
            advice.append(
                f"优势保持：「{strong_points[0].name}」掌握度达 {strong_points[0].mastery_score:.0f}%，日常只需低频滚动保温。"
            )

    # Genuine 5-dimensional STEM ability slicing (概念理解 / 模型公式 / 推理计算 / 实验图像 / 情境创新)
    dimensions: dict[str, list[float]] = {
        "概念理解": [],
        "模型公式": [],
        "推理计算": [],
        "实验图像": [],
        "情境创新": [],
    }
    evidence = []
    habit_errors: Counter = Counter()
    habit_lost_pts = 0.0
    missed_rubric_steps: list[str] = []

    def _classify_stem_dimension(q: QuestionRecord) -> str:
        # Classify strictly by question-intrinsic attributes (NEVER by error_type) to avoid survivor/label bias!
        node_names = " ".join(
            f"{l.knowledge_node.module} {l.knowledge_node.name}"
            for l in (q.knowledge_links or [])
            if l.knowledge_node
        )
        text = f"{q.stem_latex or ''} {q.figure_desc or ''} {node_names}"
        if any(
            k in text
            for k in (
                "新定义", "科技情境", "开放性", "结构不良", "实验创新", "跨学科",
                "可分数列", "再生制动", "电催化", "基因编辑", "生态修复", "若从下列", "任选一个", "请写出一个满足",
            )
        ):
            return "情境创新"
        if (
            q.question_type == "experiment"
            or bool(q.figure_desc)
            or any(k in text for k in ("实验", "图像", "曲线", "系谱", "电路", "探究", "装置", "游标卡尺", "打点计时器"))
        ):
            return "实验图像"
        if q.question_type == "choice" and not any(k in (q.stem_latex or "") for k in ("求", "计算", "解得", "等于多少", "大小为")):
            return "概念理解"
        if q.question_type == "fill" or any(k in text for k in ("模型", "公式", "定律", "守恒", "方程", "临界", "平衡")):
            return "模型公式"
        return "推理计算"

    growth_timeline: list[dict] = []
    prev_rate: float | None = None
    for sub in submissions:
        qs_all = list(sub.questions or [])
        rate = round(100.0 * sub.total_obtained / sub.total_max, 1) if sub.total_max > 0 else 0.0
        err_c = Counter(q.error_type for q in qs_all if not q.is_correct and q.error_type)
        wrong_nodes = {
            l.knowledge_node.name
            for q in qs_all
            if not q.is_correct
            for l in (q.knowledge_links or [])
            if l.knowledge_node
        }
        growth_timeline.append(
            {
                "submission_id": sub.id,
                "exam_title": sub.exam.title,
                "exam_date": sub.exam.exam_date.isoformat(),
                "score_rate": rate,
                "obtained_score": round(sub.total_obtained, 1),
                "max_score": round(sub.total_max, 1),
                "delta_vs_prev": round(rate - prev_rate, 1) if prev_rate is not None else None,
                "correct_count": sum(1 for q in qs_all if q.is_correct),
                "total_questions": len(qs_all),
                "top_error": err_c.most_common(1)[0][0] if err_c else None,
                "weak_nodes_count": len(wrong_nodes),
            }
        )
        prev_rate = rate

    hard_transfer_ratios: list[float] = []
    for sub in reversed(submissions):
        for question in sub.questions:
            ratio = question.obtained_score / max(question.max_score, 0.1)
            dim = _classify_stem_dimension(question)
            dimensions[dim].append(ratio)
            if dim != "情境创新" and any(
                l.knowledge_node and l.knowledge_node.difficulty >= 4 for l in (question.knowledge_links or [])
            ):
                hard_transfer_ratios.append(ratio)
            if not question.is_correct:
                lost = round(question.max_score - question.obtained_score, 2)
                if question.error_type and any(k in question.error_type for k in ("计算", "审题", "单位", "漏", "符号", "书写", "规范", "粗心", "格式", "精度")):
                    habit_errors[question.error_type] += 1
                    habit_lost_pts += lost
                ev_hits = question.evidence.hits if question.evidence and question.evidence.hits else []
                for h in ev_hits:
                    if isinstance(h, dict) and h.get("status") in ("miss", "partial") and h.get("name"):
                        missed_rubric_steps.append(f"第{question.question_no}题漏/偏：{h['name']}")
                evidence.append(
                    dict(
                        exam=sub.exam.title,
                        number=question.question_no,
                        lost=lost,
                        error=question.error_type,
                        tip=question.ai_analysis,
                        nodes=[l.knowledge_node.name for l in question.knowledge_links if l.knowledge_node],
                    )
                )

    # Only fall back to high-difficulty synthesis proxy when the student has zero explicit innovation questions
    if not dimensions["情境创新"] and hard_transfer_ratios:
        dimensions["情境创新"] = hard_transfer_ratios

    abilities_out = {k: round(sum(v) * 100 / len(v), 1) for k, v in dimensions.items() if v}

    # Build Score-Gain ROI Sandbox (official exam scale × blueprint module weight × mastery gap / effort)
    from app.services.tiered_bank import EXAM_BLUEPRINTS

    exam_full_score = (
        150.0 if (student.stage == "senior" and subject == "math")
        else 120.0 if (student.stage == "junior" and subject == "math")
        else 100.0 if student.stage == "senior"
        else 70.0
    )
    ref_bp = next(
        (b for b in EXAM_BLUEPRINTS if b.get("stage") == student.stage and b.get("subject") == subject and b.get("module_weights")),
        None,
    )
    bp_mod_weights: dict[str, float] = dict(ref_bp.get("module_weights") or {}) if ref_bp else {}
    bp_w_sum = sum(bp_mod_weights.values()) or 1.0
    mod_node_counts = Counter(w.module for w in weak_points) or Counter()

    roi_roadmap: list[dict] = []
    for wp in weak_points[:8]:
        target_m = 82.0 if wp.difficulty <= 3 else 75.0
        gap = max(5.0, target_m - wp.mastery_score)
        mod_share = (bp_mod_weights.get(wp.module, bp_w_sum / max(len(bp_mod_weights), 4)) / bp_w_sum) if bp_mod_weights else 0.18
        per_node_weight = mod_share / max(1.0, min(3.0, float(mod_node_counts.get(wp.module, 1))))
        expected_gain = round(max(1.2, min(14.0, exam_full_score * per_node_weight * (gap / 100.0) * 1.15)), 1)
        effort_hours = round(0.8 + 0.45 * wp.difficulty + (0.6 if wp.mastery_score < 40 else 0.0), 1)
        roi_val = round(expected_gain / max(effort_hours, 0.5), 2)
        effort_level = "快提分" if wp.difficulty <= 3 and roi_val >= 2.0 else ("压轴冲刺" if wp.difficulty >= 4 else "稳攻坚")
        roi_roadmap.append(
            {
                "knowledge_node_id": wp.knowledge_node_id,
                "code": wp.code,
                "name": wp.name,
                "module": wp.module,
                "current_mastery": wp.mastery_score,
                "target_mastery": target_m,
                "exam_full_score": int(exam_full_score),
                "expected_point_gain": expected_gain,
                "effort_hours": effort_hours,
                "roi_score": roi_val,
                "effort_level": effort_level,
                "reason": f"该点占「{wp.module}」高频分值，掌握度由 {wp.mastery_score:.0f}% 提至 {target_m:.0f}% 预计在 {int(exam_full_score)} 分卷中多拿 +{expected_gain:g} 分。",
            }
        )
    roi_roadmap.sort(key=lambda r: (-r["roi_score"], -r["expected_point_gain"]))
    roi_roadmap = roi_roadmap[:6]

    cognitive_summary = {
        **estimate_irt_2pl_theta(irt_responses),
        "potential_gain": round(sum(r["expected_point_gain"] for r in roi_roadmap[:3]), 1) if roi_roadmap else estimate_potential_gain(weak_points),
        "bkt_tracked_nodes": len(node_obs),
        "innovation_gap_alert": bool(
            abilities_out.get("概念理解", 0) >= 70
            and abilities_out.get("情境创新") is not None
            and abilities_out["情境创新"] < 65
        ),
    }

    # Build Tri-Role Deterministic Narratives (Parent plain & anti-anxiety / Student encouraging / Teacher pedagogical)
    top_wp = weak_points[0] if weak_points else None
    top_card = db.get(KnowledgeCard, top_wp.knowledge_node_id) if top_wp else None
    top_rc = root_causes[0] if root_causes else None
    latest_sub = score_trend[-1] if score_trend else None
    conquered_cnt = len(strong_points)

    if not submissions:
        parent_nar = {
            "headline": f"暂未收录{student.name}的{subj_cn}试卷，拍一张日常小测即可生成专属提分处方。",
            "core_loss_detail": "上传最近 1–2 次作业或测验后，系统会精确标出人教版对应章节、失分原题与补救步骤。",
            "root_cause_plain": "暂无先修断层记录。",
            "habit_alert": "暂无习惯性失分统计。",
            "tonight_plan": ["拍照上传 1 份近期试卷或错题，建立孩子专属的学情档案。"],
        }
        student_nar = {
            "headline": f"欢迎开启{subj_cn}通关之路！上传第一份练习即可解锁你的知识点星图。",
            "conquered_count": 0,
            "next_target": "完成首次检测",
            "badge_level": "探索新手",
        }
        teacher_nar = {
            "headline": f"{student.name} 暂无 {subj_cn} 已确认测验记录。",
            "intervention_order": [],
            "teaching_focus": "建议先安排摸底测验或上传最近一次作业卷。",
        }
    else:
        book_ref = f"{top_card.textbook_book} · {top_card.section_title}" if top_card and top_card.textbook_book else (f"{top_wp.module} · {top_wp.chapter}" if top_wp else subj_cn)
        if top_wp:
            related_evs = [e for e in evidence if top_wp.name in (e.get("nodes") or [])][:3]
            q_refs = "、".join(f"《{e['exam']}》第{e['number']}题（扣{e['lost']:g}分）" for e in related_evs)
            step_note = f" 关键失分动作：{'；'.join(missed_rubric_steps[:2])}。" if missed_rubric_steps else ""
            core_loss_detail = (
                f"最核心失分区位于人教版【{book_ref}】下的「{top_wp.name}」（当前掌握度 {top_wp.mastery_score:.0f}%）。"
                + (f"近期在 {q_refs} 出现失分。" if q_refs else "")
                + step_note
            )
        else:
            core_loss_detail = f"本次{subj_cn}各知识点均已达到 75% 以上良好掌握线，暂无严重失分区！"

        if top_rc and top_rc.root_mastery is not None:
            root_cause_plain = f"底层先修根因：前置基础「{top_rc.root_module} · {top_rc.root_node_name}」掌握度仅 {top_rc.root_mastery:.0f}%，先花 8 分钟夯实这一步，再攻克「{top_rc.target_node_name}」会事半功倍。"
        elif top_rc:
            root_cause_plain = f"建议先用 2 道基础题快速检查前置知识点「{top_rc.root_node_name}」，排除隐性断层。"
        else:
            root_cause_plain = "基础前置链条完整，未发现明显跨年级断层，重点提升中档综合题熟练度即可。"

        if habit_errors:
            h_desc = "、".join(f"{k}({v}次)" for k, v in habit_errors.most_common(2))
            habit_alert = f"习惯性非智力失分：近期出现 {h_desc}，累计白丢约 {habit_lost_pts:.1f} 分，养成审题圈画与草稿分栏即可快速挽回。"
        else:
            habit_alert = "作答习惯总体规范，未见频繁粗心或单位漏写失分。"

        tonight_plan = []
        if top_wp:
            tonight_plan.append(f"① 精读 5 分钟：回顾人教版【{book_ref}】「{top_wp.name}」精讲卡与易错陷阱；")
            tonight_plan.append(f"② 靶向练 10 分钟：完成 3~5 道「{top_wp.name}」换数巩固小卷（支持打印或端内自测）；")
        if top_rc:
            tonight_plan.append(f"③ 补前置 5 分钟：顺带清掉先修前置点「{top_rc.root_node_name}」的 2 道基础保底题。")
        if not tonight_plan:
            tonight_plan.append("今晚只需花 10 分钟清理「错题复习队列」中的到期错题，保持手感即可。")

        latest_str = f"最近一次《{latest_sub.exam_title}》得分 {latest_sub.obtained_score:g}/{latest_sub.max_score:g}（{latest_sub.score_rate:.0f}%）" if latest_sub else f"近期平均得分率 {avg_score_rate:.0f}%"
        parent_nar = {
            "headline": f"{student.name} {subj_cn}学情解读：{latest_str}，综合掌握度 {overall_mastery:.0f}%。不纠结名次，盯紧下方 1~2 个具体突破口即可稳步提分。",
            "core_loss_detail": core_loss_detail,
            "root_cause_plain": root_cause_plain,
            "habit_alert": habit_alert,
            "tonight_plan": tonight_plan,
        }

        badge_level = (
            "学霸领航者" if overall_mastery >= 85 and conquered_cnt >= 4
            else "稳步进阶者" if overall_mastery >= 70 or conquered_cnt >= 2
            else "攻坚破局者"
        )
        student_nar = {
            "headline": (
                f"太棒了！你在{subj_cn}已经点亮了 {conquered_cnt} 个高掌握知识点！"
                + (f" 下一步只要连对 2 道「{top_wp.name}」变式题，就能把它从红变绿！" if top_wp else " 保持节奏，冲击满分！")
            ),
            "conquered_count": conquered_cnt,
            "next_target": top_wp.name if top_wp else "冲刺压轴拓展",
            "badge_level": badge_level,
        }

        intervention_order = []
        if top_rc:
            intervention_order.append(f"前置补基：{top_rc.root_node_name}")
        for wp in weak_points[:3]:
            if not any(wp.name in x for x in intervention_order):
                intervention_order.append(f"主攻突破：{wp.name} ({wp.mastery_score:.0f}%)")
        teacher_nar = {
            "headline": f"IRT-3PL 能力值 {cognitive_summary.get('ability_score', 50)} 分（{cognitive_summary.get('ability_level', '中等')}），预计攻克 Top3 薄弱点可提分 +{cognitive_summary.get('potential_gain', 0)} 分。",
            "intervention_order": intervention_order,
            "teaching_focus": (
                f"课堂/1对1优先讲评「{top_wp.name}」，结合学生高频错因「{top_wp.top_error_type or '综合应用'}」安排分层变式巩固。"
                if top_wp
                else "该生本学科掌握均衡，可直接派发中高考压轴拔高蓝图卷。"
            ),
        }

    tenant_setting = db.get(TenantSetting, student.tenant_id)
    show_ranking = bool(tenant_setting.show_ranking_to_family) if tenant_setting else False

    return StudentDiagnosisReport(
        abilities=abilities_out,
        evidence=evidence,
        cognitive_summary=cognitive_summary,
        narratives={"parent": parent_nar, "student": student_nar, "teacher": teacher_nar},
        show_ranking=show_ranking,
        roi_roadmap=roi_roadmap,
        growth_timeline=growth_timeline,
        student_id=student.id,
        student_name=student.name,
        stage=student.stage,
        grade_label=student.grade_label,
        subject=subject,
        submission_count=len(submissions),
        average_score_rate=avg_score_rate,
        overall_mastery=overall_mastery,
        module_mastery=module_mastery,
        weak_points=weak_points,
        consolidation_points=[
            i for i in all_items if i.mastery_score < 75.0 and i.knowledge_node_id in recently_correct
        ],
        strong_points=strong_points,
        error_type_distribution=dict(error_counter),
        root_causes=root_causes,
        score_trend=score_trend,
        actionable_advice=advice,
    )
