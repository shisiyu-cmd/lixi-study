"""Non-destructive, read-only system & engine self-check usable by both Teachers (UI) and external Agents (MCP/CLI).

Guarantees:
- Zero database writes or mutations of real student/exam/paper records.
- Fast (<100 ms typical) even with 107k open-bank archives on disk (validates manifest & files without full gzip scan).
- Strict tenant isolation on Agent token counts and runtime error summaries.
"""

from __future__ import annotations

from datetime import datetime, timezone
import time
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models.entities import KnowledgeNode, Tenant, TenantMembership
from app.models.learning import AgentToken
from app.services.build_info import PRODUCT_VERSION
from app.services.runtime_logs import log_event, query_runtime_logs


def _run_check(check_id: str, label: str, fn) -> dict[str, Any]:
    t0 = time.perf_counter()
    try:
        status, detail, metrics = fn()
    except Exception as exc:
        return {
            "id": check_id,
            "label": label,
            "status": "fail",
            "detail": f"异常：{exc}",
            "metrics": {},
            "duration_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        }
    return {
        "id": check_id,
        "label": label,
        "status": status,
        "detail": detail,
        "metrics": metrics,
        "duration_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }


def run_non_destructive_self_check(
    db: Session,
    *,
    tenant: Tenant,
    member: TenantMembership,
    include_bank_check: bool = True,
) -> dict[str, Any]:
    """Run read-only diagnostics covering DB, knowledge graph, judgment engine, OMR/layout, bank, bridge, and logs."""
    started = time.perf_counter()
    checks: list[dict[str, Any]] = []

    def _chk_db():
        db.execute(text("SELECT 1")).scalar()
        dialect = getattr(getattr(db.get_bind(), "dialect", None), "name", "unknown")
        integrity = "ok"
        if dialect == "sqlite":
            row = db.execute(text("PRAGMA quick_check")).fetchone()
            integrity = str(row[0]) if row else "unknown"
            if integrity.lower() != "ok":
                return "fail", f"SQLite 完整性异常：{integrity}", {"dialect": dialect, "integrity": integrity}
        return "pass", f"数据库连接正常（{dialect}，integrity={integrity}）", {"dialect": dialect, "integrity": integrity}

    checks.append(_run_check("database", "数据库连通与完整性", _chk_db))

    def _chk_kg():
        cnt = int(db.query(KnowledgeNode.id).count())
        if cnt >= 252:
            return "pass", f"知识图谱完整（共 {cnt} 个考点节点）", {"knowledge_nodes": cnt}
        if cnt > 0:
            return "warn", f"知识图谱节点偏少（当前 {cnt}，完整人教版应为 252）", {"knowledge_nodes": cnt}
        return "fail", "知识图谱为空（0 个考点节点）", {"knowledge_nodes": cnt}

    checks.append(_run_check("knowledge_graph", "人教版知识图谱（252 节点）", _chk_kg))

    def _chk_grading():
        from app.services.grading import evaluate_score

        probes = [
            (
                "分数与单位等价",
                evaluate_score({"kind": "number", "key": "3/2", "unit": "m/s", "points": 4}, "1.5 m/s")["correct"] is True,
            ),
            (
                "仿射温标换算(0℃=273.15K)",
                evaluate_score({"kind": "number", "key": "0", "unit": "℃", "points": 4}, "273.15 K")["correct"] is True,
            ),
            (
                "区间并集与无穷大",
                evaluate_score({"kind": "interval", "key": "(-∞, 1)∪[2, +∞)", "points": 5}, r"x<1 或 x\ge 2")["correct"] is True,
            ),
            (
                "化学方程式配平与最简系数",
                evaluate_score({"kind": "reaction", "key": "2H2O2=MnO2=2H2O+O2↑", "points": 4}, "2H2O2==2H2O+O2")["correct"] is True
                and evaluate_score({"kind": "reaction", "key": "2H2O2=MnO2=2H2O+O2↑", "points": 4}, "4H2O2==4H2O+2O2")["correct"] is False,
            ),
            (
                "多选题部分给分",
                (
                    lambda r: (r["correct"] is False) and (0 < float(r["score"]) < 6)
                )(evaluate_score({"kind": "choice", "question_kind": "multi_choice", "key": "ACD", "points": 6}, "AC")),
            ),
            (
                "开放约束函数求导核验",
                evaluate_score(
                    {
                        "kind": "open_constraint",
                        "points": 5,
                        "open_constraints": {"real_domain": True, "parity": "even", "strictly_increasing_on": "positive"},
                    },
                    "|x|+1",
                )["correct"]
                is True,
            ),
        ]
        failed_names = [name for name, ok in probes if not ok]
        passed_n = len(probes) - len(failed_names)
        if failed_names:
            return "fail", f"判分探针失败：{', '.join(failed_names)}", {"passed": passed_n, "total": len(probes)}
        return "pass", f"判断引擎 {passed_n}/{len(probes)} 项理科探针全部通过", {"passed": passed_n, "total": len(probes)}

    checks.append(_run_check("judgment_engine", "理科判断与验算引擎", _chk_grading))

    def _chk_vision_runtime():
        import cv2
        import numpy as np
        from app.services import layout, omr

        ok = callable(getattr(layout, "_extract_paper_region", None)) and callable(getattr(omr, "card", None))
        if not ok:
            return "fail", "版面切分或 OMR 模块导出缺失", {}
        return (
            "pass",
            f"OpenCV {cv2.__version__} / NumPy {np.__version__} 与 OMR/版面切分模块就绪",
            {"opencv": cv2.__version__, "numpy": np.__version__},
        )

    checks.append(_run_check("vision_omr_runtime", "OMR 读卡与版面切分引擎", _chk_vision_runtime))

    if include_bank_check:
        def _chk_bank():
            from app.services import open_bank
            from app.services.tiered_bank import TIERED_TEMPLATES

            manifest = open_bank._manifest()
            packs_present = sum(1 for prefix in manifest if (open_bank.ROOT / f"K12-{prefix}.jsonl.gz").is_file())
            core_sources = [s for s in open_bank.SOURCES if s not in ("K12", "理析原创")]
            core_present = sum(1 for s in core_sources if (open_bank.ROOT / f"{s}.jsonl.gz").is_file())
            tiered_nodes = len(TIERED_TEMPLATES)
            tiered_count = sum(len(v) for v in TIERED_TEMPLATES.values())
            metrics = {
                "tiered_nodes": tiered_nodes,
                "tiered_templates": tiered_count,
                "k12_packs_present": packs_present,
                "k12_packs_expected": len(manifest),
                "core_packs_present": core_present,
                "core_packs_expected": len(core_sources),
            }
            if packs_present < len(manifest) or core_present < len(core_sources):
                return (
                    "warn",
                    f"分层母题 {tiered_count} 个；开源题包部分缺失（K12 {packs_present}/{len(manifest)}，专项 {core_present}/{len(core_sources)}）",
                    metrics,
                )
            return (
                "pass",
                f"分层母题覆盖 {tiered_nodes} 考点（{tiered_count} 模板），开源题包 {packs_present + core_present} 个完整就绪",
                metrics,
            )

        checks.append(_run_check("question_bank", "本地结构化母题与开源题包", _chk_bank))

    def _chk_bridge():
        from app.services.agent_bridge import MCP_TOOLS_SPEC, _is_online, selected_agent_info

        pref, pref_name, mode = selected_agent_info(tenant)
        tokens = (
            db.query(AgentToken)
            .filter(AgentToken.tenant_id == tenant.id, AgentToken.revoked.is_(False))
            .all()
        )
        online_n = sum(1 for t in tokens if _is_online(t.last_seen_at))
        metrics = {
            "ai_execution_mode": mode,
            "preferred_agent": pref,
            "active_tokens": len(tokens),
            "online_tokens": online_n,
            "mcp_tool_count": len(MCP_TOOLS_SPEC),
        }
        if mode == "agent_only" and len(tokens) == 0:
            return (
                "fail",
                f"当前为「仅用 Agent」模式，但尚未签发任何有效令牌（首选 {pref_name}），AI 任务将无法认领",
                metrics,
            )
        if mode in ("agent_first", "agent_only") and len(tokens) == 0:
            return (
                "warn",
                f"双向 MCP 已暴露 {len(MCP_TOOLS_SPEC)} 个工具，但有效令牌为 0（{mode} 模式下暂无外部 Agent 可接单）",
                metrics,
            )
        if mode in ("agent_first", "agent_only") and online_n == 0:
            return (
                "warn",
                f"已签发 {len(tokens)} 个有效令牌，但当前在线 Agent 为 0（无常驻 worker.py 或客户端连接，上传将停留在待接单队列）",
                metrics,
            )
        return (
            "pass",
            f"双向 MCP 已暴露 {len(MCP_TOOLS_SPEC)} 个工具；当前模式 {mode}（首选 {pref_name}），有效令牌 {len(tokens)} 个（在线 {online_n} 个）",
            metrics,
        )

    checks.append(_run_check("agent_bridge", "双向 Agent 桥接与 MCP 工具", _chk_bridge))

    def _chk_logs():
        snap = query_runtime_logs(
            tenant_id=tenant.id,
            include_system=(member.role == "owner"),
            min_level="WARNING",
            limit=5,
        )
        err_n = int(snap["error_count"])
        warn_n = int(snap["warning_count"])
        metrics = {
            "error_count": err_n,
            "warning_count": warn_n,
            "log_file": snap["log_file"],
            "last_error": snap["last_error"],
        }
        if err_n > 0:
            last_msg = (snap["last_error"] or {}).get("message") or ""
            return "warn", f"运行日志中记录到 {err_n} 条错误、{warn_n} 条告警（最近：{last_msg[:80]}）", metrics
        return "pass", f"近期无未处理错误（告警 {warn_n} 条）", metrics

    checks.append(_run_check("runtime_logs", "近期运行报错与告警状态", _chk_logs))

    passed = sum(1 for c in checks if c["status"] == "pass")
    warned = sum(1 for c in checks if c["status"] == "warn")
    failed = sum(1 for c in checks if c["status"] == "fail")
    total_ms = round((time.perf_counter() - started) * 1000.0, 2)
    overall_ok = failed == 0

    log_event(
        "INFO" if overall_ok else "WARNING",
        "self_check",
        "self_check.completed",
        f"非破坏性系统自检完成：通过 {passed} / 告警 {warned} / 失败 {failed}（耗时 {total_ms} ms）",
        tenant_id=tenant.id,
        duration_ms=total_ms,
    )

    return {
        "ok": overall_ok,
        "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "version": PRODUCT_VERSION,
        "duration_ms": total_ms,
        "tenant_id": tenant.id,
        "checks": checks,
        "summary": {
            "passed": passed,
            "warned": warned,
            "failed": failed,
            "total": len(checks),
        },
    }
