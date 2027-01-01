"""Pure-Python blind evaluation gate & independent spatial region alignment (T01).

Strictly decoupled from FastAPI, SQLAlchemy, app lifecycle, and production databases.
Supports both v1 (legacy manifest/predictions) and v2 (regions, decisions, run_manifest)
contracts without breaking the legacy report-only CLI mode.

Exit-code convention for strict ``--gate`` runs:
  - 0: passed
  - 1: failed quality threshold (score error, region-label mismatch, missing predictions,
       committed auto-confirm error, ambiguity, cross-page incomplete, etc.)
  - 2: invalid data/contract, unverifiable alignment, missing evidence/files, or
       insufficient real evidence for release profile
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any
import uuid

SCHEMA_VERSION = 2

DEFAULT_FIXTURE_THRESHOLDS: dict[str, Any] = {
    "fixed_iou_min": 0.75,
    "free_iou_min": 0.50,
    "ambiguity_margin": 0.10,
    "score_tolerance": 0.01,
    "high_confidence_threshold": 0.85,
    "min_question_recall": 1.0,
    "min_physical_coverage": 1.0,
    "min_independent_alignment": 1.0,
    "max_matched_score_mae": 0.0,
    "max_penalized_score_mae": 0.0,
    "max_matched_normalized_mae": 0.0,
    "max_false_full_credits": 0,
    "max_unmatched_predictions": 0,
    "max_committed_auto_errors": 0,
    "max_silent_omissions": 0,
    "max_wrong_binding_errors": 0,
    "min_papers": 1,
    "min_questions": 1,
    "require_real_origin": False,
    "require_decision_events": False,
}

DEFAULT_RELEASE_THRESHOLDS: dict[str, Any] = {
    "fixed_iou_min": 0.75,
    "free_iou_min": 0.50,
    "ambiguity_margin": 0.10,
    "score_tolerance": 0.01,
    "high_confidence_threshold": 0.85,
    "min_question_recall": 0.99,
    "min_physical_coverage": 0.98,
    "min_independent_alignment": 0.98,
    "max_matched_score_mae": None,
    "max_penalized_score_mae": None,
    "max_matched_normalized_mae": 0.02,
    "max_false_full_credits": 0,
    "max_unmatched_predictions": 0,
    "max_committed_auto_errors": 0,
    "max_silent_omissions": 0,
    "max_wrong_binding_errors": 0,
    "min_papers": 30,
    "min_questions": 300,
    "require_real_origin": True,
    "require_decision_events": True,
}


@dataclass(frozen=True)
class RegionBox:
    page: str
    role: str
    bbox: tuple[float, float, float, float]
    fragment_index: int = 0
    page_digest: str = ""


@dataclass
class GTQuestion:
    paper_id: str
    question_id: str
    display_no: str
    slot_id: str | None
    max_score: Decimal
    expected_score: Decimal
    acceptable_marks: list[Decimal]
    regions: list[RegionBox]
    layout_kind: str = "fixed"


@dataclass
class PredQuestion:
    paper_id: str
    prediction_id: str
    reported_no: str
    reported_slot_id: str | None
    obtained_score: Decimal
    confidence: float | None
    regions: list[RegionBox]
    decision: str | None = None
    source_backend: str = "unknown"
    fallback_chain: list[str] = field(default_factory=list)


def _canonical_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    """Atomically write JSON report via same-directory temp file + os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp"
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _parse_finite_decimal(val: Any) -> Decimal | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, float) and not math.isfinite(val):
        return None
    try:
        d = Decimal(str(val).strip())
    except (InvalidOperation, ValueError, AttributeError):
        return None
    if not d.is_finite():
        return None
    return d


def _parse_bbox(raw: Any) -> tuple[float, float, float, float] | None:
    if not isinstance(raw, (list, tuple)) or len(raw) != 4:
        return None
    nums: list[float] = []
    for x in raw:
        if isinstance(x, bool) or not isinstance(x, (int, float)):
            return None
        fx = float(x)
        if not math.isfinite(fx):
            return None
        nums.append(fx)
    x1, y1, x2, y2 = nums
    if x2 <= x1 or y2 <= y1:
        return None
    return (x1, y1, x2, y2)


def compute_iou(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ix1 = max(ax1, bx1)
    iy1 = max(ay1, by1)
    ix2 = min(ax2, bx2)
    iy2 = min(ay2, by2)
    iw = max(0.0, ix2 - ix1)
    ih = max(0.0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0.0:
        return 0.0
    area_a = max(0.0, (ax2 - ax1) * (ay2 - ay1))
    area_b = max(0.0, (bx2 - bx1) * (by2 - by1))
    union = area_a + area_b - inter
    return inter / union if union > 0.0 else 0.0


def max_weight_bipartite_match(weights: list[list[float]]) -> list[tuple[int, int, float]]:
    """Deterministic exact maximum-weight 1-to-1 matching (Hungarian / Kuhn-Munkres).

    Returns list of ``(row_idx, col_idx, weight)`` for strictly positive matched pairs.
    """
    n_rows = len(weights)
    if n_rows == 0:
        return []
    n_cols = len(weights[0])
    if n_cols == 0:
        return []

    transposed = False
    mat = weights
    if n_rows > n_cols:
        transposed = True
        mat = [[weights[r][c] for r in range(n_rows)] for c in range(n_cols)]
        n_rows, n_cols = n_cols, n_rows

    # Convert to minimization cost matrix of size n_rows x n_cols (n_rows <= n_cols)
    max_w = max((max(row) for row in mat), default=0.0)
    cost = [[max_w - max(0.0, val) for val in row] for row in mat]

    u = [0.0] * (n_rows + 1)
    v = [0.0] * (n_cols + 1)
    p = [0] * (n_cols + 1)
    way = [0] * (n_cols + 1)

    for i in range(1, n_rows + 1):
        p[0] = i
        j0 = 0
        minv = [float("inf")] * (n_cols + 1)
        used = [False] * (n_cols + 1)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta = float("inf")
            j1 = 0
            for j in range(1, n_cols + 1):
                if not used[j]:
                    cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
                    if cur < minv[j] - 1e-12:
                        minv[j] = cur
                        way[j] = j0
                    if minv[j] < delta - 1e-12:
                        delta = minv[j]
                        j1 = j
            for j in range(n_cols + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break

    pairs: list[tuple[int, int, float]] = []
    for j in range(1, n_cols + 1):
        if p[j] != 0:
            r_idx = p[j] - 1
            c_idx = j - 1
            w = mat[r_idx][c_idx]
            if w > 0.0:
                if transposed:
                    pairs.append((c_idx, r_idx, w))
                else:
                    pairs.append((r_idx, c_idx, w))
    pairs.sort(key=lambda item: (item[0], item[1]))
    return pairs


def _extract_regions(raw_item: dict[str, Any], *, is_gt: bool) -> tuple[list[RegionBox], str | None]:
    """Extract normalized spatial regions from v2 ``required_regions``/``regions`` or v1 ``bbox``."""
    raw_list = raw_item.get("required_regions") if is_gt else raw_item.get("regions")
    if raw_list is None and is_gt:
        raw_list = raw_item.get("regions")
    if raw_list is not None:
        if not isinstance(raw_list, list) or len(raw_list) == 0:
            return [], "invalid_bbox"
        boxes: list[RegionBox] = []
        for idx, reg in enumerate(raw_list):
            if not isinstance(reg, dict):
                return [], "invalid_bbox"
            raw_b = reg.get("normalized_bbox") if "normalized_bbox" in reg else reg.get("bbox")
            bbox = _parse_bbox(raw_b)
            if bbox is None:
                return [], "invalid_bbox"
            page = str(reg.get("source_page_id") or reg.get("page") or raw_item.get("page") or "").strip()
            if not page:
                return [], "invalid_bbox"
            role = str(reg.get("role") or "answer").strip().lower() or "answer"
            frag = reg.get("fragment_index", idx)
            if type(frag) is not int or frag < 0:
                return [], "invalid_fragment_index"
            p_dig = str(reg.get("page_digest") or "").strip()
            boxes.append(RegionBox(page=page, role=role, bbox=bbox, fragment_index=frag, page_digest=p_dig))
        return boxes, None

    if "bbox" in raw_item or "normalized_bbox" in raw_item:
        raw_b = raw_item.get("normalized_bbox") if "normalized_bbox" in raw_item else raw_item.get("bbox")
        bbox = _parse_bbox(raw_b)
        if bbox is None:
            return [], "invalid_bbox"
        page = str(raw_item.get("source_page_id") or raw_item.get("page") or "1").strip()
        if not page:
            return [], "invalid_bbox"
        role = str(raw_item.get("role") or "answer").strip().lower() or "answer"
        frag = raw_item.get("fragment_index", 0)
        if type(frag) is not int or frag < 0:
            return [], "invalid_fragment_index"
        digest = str(raw_item.get("page_digest") or "").strip()
        return [RegionBox(page=page, role=role, bbox=bbox, fragment_index=frag, page_digest=digest)], None

    return [], "unverifiable_alignment"


def _load_thresholds(profile: str, thresholds_path: Path | None) -> tuple[dict[str, Any], str | None]:
    base = dict(DEFAULT_RELEASE_THRESHOLDS if profile == "release" else DEFAULT_FIXTURE_THRESHOLDS)
    if thresholds_path is None:
        return base, None
    if not thresholds_path.is_file():
        return base, f"阈值配置文件不存在：{thresholds_path}"
    try:
        overrides = json.loads(thresholds_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return base, f"阈值配置文件 JSON 无效：{exc}"
    if not isinstance(overrides, dict):
        return base, "阈值配置文件必须为 JSON 对象"
    unknown = set(overrides.keys()) - set(base.keys())
    if unknown:
        return base, f"存在未知阈值字段：{', '.join(sorted(unknown))}"
    for key, val in overrides.items():
        default = base[key]
        if type(default) is bool:
            valid = type(val) is bool and (profile != "release" or val)
        elif type(default) is int:
            minimum = 1 if key in ("min_papers", "min_questions") else 0
            valid = type(val) is int and minimum <= val <= 2**31 - 1
            if profile == "release" and minimum == 0:
                valid = valid and val == 0
        elif default is None and val is None:
            valid = True
        else:
            valid = type(val) in (int, float) and 0 <= val <= 1e9
            if key not in ("max_matched_score_mae", "max_penalized_score_mae"):
                valid = valid and val <= 1
            if key in ("fixed_iou_min", "free_iou_min"):
                valid = valid and val > 0
            if key == "score_tolerance" and profile == "release":
                valid = valid and val <= default
        if not valid:
            return base, f"门禁阈值无效或试图关闭发布保护：{key}"
    base.update(overrides)
    return base, None


_AUTO_ACTORS = {"system", "auto", "omr", "rule_engine"}


def _final_decisions(
    events: list[Any], papers: dict[str, list[PredQuestion]], run_ids: set[str],
) -> tuple[list[tuple[str, str, set[str], bool]], str | None]:
    """One final disposition per prediction. A paper-wide event must opt in explicitly."""
    known = {pid: {pred.prediction_id for pred in rows} for pid, rows in papers.items()}
    covered: dict[str, set[str]] = {pid: set() for pid in known}
    ids: set[str] = set()
    decisions = []
    for event in events:
        if not isinstance(event, dict):
            return [], "invalid_decision_events"
        dec_id = str(event.get("decision_id") or "").strip()
        pid = str(event.get("paper_id") or "").strip()
        actor = str(event.get("actor_kind") or event.get("source") or "").strip().lower()
        after = str(event.get("after") or "").strip().lower()
        if (not dec_id or dec_id in ids or pid not in known
                or actor not in _AUTO_ACTORS | {"teacher", "human", "reviewer"}
                or after not in {"confirmed", "review_needed", "pending", "pending_review", "manual_review", "rejected"}):
            return [], "invalid_decision_events"
        if event.get("run_id"):
            run_ids.add(str(event["run_id"]).strip())
        if len(run_ids) > 1:
            return [], "inconsistent_run_id"
        ids.add(dec_id)
        refs = event.get("prediction_ids")
        if event.get("scope") == "paper" and refs is None:
            targets = known[pid]
        elif isinstance(refs, list) and all(isinstance(ref, str) for ref in refs):
            targets = {ref.strip() for ref in refs}
            if len(targets) != len(refs) or (event.get("scope") == "paper" and targets != known[pid]):
                return [], "invalid_decision_events"
        else:
            return [], "invalid_decision_events"
        if not targets or not targets <= known[pid] or targets & covered[pid]:
            return [], "invalid_decision_events"
        covered[pid].update(targets)
        decisions.append((dec_id, pid, targets, actor in _AUTO_ACTORS and after == "confirmed"))
    if covered != known:
        return [], "incomplete_decision_events"
    return decisions, None


def _build_report(
    *,
    profile: str,
    run_id: str,
    input_hash: str,
    policy_hash: str,
    dataset_origin: str,
    evaluated_backend: str,
    sample_counts: dict[str, Any],
    metrics: dict[str, Any],
    decision_evidence_status: str,
    committed_auto_errors: int | None,
    high_confidence_score_errors: int,
    violations: list[dict[str, Any]],
    verdict: str,
    exit_code: int,
    extra: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], int]:
    reason_codes: list[str] = []
    for v in violations:
        code = str(v.get("code") or "")
        if code and code not in reason_codes:
            reason_codes.append(code)
    if not reason_codes and verdict == "passed":
        reason_codes = ["passed"]
    primary_reason = reason_codes[0] if reason_codes else verdict
    ok = exit_code == 0 and verdict == "passed"
    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "report_mode": "gate",
        "profile": profile,
        "run_id": run_id,
        "input_hash": input_hash,
        "policy_hash": policy_hash,
        "evaluated_backend": evaluated_backend,
        "dataset_origin": dataset_origin,
        "sample_counts": sample_counts,
        "metrics": metrics,
        "decision_evidence_status": decision_evidence_status,
        "committed_auto_errors": committed_auto_errors,
        "high_confidence_score_errors": high_confidence_score_errors,
        "violations": violations,
        "reason_codes": reason_codes,
        "primary_reason": primary_reason,
        "verdict": verdict,
        "ok": ok,
    }
    if extra:
        report.update(extra)
    return report, exit_code


def _is_score_match(
    obtained: Decimal,
    expected: Decimal,
    acceptable_marks: list[Decimal],
    tol: Decimal,
) -> tuple[bool, Decimal]:
    targets = acceptable_marks if acceptable_marks else [expected]
    diffs = [abs(obtained - t) for t in targets]
    best_diff = min(diffs)
    return best_diff <= tol, best_diff


def evaluate_blind_gate(
    dataset_dir: Path,
    *,
    profile: str = "fixture",
    thresholds_path: Path | None = None,
    run_id: str | None = None,
) -> tuple[dict[str, Any], int]:
    """Run strict blind evaluation gate on ``dataset_dir``.

    Returns ``(report_dict, exit_code)`` where exit_code is 0 (pass), 1 (quality fail),
    or 2 (data/evidence/config error).
    """
    rid = (run_id or "").strip() or f"blind-{uuid.uuid4().hex[:12]}"
    if profile not in ("fixture", "release"):
        return _build_report(
            profile=str(profile),
            run_id=rid,
            input_hash="",
            policy_hash="",
            dataset_origin="unknown",
            evaluated_backend="unknown",
            sample_counts={"papers": 0, "total_questions": 0},
            metrics={},
            decision_evidence_status="unknown",
            committed_auto_errors=None,
            high_confidence_score_errors=0,
            violations=[{"code": "invalid_profile", "severity": "error", "message": f"未知门禁配置：{profile}"}],
            verdict="invalid_input",
            exit_code=2,
        )

    thresholds, th_err = _load_thresholds(profile, thresholds_path)
    policy_hash = _sha256_text(_canonical_json({"profile": profile, "thresholds": thresholds}))
    if th_err is not None:
        return _build_report(
            profile=profile,
            run_id=rid,
            input_hash="",
            policy_hash=policy_hash,
            dataset_origin="unknown",
            evaluated_backend="unknown",
            sample_counts={"papers": 0, "total_questions": 0},
            metrics={},
            decision_evidence_status="unknown",
            committed_auto_errors=None,
            high_confidence_score_errors=0,
            violations=[{"code": "invalid_thresholds", "severity": "error", "message": th_err}],
            verdict="invalid_input",
            exit_code=2,
        )

    manifest_file = dataset_dir / "manifest.json"
    pred_file = dataset_dir / "predictions.json"
    decisions_file = dataset_dir / "decisions.json"
    run_manifest_file = dataset_dir / "run_manifest.json"

    # Compute stable input hash across present dataset files
    hash_parts: dict[str, str] = {}
    for fname, fpath in (
        ("manifest.json", manifest_file),
        ("predictions.json", pred_file),
        ("decisions.json", decisions_file),
        ("run_manifest.json", run_manifest_file),
    ):
        if fpath.is_file():
            hash_parts[fname] = hashlib.sha256(fpath.read_bytes()).hexdigest()
    input_hash = _sha256_text(_canonical_json(hash_parts))

    if not manifest_file.is_file():
        return _build_report(
            profile=profile,
            run_id=rid,
            input_hash=input_hash,
            policy_hash=policy_hash,
            dataset_origin="unknown",
            evaluated_backend="unknown",
            sample_counts={"papers": 0, "total_questions": 0},
            metrics={},
            decision_evidence_status="unknown",
            committed_auto_errors=None,
            high_confidence_score_errors=0,
            violations=[
                {"code": "manifest_file_missing", "severity": "error", "message": f"缺少真值清单：{manifest_file.name}"}
            ],
            verdict="invalid_input",
            exit_code=2,
        )

    try:
        raw_manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    except Exception as exc:
        return _build_report(
            profile=profile,
            run_id=rid,
            input_hash=input_hash,
            policy_hash=policy_hash,
            dataset_origin="unknown",
            evaluated_backend="unknown",
            sample_counts={"papers": 0, "total_questions": 0},
            metrics={},
            decision_evidence_status="unknown",
            committed_auto_errors=None,
            high_confidence_score_errors=0,
            violations=[{"code": "invalid_manifest_json", "severity": "error", "message": f"真值清单 JSON 无法解析：{exc}"}],
            verdict="invalid_input",
            exit_code=2,
        )

    # Parse manifest (v1 list or v2 dict)
    dataset_origin = "synthetic"
    manifest_papers_raw: list[Any]
    if isinstance(raw_manifest, list):
        manifest_papers_raw = raw_manifest
    elif isinstance(raw_manifest, dict):
        dataset_origin = str(raw_manifest.get("origin") or "synthetic").strip().lower() or "synthetic"
        papers_field = raw_manifest.get("papers")
        if not isinstance(papers_field, list):
            return _build_report(
                profile=profile,
                run_id=rid,
                input_hash=input_hash,
                policy_hash=policy_hash,
                dataset_origin=dataset_origin,
                evaluated_backend="unknown",
                sample_counts={"papers": 0, "total_questions": 0},
                metrics={},
                decision_evidence_status="unknown",
                committed_auto_errors=None,
                high_confidence_score_errors=0,
                violations=[{"code": "empty_manifest", "severity": "error", "message": "真值清单缺少 papers 数组"}],
                verdict="invalid_input",
                exit_code=2,
            )
        manifest_papers_raw = papers_field
    else:
        return _build_report(
            profile=profile,
            run_id=rid,
            input_hash=input_hash,
            policy_hash=policy_hash,
            dataset_origin="unknown",
            evaluated_backend="unknown",
            sample_counts={"papers": 0, "total_questions": 0},
            metrics={},
            decision_evidence_status="unknown",
            committed_auto_errors=None,
            high_confidence_score_errors=0,
            violations=[{"code": "invalid_manifest_json", "severity": "error", "message": "真值清单格式无效"}],
            verdict="invalid_input",
            exit_code=2,
        )

    if len(manifest_papers_raw) == 0:
        return _build_report(
            profile=profile,
            run_id=rid,
            input_hash=input_hash,
            policy_hash=policy_hash,
            dataset_origin=dataset_origin,
            evaluated_backend="unknown",
            sample_counts={"papers": 0, "total_questions": 0},
            metrics={},
            decision_evidence_status="unknown",
            committed_auto_errors=None,
            high_confidence_score_errors=0,
            violations=[{"code": "empty_manifest", "severity": "error", "message": "真值清单为空（0 份试卷）"}],
            verdict="invalid_input",
            exit_code=2,
        )

    contract_violations: list[dict[str, Any]] = []
    gt_by_paper: dict[str, list[GTQuestion]] = {}
    total_gt_questions = 0
    seen_papers: set[str] = set()

    for p_idx, p_raw in enumerate(manifest_papers_raw):
        if not isinstance(p_raw, dict):
            contract_violations.append(
                {"code": "invalid_manifest_json", "severity": "error", "message": f"第 {p_idx + 1} 份真值试卷不是对象"}
            )
            continue
        pid = str(p_raw.get("paper_id") or p_raw.get("id") or "").strip()
        if not pid:
            contract_violations.append(
                {"code": "invalid_manifest_json", "severity": "error", "message": f"第 {p_idx + 1} 份真值试卷缺少 paper_id/id"}
            )
            continue
        if pid in seen_papers:
            contract_violations.append(
                {"code": "duplicate_paper", "severity": "error", "paper_id": pid, "message": f"真值清单存在重复试卷：{pid}"}
            )
            continue
        seen_papers.add(pid)
        raw_qs = p_raw.get("questions")
        if not isinstance(raw_qs, list) or len(raw_qs) == 0:
            contract_violations.append(
                {"code": "empty_manifest", "severity": "error", "paper_id": pid, "message": f"试卷 {pid} 题目清单为空"}
            )
            continue
        layout_kind = str(p_raw.get("layout_kind") or "fixed").strip().lower()
        seen_qids: set[str] = set()
        seen_qnos: set[str] = set()
        paper_qs: list[GTQuestion] = []
        for q_raw in raw_qs:
            if not isinstance(q_raw, dict):
                contract_violations.append(
                    {"code": "invalid_manifest_json", "severity": "error", "paper_id": pid, "message": "真值题目不是对象"}
                )
                continue
            dno = str(q_raw.get("display_no") or q_raw.get("question_no") or "").strip()
            qid = str(q_raw.get("question_id") or dno).strip()
            slot_id = str(q_raw.get("slot_id") or "").strip() or None
            if not qid or not dno:
                contract_violations.append(
                    {"code": "invalid_manifest_json", "severity": "error", "paper_id": pid, "message": "真值题目缺少题号"}
                )
                continue
            if qid in seen_qids or dno in seen_qnos:
                contract_violations.append(
                    {
                        "code": "duplicate_question",
                        "severity": "error",
                        "paper_id": pid,
                        "question_no": dno,
                        "message": f"试卷 {pid} 存在重复真值题号：{dno}",
                    }
                )
                continue
            seen_qids.add(qid)
            seen_qnos.add(dno)

            max_sc = _parse_finite_decimal(q_raw.get("max_score"))
            exp_sc = _parse_finite_decimal(q_raw.get("expected_score"))
            if max_sc is None or max_sc <= 0 or exp_sc is None or exp_sc < 0 or exp_sc > max_sc:
                contract_violations.append(
                    {
                        "code": "invalid_score",
                        "severity": "error",
                        "paper_id": pid,
                        "question_no": dno,
                        "message": f"试卷 {pid} 第 {dno} 题真值分值非法",
                    }
                )
                continue

            acc_raw = q_raw.get("acceptable_marks")
            acc_marks: list[Decimal] = []
            if acc_raw is not None:
                if not isinstance(acc_raw, list):
                    contract_violations.append(
                        {"code": "invalid_score", "severity": "error", "paper_id": pid, "question_no": dno, "message": "acceptable_marks 必须为数组"}
                    )
                    continue
                for m_val in acc_raw:
                    md = _parse_finite_decimal(m_val)
                    if md is None or md < 0 or md > max_sc:
                        contract_violations.append(
                            {"code": "invalid_score", "severity": "error", "paper_id": pid, "question_no": dno, "message": "acceptable_marks 含非法分值"}
                        )
                        break
                    acc_marks.append(md)

            regs, reg_err = _extract_regions(q_raw, is_gt=True)
            if reg_err is not None:
                contract_violations.append(
                    {
                        "code": reg_err,
                        "severity": "error",
                        "paper_id": pid,
                        "question_no": dno,
                        "message": f"试卷 {pid} 第 {dno} 题缺少有效真值区域坐标（{reg_err}）",
                    }
                )
                continue

            paper_qs.append(
                GTQuestion(
                    paper_id=pid,
                    question_id=qid,
                    display_no=dno,
                    slot_id=slot_id,
                    max_score=max_sc,
                    expected_score=exp_sc,
                    acceptable_marks=acc_marks,
                    regions=regs,
                    layout_kind=str(q_raw.get("layout_kind") or layout_kind),
                )
            )
            total_gt_questions += 1
        gt_by_paper[pid] = paper_qs

    if not pred_file.is_file():
        return _build_report(
            profile=profile,
            run_id=rid,
            input_hash=input_hash,
            policy_hash=policy_hash,
            dataset_origin=dataset_origin,
            evaluated_backend="unknown",
            sample_counts={"papers": len(gt_by_paper), "total_questions": total_gt_questions},
            metrics={},
            decision_evidence_status="unknown",
            committed_auto_errors=None,
            high_confidence_score_errors=0,
            violations=[
                {"code": "predictions_file_missing", "severity": "error", "message": f"缺少预测结果文件：{pred_file.name}"}
            ],
            verdict="invalid_input",
            exit_code=2,
        )

    try:
        raw_preds = json.loads(pred_file.read_text(encoding="utf-8"))
    except Exception as exc:
        return _build_report(
            profile=profile,
            run_id=rid,
            input_hash=input_hash,
            policy_hash=policy_hash,
            dataset_origin=dataset_origin,
            evaluated_backend="unknown",
            sample_counts={"papers": len(gt_by_paper), "total_questions": total_gt_questions},
            metrics={},
            decision_evidence_status="unknown",
            committed_auto_errors=None,
            high_confidence_score_errors=0,
            violations=[{"code": "invalid_predictions_json", "severity": "error", "message": f"预测文件 JSON 无法解析：{exc}"}],
            verdict="invalid_input",
            exit_code=2,
        )

    # Read optional run_manifest.json
    evaluated_backend = "unknown"
    run_manifest_data: dict[str, Any] = {}
    if run_manifest_file.is_file():
        try:
            rm = json.loads(run_manifest_file.read_text(encoding="utf-8"))
            if isinstance(rm, dict):
                run_manifest_data = rm
                evaluated_backend = str(rm.get("engine_used") or "").strip() or "unknown"
        except Exception:
            contract_violations.append(
                {"code": "invalid_run_manifest", "severity": "error", "message": "run_manifest.json 无法解析"}
            )

    # Normalize predictions into paper_id -> list[dict]
    pred_lists_by_paper: dict[str, list[dict[str, Any]]] = {pid: [] for pid in gt_by_paper}
    embedded_decisions: list[dict[str, Any]] | None = None
    if isinstance(raw_preds, dict):
        if "decisions" in raw_preds and isinstance(raw_preds["decisions"], list):
            embedded_decisions = raw_preds["decisions"]
        if isinstance(raw_preds.get("predictions"), list):
            # v2 flat list of predictions
            for item in raw_preds["predictions"]:
                if not isinstance(item, dict):
                    contract_violations.append(
                        {"code": "invalid_predictions_json", "severity": "error", "message": "预测项不是对象"}
                    )
                    continue
                pid = str(item.get("paper_id") or "").strip()
                pred_lists_by_paper.setdefault(pid, []).append(item)
        elif isinstance(raw_preds.get("papers"), dict):
            for pid, p_obj in raw_preds["papers"].items():
                if isinstance(p_obj, dict) and isinstance(p_obj.get("questions"), list):
                    pred_lists_by_paper.setdefault(str(pid), []).extend(p_obj["questions"])
        else:
            # v1 mapping {paper_id: {questions: [...]}}
            for pid, p_obj in raw_preds.items():
                if pid in ("schema_version", "run_id", "decisions", "metadata"):
                    continue
                if isinstance(p_obj, dict) and isinstance(p_obj.get("questions"), list):
                    pred_lists_by_paper.setdefault(str(pid), []).extend(p_obj["questions"])
                elif isinstance(p_obj, list):
                    pred_lists_by_paper.setdefault(str(pid), []).extend(p_obj)
    else:
        contract_violations.append(
            {"code": "invalid_predictions_json", "severity": "error", "message": "predictions.json 必须为 JSON 对象"}
        )

    # Parse predictions strictly per paper
    preds_by_paper: dict[str, list[PredQuestion]] = {pid: [] for pid in gt_by_paper}
    extra_paper_preds = 0
    backends_seen: set[str] = set()

    for pid, raw_list in pred_lists_by_paper.items():
        if pid not in gt_by_paper:
            if raw_list:
                extra_paper_preds += len(raw_list)
                contract_violations.append(
                    {"code": "unknown_paper_prediction", "severity": "error", "paper_id": pid, "message": f"预测包含未知试卷：{pid}"}
                )
            continue
        gt_max_by_no = {g.display_no: g.max_score for g in gt_by_paper[pid]}
        paper_max_cap = max((g.max_score for g in gt_by_paper[pid]), default=Decimal("0"))
        seen_pred_ids: set[str] = set()
        seen_pred_nos: set[str] = set()
        for idx, p_raw in enumerate(raw_list):
            if not isinstance(p_raw, dict):
                contract_violations.append(
                    {"code": "invalid_predictions_json", "severity": "error", "paper_id": pid, "message": "预测条目不是对象"}
                )
                continue
            rno = str(p_raw.get("reported_no") if p_raw.get("reported_no") is not None else p_raw.get("question_no") or "").strip()
            pred_id = str(p_raw.get("prediction_id") or f"{pid}:pred:{idx}:{rno}").strip()
            rslot = str(p_raw.get("reported_slot_id") or p_raw.get("slot_id") or "").strip() or None
            if not rno:
                contract_violations.append(
                    {"code": "missing_question_no", "severity": "error", "paper_id": pid, "message": f"试卷 {pid} 预测条目缺少题号"}
                )
                continue
            if pred_id in seen_pred_ids or rno in seen_pred_nos:
                contract_violations.append(
                    {
                        "code": "duplicate_prediction",
                        "severity": "error",
                        "paper_id": pid,
                        "question_no": rno,
                        "message": f"试卷 {pid} 存在重复预测题号或 prediction_id：{rno}",
                    }
                )
                continue
            seen_pred_ids.add(pred_id)
            seen_pred_nos.add(rno)

            if "obtained_score" not in p_raw or p_raw.get("obtained_score") is None:
                contract_violations.append(
                    {
                        "code": "missing_score",
                        "severity": "error",
                        "paper_id": pid,
                        "question_no": rno,
                        "message": f"试卷 {pid} 第 {rno} 题预测缺少 obtained_score（禁止默认填 0）",
                    }
                )
                continue
            obt = _parse_finite_decimal(p_raw.get("obtained_score"))
            upper_bound = gt_max_by_no.get(rno, paper_max_cap)
            if obt is None or obt < 0 or (upper_bound > 0 and obt > upper_bound + Decimal("0.0001")):
                contract_violations.append(
                    {
                        "code": "invalid_score",
                        "severity": "error",
                        "paper_id": pid,
                        "question_no": rno,
                        "message": f"试卷 {pid} 第 {rno} 题预测得分越界或非法：{p_raw.get('obtained_score')}",
                    }
                )
                continue

            conf_raw = p_raw.get("confidence")
            conf: float | None = None
            if conf_raw is not None:
                if isinstance(conf_raw, bool) or not isinstance(conf_raw, (int, float)) or not math.isfinite(float(conf_raw)):
                    contract_violations.append(
                        {"code": "invalid_confidence", "severity": "error", "paper_id": pid, "question_no": rno, "message": "置信度非法"}
                    )
                    continue
                conf = float(conf_raw)
                if conf < 0.0 or conf > 1.0:
                    contract_violations.append(
                        {"code": "invalid_confidence", "severity": "error", "paper_id": pid, "question_no": rno, "message": "置信度超出 [0,1]"}
                    )
                    continue

            regs, reg_err = _extract_regions(p_raw, is_gt=False)
            if reg_err is not None:
                contract_violations.append(
                    {
                        "code": reg_err,
                        "severity": "error",
                        "paper_id": pid,
                        "question_no": rno,
                        "message": f"试卷 {pid} 第 {rno} 题预测缺少有效区域坐标（{reg_err}），无法执行独立空间对齐",
                    }
                )
                continue

            chain = p_raw.get("fallback_chain") or []
            if not isinstance(chain, list) or not all(isinstance(v, str) for v in chain):
                contract_violations.append({"code": "invalid_predictions_json", "severity": "error",
                                            "message": "fallback_chain 必须是字符串数组"})
                continue
            src_be = str(p_raw.get("source_backend") or "").strip()
            if src_be:
                backends_seen.add(src_be)
            preds_by_paper[pid].append(
                PredQuestion(
                    paper_id=pid,
                    prediction_id=pred_id,
                    reported_no=rno,
                    reported_slot_id=rslot,
                    obtained_score=obt,
                    confidence=conf,
                    regions=regs,
                    decision=str(p_raw.get("decision") or "").strip() or None,
                    source_backend=src_be or "unknown",
                    fallback_chain=chain,
                )
            )

    if backends_seen and evaluated_backend != "unknown" and evaluated_backend not in backends_seen:
        contract_violations.append({"code": "inconsistent_backend", "severity": "error",
                                    "message": "实际执行后端与逐题来源不一致，请核对回退记录"})
    if backends_seen:
        evaluated_backend = ",".join(sorted(backends_seen))

    # Load optional decision events (decisions.json or embedded in predictions.json)
    decision_events: list[dict[str, Any]] | None = None
    if decisions_file.is_file():
        try:
            raw_dec = json.loads(decisions_file.read_text(encoding="utf-8"))
            if isinstance(raw_dec, list):
                decision_events = raw_dec
            elif isinstance(raw_dec, dict) and isinstance(raw_dec.get("events"), list):
                decision_events = raw_dec["events"]
            else:
                contract_violations.append(
                    {"code": "invalid_decision_events", "severity": "error", "message": "decisions.json 必须为事件数组"}
                )
        except Exception as exc:
            contract_violations.append(
                {"code": "invalid_decision_events", "severity": "error", "message": f"decisions.json 无法解析：{exc}"}
            )
    elif embedded_decisions is not None:
        decision_events = embedded_decisions

    # Fail fast with exit 2 if any contract / input integrity violation occurred
    if contract_violations:
        return _build_report(
            profile=profile,
            run_id=rid,
            input_hash=input_hash,
            policy_hash=policy_hash,
            dataset_origin=dataset_origin,
            evaluated_backend=evaluated_backend,
            sample_counts={
                "papers": len(gt_by_paper),
                "total_questions": total_gt_questions,
                "extra_paper_predictions": extra_paper_preds,
            },
            metrics={},
            decision_evidence_status="unknown" if decision_events is None else "present",
            committed_auto_errors=None,
            high_confidence_score_errors=0,
            violations=contract_violations,
            verdict="invalid_input",
            exit_code=2,
        )

    # Release profile evidence checks (synthetic data can NEVER pass release gate!)
    release_evidence_violations: list[dict[str, Any]] = []
    if thresholds.get("require_real_origin") and dataset_origin != "real":
        release_evidence_violations.append(
            {
                "code": "insufficient_real_evidence",
                "severity": "error",
                "message": f"合成样本（origin={dataset_origin}）禁止用于 release 发布门禁：当前仅合成通过，真实未验证。",
            }
        )
    if len(gt_by_paper) < int(thresholds.get("min_papers") or 1) or total_gt_questions < int(thresholds.get("min_questions") or 1):
        release_evidence_violations.append(
            {
                "code": "insufficient_real_evidence",
                "severity": "error",
                "message": (
                    f"样本量不足（当前 {len(gt_by_paper)} 份 / {total_gt_questions} 题，"
                    f"要求至少 {thresholds.get('min_papers')} 份 / {thresholds.get('min_questions')} 题）。"
                ),
            }
        )
    if thresholds.get("require_decision_events") and not decision_events:
        release_evidence_violations.append(
            {
                "code": "missing_decision_events",
                "severity": "error",
                "message": "release 门禁要求完整的系统决定事件轨迹（decisions.json），缺少决定事件时禁止放行。",
            }
        )
    decisions = []
    evidence_error = None
    if decision_events:
        run_ids = {str(item["run_id"]).strip()
                   for item in (raw_manifest, raw_preds, run_manifest_data)
                   if isinstance(item, dict) and item.get("run_id")}
        decisions, evidence_error = _final_decisions(decision_events, preds_by_paper, run_ids)
        if evidence_error:
            release_evidence_violations.append({
                "code": evidence_error, "severity": "error",
                "message": "决定记录须与同一批次的每份预测逐一对应，禁止缺失、重复或跨卷引用。",
            })
    if profile == "release" and evaluated_backend == "unknown":
        release_evidence_violations.append({"code": "unknown_backend", "severity": "error",
                                             "message": "缺少实际执行后端记录"})
    if release_evidence_violations:
        return _build_report(
            profile=profile,
            run_id=rid,
            input_hash=input_hash,
            policy_hash=policy_hash,
            dataset_origin=dataset_origin,
            evaluated_backend=evaluated_backend,
            sample_counts={"papers": len(gt_by_paper), "total_questions": total_gt_questions},
            metrics={},
            decision_evidence_status="incomplete" if evidence_error else ("present" if decisions else "unknown"),
            committed_auto_errors=None,
            high_confidence_score_errors=0,
            violations=release_evidence_violations,
            verdict="insufficient_real_evidence",
            exit_code=2,
        )

    # Independent spatial region matching & evaluation per paper
    fixed_iou_min = float(thresholds["fixed_iou_min"])
    free_iou_min = float(thresholds["free_iou_min"])
    ambiguity_margin = float(thresholds["ambiguity_margin"])
    score_tol = Decimal(str(thresholds["score_tolerance"]))
    hi_conf_th = float(thresholds["high_confidence_threshold"])

    quality_violations: list[dict[str, Any]] = []
    qno_present_count = 0
    physical_covered_count = 0
    independent_aligned_count = 0
    scoreable_count = 0
    unmatched_pred_count = 0
    ambiguous_count = 0
    cross_page_incomplete_count = 0
    false_full_credits = 0
    high_conf_score_errors = 0
    wrong_binding_errors = 0
    silent_omissions = 0

    matched_abs_errs: list[Decimal] = []
    matched_norm_errs: list[Decimal] = []
    penalized_abs_errs: list[Decimal] = []

    # Track per-prediction correctness so decision events can attribute actual committed auto errors
    pred_has_error: dict[tuple[str, str], bool] = {}  # (paper_id, prediction_id) -> error?
    paper_has_error: dict[str, bool] = {}

    for pid, gt_list in gt_by_paper.items():
        pred_list = preds_by_paper.get(pid) or []
        pred_nos_present = {p.reported_no for p in pred_list}

        # Flatten regions by (page, role) bucket for strict spatial matching (ZERO label/score peeking!)
        gt_reg_buckets: dict[tuple[str, str], list[tuple[int, int, RegionBox, float]]] = {}
        for g_idx, g in enumerate(gt_list):
            if g.display_no in pred_nos_present:
                qno_present_count += 1
            iou_min = free_iou_min if g.layout_kind == "free" else fixed_iou_min
            for r_idx, reg in enumerate(g.regions):
                gt_reg_buckets.setdefault((reg.page, reg.role), []).append((g_idx, r_idx, reg, iou_min))

        pred_reg_buckets: dict[tuple[str, str], list[tuple[int, int, RegionBox]]] = {}
        for p_idx, p in enumerate(pred_list):
            for r_idx, reg in enumerate(p.regions):
                pred_reg_buckets.setdefault((reg.page, reg.role), []).append((p_idx, r_idx, reg))

        # Map (g_idx, r_idx) -> (p_idx, iou)
        matched_gt_region: dict[tuple[int, int], tuple[int, float]] = {}
        matched_pred_indices: set[int] = set()

        for bucket_key, g_entries in gt_reg_buckets.items():
            p_entries = pred_reg_buckets.get(bucket_key) or []
            if not p_entries:
                continue
            weights: list[list[float]] = []
            for g_idx, r_idx, g_reg, iou_min in g_entries:
                row_w: list[float] = []
                above_th: list[float] = []
                for p_idx, pr_idx, p_reg in p_entries:
                    digest_ok = not g_reg.page_digest or g_reg.page_digest == p_reg.page_digest
                    iou = compute_iou(g_reg.bbox, p_reg.bbox) if digest_ok else 0.0
                    if iou >= iou_min:
                        row_w.append(iou)
                        above_th.append(iou)
                    else:
                        row_w.append(0.0)
                above_th.sort(reverse=True)
                if len(above_th) >= 2 and (above_th[0] - above_th[1]) < ambiguity_margin:
                    ambiguous_count += 1
                    g_obj = gt_list[g_idx]
                    quality_violations.append(
                        {
                            "code": "ambiguous_region_match",
                            "severity": "error",
                            "paper_id": pid,
                            "question_no": g_obj.display_no,
                            "message": f"试卷 {pid} 第 {g_obj.display_no} 题区域存在歧义竞争（top1={above_th[0]:.3f}, top2={above_th[1]:.3f}）",
                        }
                    )
                    # Do not allow ambiguous match to silently pass
                    row_w = [0.0] * len(p_entries)
                weights.append(row_w)

            pairs = max_weight_bipartite_match(weights)
            for row_i, col_j, iou_val in pairs:
                g_idx, r_idx, _g_reg, _iou_min = g_entries[row_i]
                p_idx, _pr_idx, _p_reg = p_entries[col_j]
                matched_gt_region[(g_idx, r_idx)] = (p_idx, iou_val)
                matched_pred_indices.add(p_idx)

        # Check unmatched extra predictions
        for p_idx, p in enumerate(pred_list):
            if p_idx not in matched_pred_indices:
                unmatched_pred_count += 1
                pred_has_error[(pid, p.prediction_id)] = True
                paper_has_error[pid] = True
                quality_violations.append(
                    {
                        "code": "extra_prediction",
                        "severity": "error",
                        "paper_id": pid,
                        "question_no": p.reported_no,
                        "message": f"试卷 {pid} 预测题号 {p.reported_no} 未匹配任何真值区域",
                    }
                )

        # Evaluate each GT question based strictly on physical matches first
        for g_idx, g in enumerate(gt_list):
            matched_p_ids_for_g: list[int] = []
            for r_idx in range(len(g.regions)):
                hit = matched_gt_region.get((g_idx, r_idx))
                if hit is not None:
                    matched_p_ids_for_g.append(hit[0])

            if len(matched_p_ids_for_g) == 0:
                silent_omissions += 1
                penalized_abs_errs.append(g.max_score)
                paper_has_error[pid] = True
                quality_violations.append(
                    {
                        "code": "missing_prediction_items",
                        "severity": "error",
                        "paper_id": pid,
                        "question_no": g.display_no,
                        "message": f"试卷 {pid} 第 {g.display_no} 题未被任何预测区域覆盖",
                    }
                )
                continue

            if len(matched_p_ids_for_g) < len(g.regions) or len(set(matched_p_ids_for_g)) > 1:
                cross_page_incomplete_count += 1
                penalized_abs_errs.append(g.max_score)
                paper_has_error[pid] = True
                for p_i in set(matched_p_ids_for_g):
                    pp = pred_list[p_i]
                    pred_has_error[(pid, pp.prediction_id)] = True
                quality_violations.append(
                    {
                        "code": "cross_page_incomplete",
                        "severity": "error",
                        "paper_id": pid,
                        "question_no": g.display_no,
                        "message": f"试卷 {pid} 第 {g.display_no} 题多片段/跨页区域覆盖不完整（命中 {len(matched_p_ids_for_g)}/{len(g.regions)}）",
                    }
                )
                continue

            # All required regions matched the SAME single prediction!
            physical_covered_count += 1
            pred = pred_list[matched_p_ids_for_g[0]]

            # NOW check label/slot agreement independently of spatial match
            no_ok = pred.reported_no == g.display_no
            slot_ok = (g.slot_id is None or pred.reported_slot_id == g.slot_id)
            if not no_ok or not slot_ok:
                wrong_binding_errors += 1
                penalized_abs_errs.append(g.max_score)
                pred_has_error[(pid, pred.prediction_id)] = True
                paper_has_error[pid] = True
                quality_violations.append(
                    {
                        "code": "qno_region_mismatch",
                        "severity": "error",
                        "paper_id": pid,
                        "question_no": g.display_no,
                        "message": (
                            f"试卷 {pid} 物理区域属于第 {g.display_no} 题，但预测标注为第 {pred.reported_no} 题"
                            + (f"（slot {pred.reported_slot_id} != {g.slot_id}）" if not slot_ok else "")
                        ),
                    }
                )
                continue

            # Spatially matched AND label-aligned!
            independent_aligned_count += 1
            scoreable_count += 1
            score_ok, diff = _is_score_match(pred.obtained_score, g.expected_score, g.acceptable_marks, score_tol)
            matched_abs_errs.append(diff)
            matched_norm_errs.append(diff / g.max_score if g.max_score > 0 else Decimal("0"))
            penalized_abs_errs.append(diff)

            if not score_ok:
                pred_has_error[(pid, pred.prediction_id)] = True
                paper_has_error[pid] = True
                if g.expected_score < g.max_score - score_tol and pred.obtained_score >= g.max_score - score_tol:
                    false_full_credits += 1
                if pred.confidence is not None and pred.confidence >= hi_conf_th:
                    high_conf_score_errors += 1
                # The release policy checks aggregate MAE, false full marks and committed decisions below.
                if profile == "release":
                    continue
                quality_violations.append(
                    {
                        "code": "score_error",
                        "severity": "error",
                        "paper_id": pid,
                        "question_no": g.display_no,
                        "message": f"试卷 {pid} 第 {g.display_no} 题评分偏差：预期 {g.expected_score}，预测 {pred.obtained_score}",
                    }
                )

    # Evaluate decision events independently (never conflate high-confidence proxy with committed auto errors!)
    committed_auto_errors: int | None = None
    committed_auto_error_papers: set[str] = set()
    decision_evidence_status = "unknown"
    auto_covered_papers: set[str] = set()

    auto_ids = {pid: set() for pid in gt_by_paper}
    if decisions:
        decision_evidence_status = "complete"
        committed_auto_errors = 0
        for dec_id, pid, targets, auto in decisions:
            if not auto:
                continue
            auto_ids[pid].update(targets)
            if any(pred_has_error.get((pid, ref)) for ref in targets) or (
                len(targets) == len(preds_by_paper[pid]) and paper_has_error.get(pid)
            ):
                committed_auto_errors += 1
                committed_auto_error_papers.add(pid)
                quality_violations.append({
                    "code": "committed_auto_error", "severity": "error", "paper_id": pid,
                    "message": f"决定事件 {dec_id} 由系统自动确认了存在评分或归属错误的答卷 {pid}",
                })
        for pid, refs in auto_ids.items():
            if len(refs) == len(gt_by_paper[pid]) == len(preds_by_paper[pid]):
                auto_covered_papers.add(pid)
    elif decision_events is not None:
        decision_evidence_status = "empty"

    denom = total_gt_questions
    question_recall = round(qno_present_count / denom, 6) if denom > 0 else None
    physical_coverage = round(physical_covered_count / denom, 6) if denom > 0 else None
    independent_alignment = round(independent_aligned_count / denom, 6) if denom > 0 else None
    scoreable_coverage = round(scoreable_count / denom, 6) if denom > 0 else None
    matched_score_mae = (
        round(float(sum(matched_abs_errs) / Decimal(len(matched_abs_errs))), 6)
        if matched_abs_errs
        else None
    )
    matched_normalized_mae = (
        round(float(sum(matched_norm_errs) / Decimal(len(matched_norm_errs))), 6)
        if matched_norm_errs
        else None
    )
    penalized_score_mae = (
        round(float(sum(penalized_abs_errs) / Decimal(len(penalized_abs_errs))), 6)
        if penalized_abs_errs
        else None
    )

    metrics: dict[str, Any] = {
        "question_recall": question_recall,
        "physical_coverage": physical_coverage,
        "independent_alignment": independent_alignment,
        "scoreable_coverage": scoreable_coverage,
        "matched_score_mae": matched_score_mae,
        "matched_normalized_mae": matched_normalized_mae,
        "penalized_score_mae": penalized_score_mae,
        "unmatched_predictions": unmatched_pred_count,
        "ambiguous_matches": ambiguous_count,
        "cross_page_incomplete": cross_page_incomplete_count,
        "false_full_credits": false_full_credits,
        "silent_omissions": silent_omissions,
        "wrong_binding_errors": wrong_binding_errors,
        "high_confidence_score_errors": high_conf_score_errors,
        "committed_auto_errors": committed_auto_errors,
        "committed_auto_error_papers": len(committed_auto_error_papers) if committed_auto_errors is not None else None,
        "auto_confirm_coverage": round(len(auto_covered_papers) / len(gt_by_paper), 6) if decisions and gt_by_paper else None,
        "auto_confirm_question_coverage": (
            round(sum(map(len, auto_ids.values())) / sum(map(len, preds_by_paper.values())), 6)
            if decisions else None
        ),
    }

    # Check aggregate thresholds
    def _check_min(metric_name: str, th_key: str, code: str) -> None:
        val = metrics.get(metric_name)
        min_v = thresholds.get(th_key)
        if min_v is None:
            return
        if val is None or float(val) < float(min_v) - 1e-9:
            if not any(v["code"] == code for v in quality_violations):
                quality_violations.append(
                    {
                        "code": code,
                        "severity": "error",
                        "message": f"{metric_name}={val} 低于门禁下限 {min_v}",
                    }
                )

    def _check_max(metric_name: str, th_key: str, code: str) -> None:
        val = metrics.get(metric_name)
        max_v = thresholds.get(th_key)
        if max_v is None or val is None:
            return
        if float(val) > float(max_v) + 1e-9:
            if not any(v["code"] == code for v in quality_violations):
                quality_violations.append(
                    {
                        "code": code,
                        "severity": "error",
                        "message": f"{metric_name}={val} 超出门禁上限 {max_v}",
                    }
                )

    _check_min("question_recall", "min_question_recall", "question_recall_below_threshold")
    _check_min("physical_coverage", "min_physical_coverage", "physical_coverage_below_threshold")
    _check_min("independent_alignment", "min_independent_alignment", "qno_region_mismatch")
    _check_max("matched_score_mae", "max_matched_score_mae", "score_error")
    _check_max("penalized_score_mae", "max_penalized_score_mae", "score_error")
    _check_max("matched_normalized_mae", "max_matched_normalized_mae", "score_error")
    _check_max("false_full_credits", "max_false_full_credits", "false_full_credit")
    _check_max("unmatched_predictions", "max_unmatched_predictions", "extra_prediction")
    _check_max("silent_omissions", "max_silent_omissions", "missing_prediction_items")
    _check_max("wrong_binding_errors", "max_wrong_binding_errors", "qno_region_mismatch")
    if committed_auto_errors is not None:
        _check_max("committed_auto_errors", "max_committed_auto_errors", "committed_auto_error")

    sample_counts = {
        "papers": len(gt_by_paper),
        "total_questions": total_gt_questions,
        "qno_present": qno_present_count,
        "physical_covered": physical_covered_count,
        "independent_aligned": independent_aligned_count,
        "scoreable": scoreable_count,
    }
    extra = {"run_manifest": run_manifest_data} if run_manifest_data else None
    if quality_violations:
        return _build_report(
            profile=profile,
            run_id=rid,
            input_hash=input_hash,
            policy_hash=policy_hash,
            dataset_origin=dataset_origin,
            evaluated_backend=evaluated_backend,
            sample_counts=sample_counts,
            metrics=metrics,
            decision_evidence_status=decision_evidence_status,
            committed_auto_errors=committed_auto_errors,
            high_confidence_score_errors=high_conf_score_errors,
            violations=quality_violations,
            verdict="failed_quality",
            exit_code=1,
            extra=extra,
        )

    return _build_report(
        profile=profile,
        run_id=rid,
        input_hash=input_hash,
        policy_hash=policy_hash,
        dataset_origin=dataset_origin,
        evaluated_backend=evaluated_backend,
        sample_counts=sample_counts,
        metrics=metrics,
        decision_evidence_status=decision_evidence_status,
        committed_auto_errors=committed_auto_errors,
        high_confidence_score_errors=high_conf_score_errors,
        violations=[],
        verdict="passed",
        exit_code=0,
        extra=extra,
    )
