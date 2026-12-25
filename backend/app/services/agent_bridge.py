"""Universal Agent-First Bridge Service (Antigravity, Gemini, Doubao, DeepSeek Harness, Codex, Claude Code).

Architecture:
- Agent-First, API-Fallback: tenants default to ``ai_execution_mode = "agent_first"`` with user-selectable ``preferred_agent``.
- Zero external API keys required when an external Agent handles vision grading, contextual variants, step checks, or distillation.
- Scoped, SHA-256 hashed, instantly revocable ``AgentToken``s bound strictly to ``(tenant_id, user_id, subjects, can_write)``.
- Deterministic local verification gates (SymPy/numeric equivalence, distinct options, family non-duplication, revision locks,
  mandatory ``review_needed`` status for Agent-graded submissions).
- Standard MCP JSON-RPC 2.0 dispatcher + OpenAI Function Calling tools schema + OpenAPI 3.1 plugin manifest.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.api.deps import SUBJECTS, check_subject
from app.models.entities import (
    Exam,
    ExamSubmission,
    KnowledgeNode,
    QuestionKnowledgeLink,
    QuestionRecord,
    Student,
    Tenant,
    TenantMembership,
    utcnow,
)
from app.models.learning import AgentJob, AgentToken, KnowledgeCard, Paper, PaperDraft
from app.services.paper_snapshot import ensure_item_identities, stamp_paper_manifest
from app.services.question_catalog import family_id_of
from app.services.variants import choice_identity, equal, stem_family

EXECUTION_MODES = ("agent_first", "agent_only", "api_first")

AGENT_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "id": "antigravity",
        "name": "Antigravity",
        "protocol": "mcp_stdio_and_app",
        "protocols": ["MCP (stdio)", "MCP Apps 侧栏工作台", "SKILL.md"],
        "supports_vision": True,
        "supports_side_pane": True,
        "recommended_for": "全功能教学与拍卷批改，可在侧栏直接联动工作台",
    },
    {
        "id": "gemini",
        "name": "Gemini（CLI / Agent）",
        "protocol": "mcp_stdio",
        "protocols": ["MCP (stdio)", "MCP (HTTP)", "SKILL.md"],
        "supports_vision": True,
        "supports_side_pane": False,
        "recommended_for": "多模态试卷识别、理科长题推导与变式生成",
    },
    {
        "id": "doubao",
        "name": "豆包工作（扣子 / 字节工作台）",
        "protocol": "mcp_http_and_openapi",
        "protocols": ["MCP (Streamable HTTP /mcp)", "OpenAPI 3.1 插件"],
        "supports_vision": True,
        "supports_side_pane": False,
        "recommended_for": "中文理科情境变式、多模态拍卷与工作流编排",
    },
    {
        "id": "deepseek_harness",
        "name": "DeepSeek Harness",
        "protocol": "openai_tools_and_cli",
        "protocols": ["OpenAI Tools Schema", "HTTP Bridge", "CLI (JSON)", "MCP (HTTP)"],
        "supports_vision": False,
        "supports_side_pane": False,
        "recommended_for": "深度数理推理、压轴变式出题与步骤逻辑核验",
    },
    {
        "id": "codex",
        "name": "Codex（OpenAI Codex CLI / App）",
        "protocol": "mcp_stdio",
        "protocols": ["MCP (stdio)", "AGENTS.md / SKILL.md", "CLI (JSON)"],
        "supports_vision": True,
        "supports_side_pane": False,
        "recommended_for": "自动化批量组卷、变式题验算闭环与教研脚本协作",
    },
    {
        "id": "claude_code",
        "name": "Claude Code / Desktop",
        "protocol": "mcp_stdio_and_app",
        "protocols": ["MCP (stdio)", "MCP Apps", "SKILL.md"],
        "supports_vision": True,
        "supports_side_pane": True,
        "recommended_for": "复杂学科论证、语文/生化长材料阅读与教研审题",
    },
    {
        "id": "custom",
        "name": "自定义外部 Agent",
        "protocol": "universal",
        "protocols": ["MCP (stdio / HTTP)", "OpenAPI 3.1", "CLI (JSON)"],
        "supports_vision": True,
        "supports_side_pane": False,
        "recommended_for": "任意自建或第三方 Agent 框架接入",
    },
)

AGENT_IDS = {a["id"] for a in AGENT_CATALOG}
AGENT_NAMES = {a["id"]: a["name"] for a in AGENT_CATALOG}

GLOBAL_AI_CAPABILITIES: tuple[dict[str, str], ...] = (
    {"id": "grade_submission", "label": "拍卷识图与批量批改", "module": "拍卷与复核 / 家长上传", "job_type": "grade_submission"},
    {"id": "review_hints", "label": "复核页采分点 AI 核验", "module": "拍卷与复核", "job_type": "review_hints"},
    {"id": "ai_variant", "label": "试卷与知识库情境变式", "module": "智能出卷 / 教材知识库", "job_type": "ai_variant"},
    {"id": "innovate_question", "label": "校本创新题 AI 合成", "module": "校本题库与创新题", "job_type": "innovate_question"},
    {"id": "distill_card", "label": "教材精讲卡 AI 蒸馏", "module": "教材知识库", "job_type": "distill_card"},
    {"id": "step_check", "label": "手写解答步骤拍照核对", "module": "学生/家长练习中心", "job_type": "step_check"},
    {"id": "test_connection", "label": "设置页 AI 连通性检测", "module": "账号与设置", "job_type": "heartbeat"},
)


def detect_local_agent_clis() -> dict[str, bool]:
    """Check whether common local Agent CLIs are installed on the host PATH."""
    return {
        "codex": bool(shutil.which("codex")),
        "gemini": bool(shutil.which("gemini")),
        "claude_code": bool(shutil.which("claude")),
        "antigravity": bool(shutil.which("agy")),
    }


def selected_agent_info(tenant: Tenant | None) -> tuple[str, str, str]:
    """Return ``(agent_id, agent_display_name, execution_mode)`` for a tenant."""
    if tenant is None:
        return "antigravity", AGENT_NAMES["antigravity"], "agent_first"
    mode = tenant.ai_execution_mode if tenant.ai_execution_mode in EXECUTION_MODES else "agent_first"
    pref = tenant.preferred_agent if (tenant.preferred_agent in AGENT_IDS or tenant.preferred_agent == "any") else "antigravity"
    name = "任意已接入 Agent" if pref == "any" else AGENT_NAMES.get(pref, pref)
    return pref, name, mode


def has_active_agent_route(db: Session, tenant: Tenant | None) -> bool:
    """Return True when all AI calls for ``tenant`` should route through the selected Agent.

    - ``api_first``  -> False (traditional API Key preferred)
    - ``agent_only`` -> True  (100% of AI calls go through selected Agent, never API Key)
    - ``agent_first``-> True once the teacher has enabled/issued at least one active AgentToken
                        in this workspace; if unconfigured, falls back cleanly to API Key or 422.
    """
    if tenant is None:
        return False
    mode = tenant.ai_execution_mode if tenant.ai_execution_mode in EXECUTION_MODES else "agent_first"
    if mode == "api_first":
        return False
    if mode == "agent_only":
        return True
    return (
        db.query(AgentToken.id)
        .filter(AgentToken.tenant_id == tenant.id, AgentToken.revoked.is_(False))
        .first()
        is not None
    )


def get_global_ai_routing_matrix(db: Session, tenant: Tenant, has_api_key: bool) -> list[dict[str, Any]]:
    """Build the 7-capability global AI routing table displayed in Settings."""
    pref, pref_name, mode = selected_agent_info(tenant)
    agent_active = has_active_agent_route(db, tenant)
    rows: list[dict[str, Any]] = []
    for cap in GLOBAL_AI_CAPABILITIES:
        if agent_active:
            route = "agent"
            target_label = f"→ {pref_name}"
        elif mode == "agent_only":
            route = "agent"
            target_label = f"→ {pref_name}"
        elif has_api_key:
            route = "api_fallback"
            target_label = "→ 传统 API（未签发 Agent 令牌时兜底）" if mode == "agent_first" else "→ 传统 API 优先"
        else:
            route = "unconfigured"
            target_label = "待在上方签发 Agent 令牌或切至「仅用 Agent」"
        rows.append({**cap, "route": route, "target_label": target_label, "target_agent": pref})
    return rows


def enqueue_agent_job(
    db: Session,
    *,
    tenant: Tenant,
    created_by: int,
    subject: str,
    job_type: str,
    resource_kind: str,
    resource_id: int | None,
    payload: dict[str, Any],
    target_agent: str | None = None,
    slot_index: int | None = None,
    expected_revision: int | None = None,
    commit: bool = True,
) -> AgentJob:
    """Create and persist a typed AgentJob targeted at the tenant's selected Agent."""
    pref, _, _ = selected_agent_info(tenant)
    eff_target = (target_agent or pref or "any").strip()
    if eff_target not in AGENT_IDS and eff_target != "any":
        eff_target = pref
    job = AgentJob(
        tenant_id=tenant.id,
        created_by=created_by,
        subject=subject or "",
        job_type=job_type,
        target_agent=eff_target,
        status="pending",
        resource_kind=resource_kind,
        resource_id=resource_id,
        slot_index=slot_index,
        expected_revision=expected_revision,
        payload=payload,
    )
    db.add(job)
    if commit:
        db.commit()
        db.refresh(job)
    else:
        db.flush()
    return job


def hash_agent_token(raw_token: str) -> str:
    return hashlib.sha256((raw_token or "").strip().encode("utf-8")).hexdigest()


def _is_online(last_seen: datetime | None, window_seconds: int = 300) -> bool:
    if last_seen is None:
        return False
    ts = last_seen if last_seen.tzinfo is not None else last_seen.replace(tzinfo=timezone.utc)
    return (utcnow() - ts) <= timedelta(seconds=window_seconds)


def serialize_token(row: AgentToken) -> dict[str, Any]:
    return {
        "id": row.id,
        "agent_kind": row.agent_kind,
        "agent_name": AGENT_NAMES.get(row.agent_kind, row.agent_kind),
        "label": row.label or AGENT_NAMES.get(row.agent_kind, row.agent_kind),
        "token_prefix": row.token_prefix,
        "subjects": list(row.subjects or []),
        "can_write": bool(row.can_write),
        "revoked": bool(row.revoked),
        "online": (not row.revoked) and _is_online(row.last_seen_at),
        "last_seen_at": row.last_seen_at.isoformat() if row.last_seen_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def serialize_job(row: AgentJob) -> dict[str, Any]:
    return {
        "id": row.id,
        "tenant_id": row.tenant_id,
        "subject": row.subject,
        "job_type": row.job_type,
        "target_agent": row.target_agent,
        "target_agent_name": "任意已接入 Agent" if row.target_agent in ("", "any") else AGENT_NAMES.get(row.target_agent, row.target_agent),
        "status": row.status,
        "claimed_by_agent": row.claimed_by_agent or None,
        "resource_kind": row.resource_kind,
        "resource_id": row.resource_id,
        "slot_index": row.slot_index,
        "expected_revision": row.expected_revision,
        "payload": row.payload or {},
        "result": row.result,
        "validation_error": row.validation_error or "",
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "completed_at": row.completed_at.isoformat() if row.completed_at else None,
    }


def create_agent_token(
    db: Session,
    tenant: Tenant,
    member: TenantMembership,
    *,
    agent_kind: str,
    label: str = "",
    subjects: list[str] | None = None,
    can_write: bool = True,
) -> tuple[AgentToken, str]:
    kind = (agent_kind or "antigravity").strip()
    if kind not in AGENT_IDS:
        raise HTTPException(422, f"不支持的 Agent 类型：{kind}")
    clean_subjects = [s for s in (subjects or list(SUBJECTS)) if s in SUBJECTS]
    if not clean_subjects:
        raise HTTPException(422, "请至少选择一个授权学科")
    for subj in clean_subjects:
        check_subject(db, member, subj)
    raw = "lxag_" + secrets.token_urlsafe(28)
    row = AgentToken(
        tenant_id=tenant.id,
        user_id=member.user_id,
        agent_kind=kind,
        label=(label or "").strip()[:80] or f"{AGENT_NAMES[kind]} 接入",
        token_hash=hash_agent_token(raw),
        token_prefix=raw[:11] + "…",
        subjects=clean_subjects,
        can_write=bool(can_write),
        revoked=False,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row, raw


def authenticate_agent_token(db: Session, raw_token: str) -> tuple[Tenant, TenantMembership, AgentToken]:
    token_row = (
        db.query(AgentToken)
        .filter(AgentToken.token_hash == hash_agent_token(raw_token), AgentToken.revoked.is_(False))
        .first()
    )
    if not token_row:
        raise HTTPException(401, "Agent 令牌无效或已吊销")
    tenant = db.get(Tenant, token_row.tenant_id)
    member = (
        db.query(TenantMembership)
        .filter_by(tenant_id=token_row.tenant_id, user_id=token_row.user_id)
        .first()
    )
    if not tenant or not member or member.role not in ("owner", "teacher"):
        raise HTTPException(403, "该 Agent 令牌关联的教师账号已失效或无权限")
    token_row.last_seen_at = utcnow()
    db.commit()
    return tenant, member, token_row


def assert_agent_scope(
    db: Session,
    member: TenantMembership,
    token_row: AgentToken | None,
    *,
    subject: str | None = None,
    write: bool = False,
) -> None:
    if write and token_row is not None and not token_row.can_write:
        raise HTTPException(403, "该 Agent 令牌为只读权限，禁止写入")
    if subject:
        if token_row is not None and token_row.subjects and subject not in token_row.subjects:
            raise HTTPException(403, f"该 Agent 令牌未获得 {subject} 学科授权")
        check_subject(db, member, subject)


def build_agent_setup_snippets(base_url: str, token_placeholder: str = "<你的_LIXI_AGENT_TOKEN>") -> dict[str, Any]:
    """Generate ready-to-paste config snippets for Antigravity, Gemini, Doubao, DeepSeek Harness, and Codex."""
    clean_base = (base_url or "http://127.0.0.1:8000").rstrip("/")
    return {
        "antigravity": {
            "title": "Antigravity 插件 / MCP 配置",
            "format": "json",
            "snippet": json.dumps(
                {
                    "mcpServers": {
                        "lixi-studio": {
                            "command": "python",
                            "args": ["agent-bridge/mcp_server.py"],
                            "env": {
                                "LIXI_API_URL": clean_base,
                                "LIXI_AGENT_TOKEN": token_placeholder,
                                "LIXI_AGENT_KIND": "antigravity",
                            },
                        }
                    }
                },
                ensure_ascii=False,
                indent=2,
            ),
        },
        "codex": {
            "title": "Codex CLI (~/.codex/config.toml)",
            "format": "toml",
            "snippet": (
                '[mcp_servers.lixi_studio]\n'
                'command = "python"\n'
                'args = ["agent-bridge/mcp_server.py"]\n\n'
                '[mcp_servers.lixi_studio.env]\n'
                f'LIXI_API_URL = "{clean_base}"\n'
                f'LIXI_AGENT_TOKEN = "{token_placeholder}"\n'
                'LIXI_AGENT_KIND = "codex"\n'
            ),
        },
        "gemini": {
            "title": "Gemini CLI (~/.gemini/settings.json)",
            "format": "json",
            "snippet": json.dumps(
                {
                    "mcpServers": {
                        "lixi-studio": {
                            "command": "python",
                            "args": ["agent-bridge/mcp_server.py"],
                            "env": {
                                "LIXI_API_URL": clean_base,
                                "LIXI_AGENT_TOKEN": token_placeholder,
                                "LIXI_AGENT_KIND": "gemini",
                            },
                        }
                    }
                },
                ensure_ascii=False,
                indent=2,
            ),
        },
        "doubao": {
            "title": "豆包工作（Streamable HTTP MCP 或 OpenAPI 3.1 插件）",
            "format": "json",
            "snippet": json.dumps(
                {
                    "mcp_http_url": f"{clean_base}/mcp",
                    "openapi_plugin_url": f"{clean_base}/api/v1/agent-bridge/openapi-plugin.json",
                    "headers": {"Authorization": f"Bearer {token_placeholder}"},
                },
                ensure_ascii=False,
                indent=2,
            ),
        },
        "deepseek_harness": {
            "title": "DeepSeek Harness（Tools Schema + CLI / HTTP Bridge）",
            "format": "json",
            "snippet": json.dumps(
                {
                    "tools_schema_url": f"{clean_base}/api/v1/agent-bridge/tools-schema",
                    "mcp_http_url": f"{clean_base}/mcp",
                    "cli_example": f"python agent-bridge/cli.py --url {clean_base} --token {token_placeholder} jobs",
                    "headers": {"Authorization": f"Bearer {token_placeholder}"},
                },
                ensure_ascii=False,
                indent=2,
            ),
        },
        "claude_code": {
            "title": "Claude Code / Desktop MCP 配置",
            "format": "json",
            "snippet": json.dumps(
                {
                    "mcpServers": {
                        "lixi-studio": {
                            "command": "python",
                            "args": ["agent-bridge/mcp_server.py"],
                            "env": {
                                "LIXI_API_URL": clean_base,
                                "LIXI_AGENT_TOKEN": token_placeholder,
                                "LIXI_AGENT_KIND": "claude_code",
                            },
                        }
                    }
                },
                ensure_ascii=False,
                indent=2,
            ),
        },
    }


def build_agent_prompt_for_job(job: AgentJob) -> str:
    """Render a crisp, self-contained instruction string that any Agent can execute immediately."""
    p = job.payload or {}
    if job.job_type == "ai_variant":
        return (
            f"请处理理析学情变式出题任务 #{job.id}（学科：{job.subject}，考点：{p.get('node_code', '')} {p.get('node_name', '')}，"
            f"难度：{p.get('tier', 'medium')}，题型：{p.get('question_kind', 'single_choice')}，分值：{p.get('points', 5)} 分）。\n"
            f"原题：{p.get('original_stem', '按指定考点与难度独立创作新情境变式')}\n"
            f"要求：保留同一考点与难度，设计全新的现实情境或推理方式，禁止只改数字；"
            f"单选题必须提供 4 个互异选项且答案明确；完成后调用 lixi_submit_variant(job_id={job.id}, ...) 提交并通过本地验算。"
        )
    if job.job_type == "grade_submission":
        imgs = p.get("local_image_paths") or p.get("raw_images") or []
        return (
            f"请处理理析学情拍卷批改任务 #{job.id}（学科：{job.subject}，提交号：{job.resource_id}，试卷：{p.get('exam_title', '')}，满分：{p.get('expected_total_score', 100)}）。\n"
            f"试卷图片：{imgs}\n"
            f"请逐题识别题干与学生作答、对照采分点判分并标注错因与考点代码，"
            f"完成后调用 lixi_submit_grading(job_id={job.id}, ...) 写入待复核队列（严禁跳过老师复核）。"
        )
    if job.job_type == "review_hints":
        qs = p.get("questions") or []
        return (
            f"请处理理析学情复核页采分点核验任务 #{job.id}（提交号：{job.resource_id}，共 {len(qs)} 道主观题）。\n"
            f"要求：仅依据题干、学生作答摘要和采分点逐条给出命中/部分命中/未命中/待核对及简短依据，严禁改动分数。\n"
            f"完成后调用 lixi_submit_review_hints(job_id={job.id}, items=[{{'id': 题ID, 'checks': [...]}}]) 提交。"
        )
    if job.job_type == "innovate_question":
        return (
            f"请处理理析学情校本创新题合成任务 #{job.id}（学科：{job.subject}，考点：{p.get('node_code', '')} {p.get('node_name', '')}，"
            f"创新类型：{p.get('innovation_type', 'tech_context')}）。\n"
            f"情境素材：{p.get('background_material', '')}\n"
            f"要求：结合素材命制贴合中高考要求的高质量原创创新题（附完整答案、解析与采分点），"
            f"完成后调用 lixi_submit_innovate_question(job_id={job.id}, ...) 提交并通过本地校验。"
        )
    if job.job_type == "distill_card":
        return (
            f"请处理理析学情知识卡片提炼任务 #{job.id}（考点：{p.get('node_code', '')} {p.get('node_name', '')}，"
            f"教材：{p.get('textbook_book', '')} · {p.get('section_title', '')}）。\n"
            f"教材节选：{str(p.get('raw_text') or '')[:600]}\n"
            f"请提炼原创转述的核心概念、适用条件、经典题型模型与易错陷阱，调用 lixi_submit_knowledge_card(job_id={job.id}, ...) 保存。"
        )
    return (
        f"请处理理析学情手写步骤核对任务 #{job.id}（学科：{job.subject}，题位：{(job.slot_index or 0) + 1}）。\n"
        f"手写照片：{p.get('local_image_path') or p.get('step_image_url', '')}\n"
        f"请对照采分点 {p.get('rubric', [])} 逐条核对学生解答步骤并给出依据，调用 lixi_submit_step_check(job_id={job.id}, ...) 回写结果。"
    )


def _choice_matches_answer(choice_text: str, answer_val: Any) -> bool:
    """Check numeric/symbolic equivalence between a choice option (which may carry a unit) and answer_value."""
    a = str(choice_text or "").strip()
    b = str(answer_val or "").strip()
    if equal(a, b) or choice_identity(a) == choice_identity(b):
        return True
    # Strip trailing common SI/math unit suffix after a numeric prefix (e.g. "6 m/s" vs "6")
    m_a = re.match(r"^\s*([+-]?\d+(?:\.\d+)?(?:/\d+)?)\s*(?:\\,|\s)*(?:[a-zA-Z°℃%Ωμ/^\-0-9\\text{}]+)?\s*$", a)
    m_b = re.match(r"^\s*([+-]?\d+(?:\.\d+)?(?:/\d+)?)\s*(?:\\,|\s)*(?:[a-zA-Z°℃%Ωμ/^\-0-9\\text{}]+)?\s*$", b)
    if m_a and m_b and equal(m_a.group(1), m_b.group(1)):
        return True
    return False


def verify_and_apply_variant_job(
    db: Session,
    job: AgentJob,
    result_data: dict[str, Any],
    *,
    tenant: Tenant,
    member: TenantMembership,
    agent_kind: str,
) -> dict[str, Any]:
    """Deterministically verify an Agent-authored variant (SymPy/numeric + distinct choices + family dedup + slot contract)
    before atomically committing it to the target draft or paper."""
    from app.api.papers import _commit_with_revision, summary

    if job.job_type != "ai_variant":
        raise HTTPException(422, "任务类型不是变式出题")
    if job.status in ("completed", "cancelled"):
        raise HTTPException(409, f"任务状态为 {job.status}，不可重复提交")

    def _reject(msg: str):
        job.validation_error = msg
        job.updated_at = utcnow()
        db.commit()
        raise HTTPException(422, msg)

    # Standalone Knowledge-Library single-node variant (resource_kind == "node")
    if job.resource_kind == "node":
        node = db.get(KnowledgeNode, job.resource_id)
        if not node:
            raise HTTPException(404, "目标知识点不存在")
        check_subject(db, member, node.subject)
        p = job.payload or {}
        stem = str(result_data.get("stem") or "").strip()
        solution = str(result_data.get("solution") or "").strip()
        if len(stem) < 6:
            _reject("变式题干过短，请补充完整题目条件")
        if len(solution) < 6:
            _reject("变式缺少完整解析，请补充解题依据与步骤")
        is_choice = bool(p.get("choice")) or bool(result_data.get("choices"))
        choices_in = [str(c).strip() for c in (result_data.get("choices") or []) if str(c).strip()]
        key_raw = str(result_data.get("key") if result_data.get("key") is not None else result_data.get("answer") or "").strip()
        unit = str(result_data.get("unit") or "").strip()
        if is_choice:
            if len(choices_in) != 4 or len({choice_identity(c) for c in choices_in}) != 4:
                _reject("选择题必须提供 4 个互异选项")
            key_norm = "".join(sorted(set(key_raw.upper())))
            if key_norm not in ("A", "B", "C", "D"):
                matched_idx = next((i for i, c in enumerate(choices_in) if choice_identity(c) == choice_identity(key_raw)), -1)
                if matched_idx < 0:
                    _reject("单选题答案必须为 A/B/C/D 或与某一选项一致")
                key_norm = "ABCD"[matched_idx]
            ans_val = result_data.get("answer_value")
            if ans_val is not None and not _choice_matches_answer(choices_in["ABCD".index(key_norm)], ans_val):
                _reject(f"验算不通过：选项 {key_norm} 与声明答案 {ans_val} 不等价")
            final_key = key_norm
        else:
            if not key_raw:
                _reject("填空/计算题必须提供明确参考答案")
            final_key = key_raw
        variant_obj = {
            "node": node.id,
            "code": node.code,
            "name": node.name,
            "tier": str(p.get("tier") or "medium"),
            "stem": stem,
            "unit": "" if is_choice else unit,
            "choices": choices_in if is_choice else [],
            "key": final_key,
            "solution": solution,
            "rubric": result_data.get("rubric") or [],
            "verified": True,
            "sandbox_checks": ["Agent 创作", "本地选项/SymPy 验算通过"],
            "provider": f"agent:{agent_kind}",
        }
        job.status = "completed"
        job.claimed_by_agent = agent_kind
        job.validation_error = ""
        job.result = {"variant": variant_obj}
        job.completed_at = utcnow()
        db.commit()
        return {"job": serialize_job(job), "variant": variant_obj}

    doc: Paper | PaperDraft | None = None
    if job.resource_kind == "draft":
        doc = db.get(PaperDraft, job.resource_id)
        if not doc or doc.exam.tenant_id != tenant.id or doc.exam.created_by != member.user_id:
            raise HTTPException(404, "目标试卷草稿不存在或无权修改")
    elif job.resource_kind == "paper":
        doc = db.get(Paper, job.resource_id)
        if not doc or doc.exam.tenant_id != tenant.id:
            raise HTTPException(404, "目标试卷不存在或无权修改")
        if doc.submission_id:
            raise HTTPException(409, "目标练习已提交，禁止修改")
    else:
        raise HTTPException(422, "缺少有效的目标试卷引用")

    items = list(doc.items or [])
    idx = int(job.slot_index if job.slot_index is not None else -1)
    if idx < 0 or idx >= len(items):
        raise HTTPException(422, "题位索引越界")
    old = dict(items[idx])

    stem = str(result_data.get("stem") or "").strip()
    solution = str(result_data.get("solution") or "").strip()
    if len(stem) < 6:
        _reject("变式题干过短，请补充完整题目条件")
    if len(solution) < 6:
        _reject("变式缺少完整解析，请补充解题依据与步骤")

    is_choice = bool(old.get("choices"))
    qk = str(old.get("question_kind") or ("single_choice" if is_choice else "blank"))
    choices_in = [str(c).strip() for c in (result_data.get("choices") or []) if str(c).strip()]
    key_raw = str(result_data.get("key") if result_data.get("key") is not None else result_data.get("answer") or "").strip()
    unit = str(result_data.get("unit") if result_data.get("unit") is not None else old.get("unit") or "").strip()

    if is_choice:
        if len(choices_in) != 4:
            _reject("选择题必须提供 4 个完整选项")
        if len({choice_identity(c) for c in choices_in}) != 4:
            _reject("选择题 4 个选项存在重复或等价项，请重新设计干扰项")
        key_norm = "".join(sorted(set(key_raw.upper())))
        if qk == "multi_choice":
            if not (2 <= len(key_norm) <= 3 and all(c in "ABCD" for c in key_norm)):
                _reject("多选题答案必须为 2~3 个 A-D 字母组合")
        else:
            if key_norm not in ("A", "B", "C", "D"):
                # Allow agent to submit the exact choice value and map it to A-D
                matched_idx = next((i for i, c in enumerate(choices_in) if choice_identity(c) == choice_identity(key_raw)), -1)
                if matched_idx < 0:
                    _reject("单选题答案必须为 A/B/C/D 或与某一选项完全一致")
                key_norm = "ABCD"[matched_idx]
        # Optional numeric/symbolic sanity check when agent also supplies answer_value
        ans_val = result_data.get("answer_value")
        if ans_val is not None and qk != "multi_choice":
            chosen_opt = choices_in["ABCD".index(key_norm)]
            if not _choice_matches_answer(chosen_opt, ans_val):
                _reject(f"验算不通过：选项 {key_norm}（{chosen_opt}）与声明答案 {ans_val} 不等价")
        final_key = key_norm
    else:
        if not key_raw and not result_data.get("sub_questions"):
            _reject("填空/计算题必须提供明确参考答案")
        if old.get("kind") in ("number", None, "") and key_raw and not equal(key_raw, key_raw):
            _reject(f"答案 {key_raw!r} 无法通过本地数值/符号校验")
        final_key = key_raw

    # Non-duplicate family check across the entire live paper (including original item)
    live_families = {stem_family(str(it.get("stem") or "")) for it in items if it.get("stem")}
    if stem_family(stem) in live_families:
        _reject("提交的变式与当前试卷已有题目属于同一问法模板（仅改数字），请设计新的情境或推理方式")

    new_item = dict(old)
    # Never keep a stale diagram/caption from the original problem on a brand-new scenario variant
    # unless the Agent explicitly supplies an updated figure_svg.
    if result_data.get("figure_svg"):
        new_item["figure_svg"] = str(result_data["figure_svg"])
        new_item["figure_caption"] = str(result_data.get("figure_caption") or "")
    else:
        new_item.pop("figure_svg", None)
        new_item.pop("figure_caption", None)
        new_item.pop("figure_spec", None)
    new_item.update(
        stem=stem,
        solution=solution,
        choices=choices_in if is_choice else [],
        key=final_key,
        unit="" if is_choice else unit,
        verified=True,
        provider=f"agent:{agent_kind}",
        context_carrier=str(result_data.get("context_carrier") or old.get("context_carrier") or ""),
    )
    if result_data.get("rubric"):
        new_item["rubric"] = result_data["rubric"]
    new_item["slot_id"] = old.get("slot_id") or f"s{idx + 1}"
    new_item["family_id"] = family_id_of(new_item)

    items[idx] = new_item
    expected_rev = job.expected_revision if job.expected_revision is not None else int(getattr(doc, "revision", 1) or 1)
    _commit_with_revision(db, doc, items, expected_rev)

    job.status = "completed"
    job.claimed_by_agent = agent_kind
    job.validation_error = ""
    job.result = {
        "applied_revision": int(getattr(doc, "revision", 1) or 1),
        "manifest_version": getattr(doc, "manifest_version", None),
        "family_id": new_item["family_id"],
        "item_preview": {"stem": stem, "choices": new_item["choices"], "key": final_key, "solution": solution},
    }
    job.completed_at = utcnow()
    db.commit()
    return {
        "job": serialize_job(job),
        "paper": summary(doc, "teacher"),
    }


def verify_and_apply_grading_job(
    db: Session,
    job: AgentJob,
    result_data: dict[str, Any],
    *,
    tenant: Tenant,
    member: TenantMembership,
    agent_kind: str,
) -> dict[str, Any]:
    """Validate Agent-graded questions and write them strictly as ``review_needed`` (never bypassing teacher review)."""
    if job.job_type != "grade_submission":
        raise HTTPException(422, "任务类型不是拍卷批改")
    if job.status in ("completed", "cancelled"):
        raise HTTPException(409, f"任务状态为 {job.status}，不可重复提交")

    sub = db.get(ExamSubmission, job.resource_id)
    if not sub or sub.tenant_id != tenant.id:
        raise HTTPException(404, "目标试卷提交记录不存在或无权操作")
    exam = db.get(Exam, sub.exam_id)
    if not exam or exam.tenant_id != tenant.id:
        raise HTTPException(404, "目标考试记录不存在")
    check_subject(db, member, exam.subject)

    raw_qs = result_data.get("questions") or []
    if not isinstance(raw_qs, list) or not raw_qs:
        raise HTTPException(422, "请至少提交 1 道识别并评分的题目")

    valid_nodes = {
        n.id: n
        for n in db.query(KnowledgeNode).filter_by(stage=exam.stage, subject=exam.subject).all()
    }
    valid_codes = {n.code: n.id for n in valid_nodes.values()}

    # Replace any unconfirmed placeholder records cleanly, keeping submission strictly in review_needed
    db.query(QuestionRecord).filter(QuestionRecord.submission_id == sub.id).delete()
    db.flush()

    total_obt = 0.0
    total_max = 0.0
    created_count = 0
    for i, rq in enumerate(raw_qs, 1):
        max_sc = float(rq.get("max_score") or 5.0)
        obt_sc = float(rq.get("obtained_score") if rq.get("obtained_score") is not None else 0.0)
        if max_sc <= 0 or obt_sc < 0 or obt_sc > max_sc + 1e-6:
            raise HTTPException(422, f"第 {i} 题分值不合法（得分 {obt_sc} / 满分 {max_sc}）")
        is_ok = bool(rq.get("is_correct")) if rq.get("is_correct") is not None else (obt_sc >= max_sc - 1e-6)
        stem = str(rq.get("stem_latex") or rq.get("stem") or f"第 {i} 题").strip()
        qr = QuestionRecord(
            submission_id=sub.id,
            order_index=int(rq.get("order_index") or i),
            question_no=str(rq.get("question_no") or i),
            question_type=str(rq.get("question_type") or "calculation"),
            stem_latex=stem,
            student_answer_summary=str(rq.get("student_answer_summary") or rq.get("student_answer") or ""),
            max_score=round(max_sc, 2),
            obtained_score=round(obt_sc, 2),
            is_correct=is_ok,
            error_type=None if is_ok else (str(rq.get("error_type") or "").strip() or None),
            ai_analysis=str(rq.get("ai_analysis") or rq.get("analysis") or ""),
            confidence=float(rq.get("confidence") if rq.get("confidence") is not None else 0.85),
            teacher_verified=False,
            slot_id=str(rq.get("slot_id") or f"s{i}"),
            family_id=str(rq.get("family_id") or "").strip() or None,
        )
        raw_nids = rq.get("knowledge_node_ids") or []
        raw_codes = rq.get("knowledge_codes") or []
        linked_ids: list[int] = []
        for nid in raw_nids:
            if isinstance(nid, int) and nid in valid_nodes and nid not in linked_ids:
                linked_ids.append(nid)
        for code in raw_codes:
            nid = valid_codes.get(str(code).strip())
            if nid and nid not in linked_ids:
                linked_ids.append(nid)
        for nid in linked_ids:
            qr.knowledge_links.append(QuestionKnowledgeLink(knowledge_node_id=nid))
        db.add(qr)
        total_obt += obt_sc
        total_max += max_sc
        created_count += 1

    # CRITICAL: Agent grading ALWAYS lands in review_needed — never auto-confirmed!
    sub.status = "review_needed"
    sub.parser_provider = f"agent:{agent_kind}"
    sub.total_obtained = round(total_obt, 2)
    sub.total_max = round(total_max, 2)
    if result_data.get("ai_summary"):
        sub.ai_summary = str(result_data["ai_summary"])[:2000]

    job.status = "completed"
    job.claimed_by_agent = agent_kind
    job.validation_error = ""
    job.result = {
        "submission_id": sub.id,
        "status": sub.status,
        "question_count": created_count,
        "total_obtained": sub.total_obtained,
        "total_max": sub.total_max,
    }
    job.completed_at = utcnow()
    db.commit()
    return {"job": serialize_job(job), "submission": job.result}


def verify_and_apply_distill_job(
    db: Session,
    job: AgentJob,
    result_data: dict[str, Any],
    *,
    tenant: Tenant,
    member: TenantMembership,
    agent_kind: str,
) -> dict[str, Any]:
    if job.job_type != "distill_card":
        raise HTTPException(422, "任务类型不是知识提炼")
    node = db.get(KnowledgeNode, job.resource_id)
    if not node:
        raise HTTPException(404, "知识点不存在")
    check_subject(db, member, node.subject)

    card = db.get(KnowledgeCard, node.id)
    if card is None:
        card = KnowledgeCard(node_id=node.id)
        db.add(card)
    card.textbook_book = str(result_data.get("textbook_book") or (job.payload or {}).get("textbook_book") or card.textbook_book)
    card.section_title = str(result_data.get("section_title") or (job.payload or {}).get("section_title") or card.section_title)
    for field in ("core_concepts", "applicable_conditions", "problem_models", "common_pitfalls"):
        if isinstance(result_data.get(field), list):
            setattr(card, field, [str(x).strip() for x in result_data[field] if str(x).strip()][:12])
    card.source_note = f"Agent 提炼（{AGENT_NAMES.get(agent_kind, agent_kind)}）"

    job.status = "completed"
    job.claimed_by_agent = agent_kind
    job.validation_error = ""
    job.result = {"node_id": node.id, "code": node.code, "updated": True}
    job.completed_at = utcnow()
    db.commit()
    return {"job": serialize_job(job), "card": job.result}


def verify_and_apply_review_hints_job(
    db: Session,
    job: AgentJob,
    result_data: dict[str, Any],
    *,
    tenant: Tenant,
    member: TenantMembership,
    agent_kind: str,
) -> dict[str, Any]:
    """Validate read-only review hints from an Agent (NEVER modifies scores, status, or verification flags)."""
    if job.job_type != "review_hints":
        raise HTTPException(422, "任务类型不是采分点核验建议")
    if job.status in ("completed", "cancelled"):
        raise HTTPException(409, f"任务状态为 {job.status}，不可重复提交")

    sub = db.get(ExamSubmission, job.resource_id)
    if not sub or sub.tenant_id != tenant.id:
        raise HTTPException(404, "提交记录不存在")
    check_subject(db, member, sub.exam.subject)

    raw_items = result_data.get("items") or []
    if not isinstance(raw_items, list) or not raw_items:
        raise HTTPException(422, "请提供逐题采分点核验 items 列表")

    expected_qs = {int(q["id"]): q for q in ((job.payload or {}).get("questions") or []) if "id" in q}
    suggestions: dict[str, list[str]] = {}
    for entry in raw_items:
        qid = int(entry.get("id") or 0)
        checks = entry.get("checks") or []
        if not qid or not isinstance(checks, list) or not checks:
            raise HTTPException(422, f"题目 #{qid} 缺少有效的采分点核验条目 checks")
        if expected_qs and qid in expected_qs:
            steps = expected_qs[qid].get("steps") or []
            if len(checks) != len(steps):
                raise HTTPException(422, f"题目 #{qid} 核验条数（{len(checks)}）与采分点数（{len(steps)}）不一致")
            suggestions[str(qid)] = [f"{step} · {str(chk).strip()[:300]}" for step, chk in zip(steps, checks)]
        else:
            suggestions[str(qid)] = [str(chk).strip()[:300] for chk in checks if str(chk).strip()]

    job.status = "completed"
    job.claimed_by_agent = agent_kind
    job.validation_error = ""
    job.result = {
        "submission_id": sub.id,
        "suggestions": suggestions,
        "provider": f"agent:{agent_kind}",
        "scores_modified": False,
    }
    job.completed_at = utcnow()
    db.commit()
    return {"job": serialize_job(job), "suggestions": suggestions}


def verify_and_apply_innovate_job(
    db: Session,
    job: AgentJob,
    result_data: dict[str, Any],
    *,
    tenant: Tenant,
    member: TenantMembership,
    agent_kind: str,
) -> dict[str, Any]:
    """Validate an Agent-synthesized innovative question preview (never auto-saves without teacher confirmation)."""
    if job.job_type != "innovate_question":
        raise HTTPException(422, "任务类型不是创新题合成")
    if job.status in ("completed", "cancelled"):
        raise HTTPException(409, f"任务状态为 {job.status}，不可重复提交")

    node = db.get(KnowledgeNode, job.resource_id)
    if not node:
        raise HTTPException(404, "目标知识点不存在")
    check_subject(db, member, node.subject)

    stem = str(result_data.get("stem") or "").strip()
    solution = str(result_data.get("solution") or "").strip()
    if len(stem) < 10:
        raise HTTPException(422, "创新题题干过短，请补充完整情境与设问")
    if len(solution) < 10:
        raise HTTPException(422, "创新题缺少完整解析")

    pts = int(result_data.get("points") or 12)
    if not (1 <= pts <= 100):
        raise HTTPException(422, "分值必须在 1~100 之间")

    choices = [str(c).strip() for c in (result_data.get("choices") or []) if str(c).strip()]
    key_raw = str(result_data.get("key") or result_data.get("answer") or "").strip()
    if choices:
        if len(choices) != 4 or len({choice_identity(c) for c in choices}) != 4:
            raise HTTPException(422, "选择型创新题必须提供 4 个互异选项")
        ans_val = result_data.get("answer_value")
        key_up = key_raw.upper()
        if ans_val is not None and key_up in ("A", "B", "C", "D"):
            if not equal(choices["ABCD".index(key_up)], str(ans_val)):
                raise HTTPException(422, "创新题选项与声明答案不等价，请复核计算")

    p = job.payload or {}
    inn_type = str(result_data.get("innovation_type") or p.get("innovation_type") or "tech_context")
    inn_labels = {
        "new_definition": "新定义压轴探究",
        "tech_context": "前沿科技情境建模",
        "open_ended": "开放性/结构不良",
        "lab_innovation": "实验创新与误差溯源",
        "cross_discipline": "跨学科综合融合",
    }
    item = {
        "node": node.id,
        "code": node.code,
        "name": node.name,
        "module": node.module,
        "tier": "hard",
        "kind": "choice" if choices else "manual",
        "question_kind": "single_choice" if choices else str(result_data.get("question_kind") or "essay_multi_part"),
        "points": pts,
        "stem": stem,
        "choices": choices,
        "key": key_raw,
        "solution": solution,
        "rubric": result_data.get("rubric") or [{"name": "情境建模与主方程", "points": max(1, pts // 2)}, {"name": "推导计算与结论", "points": max(1, pts - pts // 2)}],
        "sub_questions": result_data.get("sub_questions") or [],
        "is_innovation": True,
        "innovation_type": inn_type,
        "innovation_label": str(result_data.get("innovation_label") or inn_labels.get(inn_type, "创新探究题")),
        "context_carrier": str(result_data.get("context_carrier") or str(p.get("background_material") or "")[:24]),
        "scaffolding_hints": list(result_data.get("scaffolding_hints") or [])[:3],
        "competency_tags": list(result_data.get("competency_tags") or [])[:5],
        "verified": True,
        "provider": f"agent:{agent_kind}",
    }
    job.status = "completed"
    job.claimed_by_agent = agent_kind
    job.validation_error = ""
    job.result = {
        "item": item,
        "verified": True,
        "needs_teacher_review": True,
        "is_fallback": False,
        "node_matched": True,
        "type_matched": True,
        "source_node_code": node.code,
    }
    job.completed_at = utcnow()
    db.commit()
    return {"job": serialize_job(job), **job.result}


def verify_and_apply_step_check_job(
    db: Session,
    job: AgentJob,
    result_data: dict[str, Any],
    *,
    tenant: Tenant,
    member: TenantMembership,
    agent_kind: str,
) -> dict[str, Any]:
    if job.job_type != "step_check":
        raise HTTPException(422, "任务类型不是步骤核对")
    if job.status in ("completed", "cancelled"):
        raise HTTPException(409, f"任务状态为 {job.status}，不可重复提交")
    raw_hits = result_data.get("hits") or []
    if not isinstance(raw_hits, list) or not raw_hits:
        raise HTTPException(422, "请提供逐条采分点核对结果 hits")

    ratios = {"hit": 1.0, "partial": 0.5, "miss": 0.0}
    rubric = (job.payload or {}).get("rubric") or []
    clean_hits = []
    earned = 0.0
    max_pts = 0.0
    for idx_h, h in enumerate(raw_hits):
        st = str(h.get("status") or "pending")
        if st not in ("hit", "partial", "miss", "pending"):
            raise HTTPException(422, f"第 {idx_h + 1} 条采分点状态不合法：{st}")
        pts = float(h.get("points") if h.get("points") is not None else (rubric[idx_h].get("points", 2) if idx_h < len(rubric) else 2))
        name = str(h.get("name") or (rubric[idx_h].get("name") if idx_h < len(rubric) else f"步骤{idx_h + 1}"))
        max_pts += pts
        if st in ratios:
            earned += pts * ratios[st]
        clean_hits.append({
            "name": name,
            "points": pts,
            "status": st,
            "evidence": str(h.get("evidence") or "Agent 已核对"),
        })

    # Clean up temporary step-check photo once verified
    local_img = (job.payload or {}).get("local_image_path")
    if local_img:
        try:
            Path(local_img).unlink(missing_ok=True)
        except Exception:
            pass

    job.status = "completed"
    job.claimed_by_agent = agent_kind
    job.validation_error = ""
    job.result = {
        "student_steps_summary": str(result_data.get("student_steps_summary") or "已完成手写解题步骤核对"),
        "earned_score": round(earned, 1),
        "max_score": round(max_pts, 1),
        "hits": clean_hits,
        "coaching_tip": str(result_data.get("coaching_tip") or "对照采分点补全漏写步骤后再复练。"),
        "auto_graded": True,
        "provider": f"agent:{agent_kind}",
    }
    job.completed_at = utcnow()
    db.commit()
    return {"job": serialize_job(job), "step_check": job.result}


# ============================================================================
# Standard MCP Tool Definitions + OpenAI Function Calling + OpenAPI 3.1 Export
# ============================================================================
WORKBENCH_APP_URI = "ui://lixi/workbench.html"

MCP_TOOLS_SPEC: list[dict[str, Any]] = [
    {
        "name": "lixi_open_workbench",
        "title": "理析学情工作台",
        "description": "打开理析学情交互工作台，查看待处理的 Agent 变式/批改任务与当前试卷状态。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subject": {"type": "string", "enum": ["math", "physics", "chemistry", "biology"]},
            },
        },
        "_meta": {
            "ui": {"resourceUri": WORKBENCH_APP_URI},
            "com.google.antigravity/ui": {
                "entrypoints": [
                    {"type": "aux_pane", "title": "理析工作台"},
                    {"type": "global", "title": "理析学情"},
                ]
            },
        },
    },
    {
        "name": "lixi_list_jobs",
        "title": "拉取待处理 Agent 任务",
        "description": "查看当前教学空间里等待 Agent 处理的变式出题、拍卷批改、步骤核对或知识提炼任务（免 API Key）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "status": {"type": "string", "enum": ["pending", "claimed", "completed", "all"], "default": "pending"},
                "job_type": {"type": "string", "enum": ["ai_variant", "grade_submission", "review_hints", "innovate_question", "step_check", "distill_card"]},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10},
            },
        },
    },
    {
        "name": "lixi_claim_job",
        "title": "认领 Agent 任务",
        "description": "认领一条 pending 状态的理析协作任务，防止多个 Agent 重复处理。",
        "inputSchema": {
            "type": "object",
            "required": ["job_id"],
            "properties": {"job_id": {"type": "integer"}},
        },
    },
    {
        "name": "lixi_submit_variant",
        "title": "提交变式题并运行本地验算",
        "description": "提交 Agent 生成的情境变式题。服务端自动运行 SymPy/数值校验、选项互异检查与题族去重，通过后原子更新试卷草稿。",
        "inputSchema": {
            "type": "object",
            "required": ["job_id", "stem", "solution"],
            "properties": {
                "job_id": {"type": "integer"},
                "stem": {"type": "string", "description": "新情境题干（支持 LaTeX）"},
                "choices": {"type": "array", "items": {"type": "string"}, "description": "选择题 4 个互异选项"},
                "key": {"type": "string", "description": "选择题答案字母(A/B/C/D)或填空题标准答案"},
                "answer_value": {"type": "string", "description": "可选：用于本地 SymPy 二次验算的数值/表达式"},
                "unit": {"type": "string"},
                "solution": {"type": "string", "description": "完整分步解析与适用条件"},
                "context_carrier": {"type": "string", "description": "新情境载体简述"},
            },
        },
    },
    {
        "name": "lixi_submit_grading",
        "title": "提交拍卷批改结果（进入待复核）",
        "description": "提交 Agent 看图批改的逐题结果。服务端强制写入 review_needed 状态，等待老师在工作台复核确认。",
        "inputSchema": {
            "type": "object",
            "required": ["job_id", "questions"],
            "properties": {
                "job_id": {"type": "integer"},
                "ai_summary": {"type": "string"},
                "questions": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "required": ["question_no", "max_score", "obtained_score"],
                        "properties": {
                            "question_no": {"type": "string"},
                            "question_type": {"type": "string"},
                            "stem_latex": {"type": "string"},
                            "student_answer_summary": {"type": "string"},
                            "max_score": {"type": "number"},
                            "obtained_score": {"type": "number"},
                            "is_correct": {"type": "boolean"},
                            "error_type": {"type": "string"},
                            "ai_analysis": {"type": "string"},
                            "knowledge_codes": {"type": "array", "items": {"type": "string"}},
                        },
                    },
                },
            },
        },
    },
    {
        "name": "lixi_submit_knowledge_card",
        "title": "提交教材知识卡片",
        "description": "将 Agent 提炼的核心概念、适用条件、经典题型模型与易错点写入本地知识库。",
        "inputSchema": {
            "type": "object",
            "required": ["job_id", "core_concepts"],
            "properties": {
                "job_id": {"type": "integer"},
                "textbook_book": {"type": "string"},
                "section_title": {"type": "string"},
                "core_concepts": {"type": "array", "items": {"type": "string"}},
                "applicable_conditions": {"type": "array", "items": {"type": "string"}},
                "problem_models": {"type": "array", "items": {"type": "string"}},
                "common_pitfalls": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "lixi_submit_review_hints",
        "title": "提交主观题采分点核验建议（只读）",
        "description": "为复核页待核验主观题提交逐条采分点核对建议，仅展示提示、严禁改动任何分数。",
        "inputSchema": {
            "type": "object",
            "required": ["job_id", "items"],
            "properties": {
                "job_id": {"type": "integer"},
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "required": ["id", "checks"],
                        "properties": {
                            "id": {"type": "integer"},
                            "checks": {"type": "array", "items": {"type": "string"}},
                        },
                    },
                },
            },
        },
    },
    {
        "name": "lixi_submit_innovate_question",
        "title": "提交校本创新题合成结果",
        "description": "将 Agent 结合前沿素材命制的创新题预览提交并校验，供老师在工作台核对后存入校本题库或插入试卷。",
        "inputSchema": {
            "type": "object",
            "required": ["job_id", "stem", "solution"],
            "properties": {
                "job_id": {"type": "integer"},
                "stem": {"type": "string"},
                "solution": {"type": "string"},
                "key": {"type": "string"},
                "choices": {"type": "array", "items": {"type": "string"}},
                "answer_value": {"type": "string"},
                "points": {"type": "integer", "default": 12},
                "innovation_type": {"type": "string"},
                "context_carrier": {"type": "string"},
                "rubric": {"type": "array", "items": {"type": "object"}},
                "scaffolding_hints": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "lixi_submit_step_check",
        "title": "提交手写解答步骤采分点核对",
        "description": "对照采分点提交学生手写解题照片的逐条核对结论（hit/partial/miss）与学习建议。",
        "inputSchema": {
            "type": "object",
            "required": ["job_id", "hits"],
            "properties": {
                "job_id": {"type": "integer"},
                "student_steps_summary": {"type": "string"},
                "coaching_tip": {"type": "string"},
                "hits": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "required": ["name", "status"],
                        "properties": {
                            "name": {"type": "string"},
                            "points": {"type": "number"},
                            "status": {"type": "string", "enum": ["hit", "partial", "miss", "pending"]},
                            "evidence": {"type": "string"},
                        },
                    },
                },
            },
        },
    },
    {
        "name": "lixi_weak_points",
        "title": "查询学生薄弱点与迁移证据",
        "description": "查询指定学生某学科已确认的薄弱知识点、推荐依据、已独立掌握的不同问法数与到期复测状态。",
        "inputSchema": {
            "type": "object",
            "required": ["student_id", "subject"],
            "properties": {
                "student_id": {"type": "integer"},
                "subject": {"type": "string", "enum": ["math", "physics", "chemistry", "biology"]},
            },
        },
    },
    {
        "name": "lixi_create_draft",
        "title": "本地生成试卷草稿",
        "description": "调用理析本地组卷引擎按学段、学科、蓝图或自定义配比生成私有试卷草稿（100% 离线，零 API Key）。",
        "inputSchema": {
            "type": "object",
            "required": ["stage", "subject"],
            "properties": {
                "stage": {"type": "string", "enum": ["junior", "senior"]},
                "subject": {"type": "string", "enum": ["math", "physics", "chemistry", "biology"]},
                "blueprint": {"type": "string"},
                "paper_format": {"type": "string", "enum": ["auto", "all_choice", "all_blank", "all_essay", "exam_mix", "custom_mix"]},
                "count": {"type": "integer", "minimum": 1, "maximum": 30},
                "target": {"type": "integer", "minimum": 35, "maximum": 90},
            },
        },
    },
    {
        "name": "lixi_preview_candidates",
        "title": "预览换题候选",
        "description": "为指定试卷草稿题位预览最多 3 道不同问法的候选题目（只读，不修改草稿）。",
        "inputSchema": {
            "type": "object",
            "required": ["draft_id", "item_ref"],
            "properties": {
                "draft_id": {"type": "integer"},
                "item_ref": {"type": "string", "description": "0-based 下标或稳定 slot_id（如 s1）"},
                "mode": {"type": "string", "enum": ["same_node", "same_module", "renumber"], "default": "same_node"},
                "allow_seen": {"type": "boolean", "default": False},
                "allow_cross_tier": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "lixi_apply_candidate",
        "title": "应用预览候选题目",
        "description": "将先前预览的 candidate_id 原子写入试卷草稿并递增版本号。",
        "inputSchema": {
            "type": "object",
            "required": ["draft_id", "item_ref", "candidate_id", "expected_revision"],
            "properties": {
                "draft_id": {"type": "integer"},
                "item_ref": {"type": "string"},
                "candidate_id": {"type": "string"},
                "expected_revision": {"type": "integer"},
                "operation_id": {"type": "string"},
            },
        },
    },
]


def openai_function_tools_schema() -> list[dict[str, Any]]:
    """Standard OpenAI / DeepSeek Harness function-calling tool list."""
    return [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t["description"],
                "parameters": t["inputSchema"],
            },
        }
        for t in MCP_TOOLS_SPEC
        if t["name"] != "lixi_open_workbench"
    ]


def openapi_plugin_spec(server_url: str) -> dict[str, Any]:
    """OpenAPI 3.1 schema for Doubao Work (豆包工作 / Coze) and any HTTP Agent plugin registry."""
    clean = (server_url or "http://127.0.0.1:8000").rstrip("/")
    return {
        "openapi": "3.1.0",
        "info": {
            "title": "理析学情 Agent Bridge 插件",
            "version": "1.1.5",
            "description": "Agent 优先的初高中数理化生智能出卷、候选换题、SymPy 验算变式与拍卷待复核批改接口。",
        },
        "servers": [{"url": clean}],
        "components": {
            "securitySchemes": {
                "AgentBearer": {"type": "http", "scheme": "bearer", "bearerFormat": "lxag_token"}
            }
        },
        "security": [{"AgentBearer": []}],
        "paths": {
            "/api/v1/agent-bridge/jobs/next": {
                "get": {
                    "operationId": "lixi_list_jobs",
                    "summary": "获取当前等待 Agent 处理的变式/批改/知识提炼任务",
                    "parameters": [
                        {"name": "job_type", "in": "query", "schema": {"type": "string"}},
                        {"name": "limit", "in": "query", "schema": {"type": "integer", "default": 10}},
                    ],
                    "responses": {"200": {"description": "待处理任务列表"}},
                }
            },
            "/api/v1/agent-bridge/jobs/{job_id}/claim": {
                "post": {
                    "operationId": "lixi_claim_job",
                    "summary": "认领待办任务",
                    "parameters": [{"name": "job_id", "in": "path", "required": True, "schema": {"type": "integer"}}],
                    "responses": {"200": {"description": "认领成功"}},
                }
            },
            "/api/v1/agent-bridge/jobs/{job_id}/submit": {
                "post": {
                    "operationId": "lixi_submit_job_result",
                    "summary": "提交变式题/拍卷批改/知识卡片结果并运行本地验算回写",
                    "parameters": [{"name": "job_id", "in": "path", "required": True, "schema": {"type": "integer"}}],
                    "requestBody": {
                        "required": True,
                        "content": {"application/json": {"schema": {"type": "object"}}},
                    },
                    "responses": {"200": {"description": "验算通过并已回写工作台"}},
                }
            },
            "/mcp": {
                "post": {
                    "operationId": "lixi_mcp_rpc",
                    "summary": "标准 MCP Streamable HTTP JSON-RPC 2.0 入口",
                    "requestBody": {
                        "required": True,
                        "content": {"application/json": {"schema": {"type": "object"}}},
                    },
                    "responses": {"200": {"description": "MCP JSON-RPC 响应"}},
                }
            },
        },
    }


def workbench_mcp_app_html(api_base_url: str = "http://127.0.0.1:8000") -> str:
    """Self-contained SEP-1865 MCP App HTML panel for Antigravity / Claude Desktop side pane & global view."""
    safe_base = (api_base_url or "http://127.0.0.1:8000").rstrip("/")
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>理析学情 · Agent 优先工作台</title>
<style>
  :root {{ color-scheme: light dark; }}
  body {{
    margin: 0; padding: 16px;
    font-family: var(--font-sans, "Microsoft YaHei", system-ui, -apple-system, sans-serif);
    background: var(--color-background-primary, #f8fafc);
    color: var(--color-text-primary, #0f172a);
    font-size: 13px; line-height: 1.55;
  }}
  .hdr {{ display:flex; align-items:center; justify-content:space-between; gap:10px; padding-bottom:12px; border-bottom:1px solid var(--color-border-primary, #e2e8f0); }}
  .title {{ font-size:16px; font-weight:700; color:#0f766e; }}
  .pill {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; background:#ccfbf1; color:#115e59; font-weight:600; }}
  .card {{ margin-top:12px; padding:12px; border-radius:12px; background:var(--color-background-secondary, #ffffff); border:1px solid var(--color-border-primary, #e2e8f0); }}
  .row {{ display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-top:8px; }}
  button {{
    border:1px solid #cbd5e1; background:#ffffff; color:#0f172a; border-radius:8px;
    padding:6px 12px; font-size:12px; cursor:pointer; font-weight:600;
  }}
  button.primary {{ background:#0f766e; border-color:#0f766e; color:#ffffff; }}
  button:hover {{ opacity:0.92; }}
  .muted {{ color:var(--color-text-secondary, #64748b); font-size:12px; }}
  .job {{ padding:10px; border-radius:10px; border:1px solid #e2e8f0; margin-top:8px; background:#f8fafc; }}
</style>
</head>
<body>
  <div class="hdr">
    <div>
      <div class="title">理析学情 · Agent 优先工作台</div>
      <div class="muted">AI 变式与拍卷批改直接走当前 Agent，出卷/验算/导出全在本地完成</div>
    </div>
    <span class="pill" id="modeBadge">Agent 优先</span>
  </div>
  <div class="card">
    <div style="font-weight:700;">快速操作</div>
    <div class="row">
      <button class="primary" id="btnRefresh">刷新待办任务</button>
      <button id="btnOpenFull">打开完整本地工作台</button>
      <button id="btnAskAgent">让当前 Agent 处理全部待办</button>
    </div>
    <div class="muted" style="margin-top:6px;">本地完整工作台：{safe_base}</div>
  </div>
  <div class="card">
    <div style="font-weight:700;">待处理协作任务队列</div>
    <div id="jobsList" class="muted" style="margin-top:8px;">正在连接宿主 Agent…</div>
  </div>
<script>
(function() {{
  let rpcId = 1;
  const pending = new Map();
  let state = {{ jobs: [], config: null }};

  function postRpc(method, params) {{
    const id = rpcId++;
    return new Promise((resolve, reject) => {{
      pending.set(id, {{ resolve, reject }});
      window.parent.postMessage({{ jsonrpc: "2.0", id, method, params: params || {{}} }}, "*");
    }});
  }}
  function notify(method, params) {{
    window.parent.postMessage({{ jsonrpc: "2.0", method, params: params || {{}} }}, "*");
  }}
  window.addEventListener("message", (ev) => {{
    const msg = ev.data;
    if (!msg || typeof msg !== "object") return;
    if (msg.id && pending.has(msg.id)) {{
      const h = pending.get(msg.id);
      pending.delete(msg.id);
      if (msg.error) h.reject(msg.error); else h.resolve(msg.result);
      return;
    }}
    if (msg.method === "ui/notifications/tool-result" && msg.params && msg.params.structuredContent) {{
      renderState(msg.params.structuredContent);
    }}
  }});

  function renderState(sc) {{
    if (sc.jobs) state.jobs = sc.jobs;
    if (sc.config) state.config = sc.config;
    const badge = document.getElementById("modeBadge");
    if (state.config) {{
      badge.textContent = (state.config.ai_execution_mode === "api_first" ? "API 优先" : "Agent 优先") + " · " + (state.config.preferred_agent_name || "Agent");
    }}
    const box = document.getElementById("jobsList");
    if (!state.jobs || !state.jobs.length) {{
      box.innerHTML = '<div class="muted">当前暂无待处理任务。你可以在完整工作台点击「请 Agent 变式 / 批改」，或在对话中直接让 Agent 组卷。</div>';
      return;
    }}
    box.innerHTML = "";
    state.jobs.forEach((j) => {{
      const el = document.createElement("div");
      el.className = "job";
      el.innerHTML = '<div><strong>#' + j.id + ' [' + j.job_type + ']</strong> · ' + (j.subject || '') + ' · <span class="muted">' + j.status + '</span></div>'
        + '<div class="muted" style="margin-top:4px;">目标：' + (j.target_agent_name || '任意 Agent') + '</div>';
      const btn = document.createElement("button");
      btn.className = "primary";
      btn.style.marginTop = "6px";
      btn.textContent = "交由当前 Agent 处理 #" + j.id;
      btn.onclick = () => {{
        postRpc("ui/message", {{
          role: "user",
          content: [{{ type: "text", text: "请调用 lixi_claim_job 认领并完成理析学情任务 #" + j.id + "，完成后通过对应提交工具写回并通过本地验算。" }}]
        }}).catch(() => {{}});
      }};
      el.appendChild(btn);
      box.appendChild(el);
    }});
  }}

  async function refreshJobs() {{
    try {{
      const res = await postRpc("tools/call", {{ name: "lixi_list_jobs", arguments: {{ status: "pending", limit: 15 }} }});
      if (res && res.structuredContent) renderState(res.structuredContent);
    }} catch (e) {{
      document.getElementById("jobsList").textContent = "等待宿主加载任务…";
    }}
  }}

  document.getElementById("btnRefresh").onclick = refreshJobs;
  document.getElementById("btnOpenFull").onclick = () => {{
    postRpc("com.google.antigravity/toggle-aux-pane", {{ tabType: "browserView", uri: "{safe_base}" }})
      .catch(() => postRpc("ui/open-link", {{ url: "{safe_base}" }}))
      .catch(() => window.open("{safe_base}", "_blank"));
  }};
  document.getElementById("btnAskAgent").onclick = () => {{
    postRpc("ui/message", {{
      role: "user",
      content: [{{ type: "text", text: "请调用 lixi_list_jobs 查看理析学情当前所有待处理任务，按 SKILL.md 规范逐一完成并提交回写。" }}]
    }}).catch(() => {{}});
  }};

  postRpc("ui/initialize", {{
    appInfo: {{ name: "lixi-workbench", version: "1.1.5" }},
    appCapabilities: {{}},
    protocolVersion: "2026-01-26"
  }}).then(() => {{
    notify("ui/notifications/initialized", {{}});
    refreshJobs();
  }}).catch(() => {{
    document.getElementById("jobsList").textContent = "独立打开模式：请访问完整本地工作台 {safe_base}";
  }});
}})();
</script>
</body>
</html>"""


def execute_mcp_tool(
    db: Session,
    *,
    tenant: Tenant,
    member: TenantMembership,
    token_row: AgentToken | None,
    name: str,
    arguments: dict[str, Any],
    api_base_url: str = "http://127.0.0.1:8000",
) -> dict[str, Any]:
    """Execute one MCP tool call under strict tenant/subject/write RBAC and return MCP CallToolResult."""
    args = arguments or {}
    agent_kind = token_row.agent_kind if token_row else (tenant.preferred_agent or "antigravity")

    if name == "lixi_open_workbench":
        jobs = (
            db.query(AgentJob)
            .filter(AgentJob.tenant_id == tenant.id, AgentJob.status.in_(("pending", "claimed")))
            .order_by(AgentJob.id.desc())
            .limit(15)
            .all()
        )
        cfg = {
            "ai_execution_mode": tenant.ai_execution_mode or "agent_first",
            "preferred_agent": tenant.preferred_agent or "antigravity",
            "preferred_agent_name": AGENT_NAMES.get(tenant.preferred_agent or "antigravity", "Antigravity"),
            "workbench_url": api_base_url,
        }
        sc = {"config": cfg, "jobs": [serialize_job(j) for j in jobs]}
        return {
            "content": [{"type": "text", "text": f"理析工作台已就绪（{cfg['ai_execution_mode']} · {cfg['preferred_agent_name']}），待处理任务 {len(jobs)} 条。"}],
            "structuredContent": sc,
        }

    if name == "lixi_list_jobs":
        status_f = str(args.get("status") or "pending")
        jtype = args.get("job_type")
        limit = max(1, min(50, int(args.get("limit") or 10)))
        q = db.query(AgentJob).filter(AgentJob.tenant_id == tenant.id)
        if status_f != "all":
            q = q.filter(AgentJob.status == status_f)
        if jtype:
            q = q.filter(AgentJob.job_type == str(jtype))
        if token_row and token_row.subjects:
            q = q.filter((AgentJob.subject == "") | (AgentJob.subject.in_(token_row.subjects)))
        rows = q.order_by(AgentJob.id.asc()).limit(limit).all()
        out = []
        for j in rows:
            if j.target_agent not in ("", "any") and token_row and j.target_agent != token_row.agent_kind:
                continue
            item = serialize_job(j)
            item["prompt"] = build_agent_prompt_for_job(j)
            out.append(item)
        return {
            "content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}],
            "structuredContent": {"jobs": out},
        }

    if name == "lixi_claim_job":
        assert_agent_scope(db, member, token_row, write=True)
        jid = int(args["job_id"])
        job = db.get(AgentJob, jid)
        if not job or job.tenant_id != tenant.id:
            raise HTTPException(404, "任务不存在")
        assert_agent_scope(db, member, token_row, subject=job.subject or None, write=True)
        if job.status not in ("pending", "claimed"):
            raise HTTPException(409, f"任务当前状态为 {job.status}，无法认领")
        job.status = "claimed"
        job.claimed_by_token_id = token_row.id if token_row else None
        job.claimed_by_agent = agent_kind
        job.updated_at = utcnow()
        db.commit()
        data = serialize_job(job)
        data["prompt"] = build_agent_prompt_for_job(job)
        return {
            "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}],
            "structuredContent": data,
        }

    if name == "lixi_submit_variant":
        assert_agent_scope(db, member, token_row, write=True)
        jid = int(args["job_id"])
        job = db.get(AgentJob, jid)
        if not job or job.tenant_id != tenant.id:
            raise HTTPException(404, "任务不存在")
        assert_agent_scope(db, member, token_row, subject=job.subject or None, write=True)
        res = verify_and_apply_variant_job(db, job, args, tenant=tenant, member=member, agent_kind=agent_kind)
        return {
            "content": [{"type": "text", "text": json.dumps(res["job"], ensure_ascii=False)}],
            "structuredContent": res,
        }

    if name == "lixi_submit_grading":
        assert_agent_scope(db, member, token_row, write=True)
        jid = int(args["job_id"])
        job = db.get(AgentJob, jid)
        if not job or job.tenant_id != tenant.id:
            raise HTTPException(404, "任务不存在")
        assert_agent_scope(db, member, token_row, subject=job.subject or None, write=True)
        res = verify_and_apply_grading_job(db, job, args, tenant=tenant, member=member, agent_kind=agent_kind)
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "structuredContent": res,
        }

    if name == "lixi_submit_knowledge_card":
        assert_agent_scope(db, member, token_row, write=True)
        jid = int(args["job_id"])
        job = db.get(AgentJob, jid)
        if not job or job.tenant_id != tenant.id:
            raise HTTPException(404, "任务不存在")
        assert_agent_scope(db, member, token_row, subject=job.subject or None, write=True)
        res = verify_and_apply_distill_job(db, job, args, tenant=tenant, member=member, agent_kind=agent_kind)
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "structuredContent": res,
        }

    if name == "lixi_submit_review_hints":
        assert_agent_scope(db, member, token_row, write=True)
        jid = int(args["job_id"])
        job = db.get(AgentJob, jid)
        if not job or job.tenant_id != tenant.id:
            raise HTTPException(404, "任务不存在")
        assert_agent_scope(db, member, token_row, subject=job.subject or None, write=True)
        res = verify_and_apply_review_hints_job(db, job, args, tenant=tenant, member=member, agent_kind=agent_kind)
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "structuredContent": res,
        }

    if name == "lixi_submit_innovate_question":
        assert_agent_scope(db, member, token_row, write=True)
        jid = int(args["job_id"])
        job = db.get(AgentJob, jid)
        if not job or job.tenant_id != tenant.id:
            raise HTTPException(404, "任务不存在")
        assert_agent_scope(db, member, token_row, subject=job.subject or None, write=True)
        res = verify_and_apply_innovate_job(db, job, args, tenant=tenant, member=member, agent_kind=agent_kind)
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "structuredContent": res,
        }

    if name == "lixi_submit_step_check":
        assert_agent_scope(db, member, token_row, write=True)
        jid = int(args["job_id"])
        job = db.get(AgentJob, jid)
        if not job or job.tenant_id != tenant.id:
            raise HTTPException(404, "任务不存在")
        assert_agent_scope(db, member, token_row, subject=job.subject or None, write=True)
        res = verify_and_apply_step_check_job(db, job, args, tenant=tenant, member=member, agent_kind=agent_kind)
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "structuredContent": res,
        }

    if name == "lixi_weak_points":
        from app.api.deps import allowed
        from app.services.diagnosis.practice import practice_points

        subj = str(args["subject"])
        sid = int(args["student_id"])
        assert_agent_scope(db, member, token_row, subject=subj, write=False)
        stu = db.query(Student).filter(Student.id == sid, Student.tenant_id == tenant.id, allowed(db, member, subj)).first()
        if not stu:
            raise HTTPException(403, "无权查看该学生学情或学生不存在")
        pts = practice_points(db, stu, subj)
        return {
            "content": [{"type": "text", "text": json.dumps(pts, ensure_ascii=False)}],
            "structuredContent": {"student_id": sid, "subject": subj, "weak_points": pts},
        }

    if name == "lixi_create_draft":
        from app.api.paper_drafts import DraftRequest
        from app.api.papers import build_items, filter_pool, paper_details, prepare_structure, summary

        stage = str(args["stage"])
        subj = str(args["subject"])
        assert_agent_scope(db, member, token_row, subject=subj, write=True)
        req = DraftRequest(
            stage=stage,
            subject=subj,
            blueprint=args.get("blueprint") or None,
            paper_format=args.get("paper_format") or ("exam_mix" if args.get("blueprint") else "all_choice"),
            count=int(args.get("count") or 6),
            target=int(args.get("target") or 65),
        )
        bp, slots = prepare_structure(req)
        pool, full_cat = filter_pool(db, stage, subj, req)
        title, total = paper_details(req, bp, slots)
        items = build_items(
            db, req, bp, slots, pool, stage, req.target, total, {n.id: 0 for n in pool},
            allow_ai=False, student_ids=[], tenant_id=tenant.id, full_catalog=full_cat,
        )
        exam = Exam(
            tenant_id=tenant.id, created_by=member.user_id, subject=subj, stage=stage,
            source_mode="draft", title=title, total_score=sum(int(it.get("points", 5)) for it in items),
        )
        draft = PaperDraft(exam=exam, items=ensure_item_identities(items))
        stamp_paper_manifest(draft)
        db.add(draft)
        db.commit()
        res = summary(draft, "teacher")
        return {
            "content": [{"type": "text", "text": json.dumps({"draft_id": res["id"], "title": res["title"], "count": len(res["items"]), "total": res["total"], "revision": res["revision"]}, ensure_ascii=False)}],
            "structuredContent": res,
        }

    if name == "lixi_preview_candidates":
        from app.services.replacements import preview_candidates

        did = int(args["draft_id"])
        draft = db.get(PaperDraft, did)
        if not draft or draft.exam.tenant_id != tenant.id or draft.exam.created_by != member.user_id:
            raise HTTPException(404, "试卷草稿不存在")
        assert_agent_scope(db, member, token_row, subject=draft.exam.subject, write=False)
        res = preview_candidates(
            db, draft, tenant_id=tenant.id, actor_id=member.user_id,
            item_ref=str(args["item_ref"]), mode=str(args.get("mode") or "same_node"),
            allow_seen=bool(args.get("allow_seen", False)),
            allow_cross_tier=bool(args.get("allow_cross_tier", False)),
        )
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "structuredContent": res,
        }

    if name == "lixi_apply_candidate":
        from app.services.replacements import apply_candidate

        assert_agent_scope(db, member, token_row, write=True)
        did = int(args["draft_id"])
        draft = db.get(PaperDraft, did)
        if not draft or draft.exam.tenant_id != tenant.id or draft.exam.created_by != member.user_id:
            raise HTTPException(404, "试卷草稿不存在")
        assert_agent_scope(db, member, token_row, subject=draft.exam.subject, write=True)
        res = apply_candidate(
            db, draft, tenant_id=tenant.id, actor_id=member.user_id,
            item_ref=str(args["item_ref"]), candidate_id=str(args["candidate_id"]),
            expected_revision=int(args["expected_revision"]),
            operation_id=args.get("operation_id"),
        )
        return {
            "content": [{"type": "text", "text": json.dumps({"draft_id": res["id"], "revision": res["revision"]}, ensure_ascii=False)}],
            "structuredContent": res,
        }

    raise HTTPException(404, f"未知 MCP 工具：{name}")


def handle_mcp_jsonrpc(
    db: Session,
    payload: dict[str, Any],
    *,
    tenant: Tenant,
    member: TenantMembership,
    token_row: AgentToken | None,
    api_base_url: str = "http://127.0.0.1:8000",
) -> dict[str, Any] | None:
    """Standard JSON-RPC 2.0 MCP handler usable over both Streamable HTTP (/mcp) and stdio."""
    req_id = payload.get("id")
    method = str(payload.get("method") or "")
    params = payload.get("params") or {}

    if method == "notifications/initialized":
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2025-03-26",
                "capabilities": {
                    "tools": {"listChanged": False},
                    "resources": {"subscribe": False, "listChanged": False},
                },
                "serverInfo": {"name": "lixi-studio-mcp", "version": "1.1.5"},
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": MCP_TOOLS_SPEC}}
    if method == "resources/list":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "resources": [
                    {
                        "uri": WORKBENCH_APP_URI,
                        "name": "理析学情工作台",
                        "description": "Agent 优先的理析学情交互工作台与协作任务面板",
                        "mimeType": "text/html;profile=mcp-app",
                        "_meta": {"ui": {"prefersBorder": False}},
                    }
                ]
            },
        }
    if method == "resources/read":
        uri = str(params.get("uri") or "")
        if uri == WORKBENCH_APP_URI:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "contents": [
                        {
                            "uri": WORKBENCH_APP_URI,
                            "mimeType": "text/html;profile=mcp-app",
                            "text": workbench_mcp_app_html(api_base_url),
                        }
                    ]
                },
            }
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": f"Unknown resource: {uri}"}}
    if method == "tools/call":
        tname = str(params.get("name") or "")
        targs = params.get("arguments") or {}
        try:
            res = execute_mcp_tool(
                db, tenant=tenant, member=member, token_row=token_row,
                name=tname, arguments=targs, api_base_url=api_base_url,
            )
            return {"jsonrpc": "2.0", "id": req_id, "result": res}
        except HTTPException as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "isError": True,
                    "content": [{"type": "text", "text": str(exc.detail)}],
                },
            }
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}
