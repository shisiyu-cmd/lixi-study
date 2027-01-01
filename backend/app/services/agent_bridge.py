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

from collections import OrderedDict
import asyncio
import base64
import hashlib
import json
import mimetypes
import re
import secrets
import shutil
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Lock
from typing import Any

from fastapi import HTTPException
from sqlalchemy import and_, event, or_, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.api.deps import SUBJECTS, allowed, check_subject
from app.core.config import get_settings
from app.models.entities import (
    Classroom,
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
from app.models.learning import (
    AgentJob,
    AgentToken,
    Appeal,
    Assignment,
    Enrollment,
    Evidence,
    KnowledgeCard,
    Paper,
    PaperDraft,
    TenantKnowledgeCard,
)
from app.services.build_info import PRODUCT_VERSION
from app.services.paper_snapshot import ensure_item_identities, stamp_paper_manifest
from app.services.question_catalog import family_id_of
from app.services.runtime_logs import log_event, query_runtime_logs
from app.services.variants import choice_identity, equal, stem_family

EXECUTION_MODES = ("agent_first", "agent_only", "api_first")

_JOB_SUBS_LOCK = Lock()
_JOB_SUBSCRIBERS: dict[int, set[tuple[asyncio.AbstractEventLoop, asyncio.Queue[int]]]] = {}


def subscribe_agent_jobs(tenant_id: int, loop: asyncio.AbstractEventLoop) -> asyncio.Queue[int]:
    q: asyncio.Queue[int] = asyncio.Queue(maxsize=32)
    with _JOB_SUBS_LOCK:
        _JOB_SUBSCRIBERS.setdefault(int(tenant_id), set()).add((loop, q))
    return q


def unsubscribe_agent_jobs(tenant_id: int, loop: asyncio.AbstractEventLoop, q: asyncio.Queue[int]) -> None:
    with _JOB_SUBS_LOCK:
        bucket = _JOB_SUBSCRIBERS.get(int(tenant_id))
        if bucket:
            bucket.discard((loop, q))
            if not bucket:
                _JOB_SUBSCRIBERS.pop(int(tenant_id), None)


def notify_agent_jobs_changed(tenant_id: int) -> None:
    """Wake up any live SSE subscribers watching Agent collaboration jobs for ``tenant_id``."""
    with _JOB_SUBS_LOCK:
        targets = list(_JOB_SUBSCRIBERS.get(int(tenant_id), ()))
    for loop, q in targets:
        try:
            if not loop.is_closed():
                loop.call_soon_threadsafe(_push_job_signal, q, int(tenant_id))
        except Exception:
            pass


def _push_job_signal(q: asyncio.Queue[int], tid: int) -> None:
    try:
        if not q.full():
            q.put_nowait(tid)
    except Exception:
        pass


def _on_session_after_commit(session: Session) -> None:
    pending = session.info.pop("_pending_job_notify_tenants", None)
    if pending:
        for tid in list(pending):
            notify_agent_jobs_changed(int(tid))


def _on_session_after_rollback(session: Session) -> None:
    session.info.pop("_pending_job_notify_tenants", None)


event.listen(Session, "after_commit", _on_session_after_commit)
event.listen(Session, "after_rollback", _on_session_after_rollback)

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

VISION_JOB_TYPES = frozenset({"grade_submission", "step_check"})
REASONING_JOB_TYPES = frozenset({"ai_variant", "innovate_question", "distill_card", "review_hints"})

GLOBAL_AI_CAPABILITIES: tuple[dict[str, str], ...] = (
    {"id": "grade_submission", "label": "拍卷识图与批量批改", "module": "拍卷与复核 / 家长上传", "job_type": "grade_submission", "category": "vision"},
    {"id": "review_hints", "label": "复核页采分点 AI 核验", "module": "拍卷与复核", "job_type": "review_hints", "category": "reasoning"},
    {"id": "ai_variant", "label": "试卷与知识库情境变式", "module": "智能出卷 / 教材知识库", "job_type": "ai_variant", "category": "reasoning"},
    {"id": "innovate_question", "label": "校本创新题 AI 合成", "module": "校本题库与创新题", "job_type": "innovate_question", "category": "reasoning"},
    {"id": "distill_card", "label": "教材精讲卡 AI 蒸馏", "module": "教材知识库", "job_type": "distill_card", "category": "reasoning"},
    {"id": "step_check", "label": "手写解答步骤拍照核对", "module": "学生/家长练习中心", "job_type": "step_check", "category": "vision"},
    {"id": "test_connection", "label": "设置页 AI 连通性检测", "module": "账号与设置", "job_type": "heartbeat", "category": "default"},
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


def _token_matches_route(
    db: Session,
    tok: AgentToken,
    *,
    target_agent: str,
    subject: str | None = None,
    require_write: bool = True,
    require_owner: bool = False,
    student_id: int | None = None,
    draft_owner_id: int | None = None,
) -> bool:
    if tok.revoked:
        return False
    if require_write and not tok.can_write:
        return False
    if target_agent not in ("", "any") and tok.agent_kind != target_agent:
        return False
    if subject and tok.subjects and subject not in tok.subjects:
        return False
    mem = (
        db.query(TenantMembership)
        .filter_by(tenant_id=tok.tenant_id, user_id=tok.user_id)
        .first()
    )
    if not mem or mem.role not in ("owner", "teacher"):
        return False
    if require_owner and mem.role != "owner":
        return False
    if draft_owner_id is not None and mem.user_id != draft_owner_id:
        return False
    if subject and mem.role != "owner":
        has_assign = (
            db.query(Assignment.id)
            .filter_by(teacher_id=mem.user_id, tenant_id=mem.tenant_id, subject=subject)
            .first()
            is not None
        )
        if not has_assign:
            return False
    if student_id is not None:
        can_access_student = (
            db.query(Student.id)
            .filter(Student.id == student_id, allowed(db, mem, subject))
            .first()
            is not None
        )
        if not can_access_student:
            return False
    return True


def find_claimable_agent_tokens(
    db: Session,
    tenant: Tenant | None,
    *,
    job_type: str | None = None,
    subject: str | None = None,
    require_write: bool = True,
    require_owner: bool = False,
    student_id: int | None = None,
    draft_owner_id: int | None = None,
) -> list[AgentToken]:
    """Return active tokens that can ACTUALLY claim and complete this exact resource/subject/job_type."""
    if tenant is None:
        return []
    eff_require_owner = bool(require_owner or job_type == "distill_card")
    target_agent = resolve_agent_for_job_type(tenant, job_type)[0] if job_type else selected_agent_info(tenant)[0]
    tokens = (
        db.query(AgentToken)
        .filter(AgentToken.tenant_id == tenant.id, AgentToken.revoked.is_(False))
        .all()
    )
    return [
        t
        for t in tokens
        if _token_matches_route(
            db,
            t,
            target_agent=target_agent,
            subject=subject,
            require_write=require_write,
            require_owner=eff_require_owner,
            student_id=student_id,
            draft_owner_id=draft_owner_id,
        )
    ]


def has_active_agent_route(
    db: Session,
    tenant: Tenant | None,
    *,
    job_type: str | None = None,
    subject: str | None = None,
    require_write: bool = True,
    require_owner: bool = False,
    student_id: int | None = None,
    draft_owner_id: int | None = None,
) -> bool:
    """Return True when AI calls for ``tenant`` should route through the selected Agent.

    - ``api_first``  -> False (traditional API Key preferred)
    - ``agent_only`` -> True ONLY when a claimable token exists (or caller checks ``ensure_agent_route_claimable``
                        which raises 409 instead of silently falling back to paid API or stranding orphan jobs!)
    - ``agent_first``-> True ONLY when an active, authorized AgentToken exists that can actually
                        claim/complete this exact ``(job_type, subject, student/draft/owner)`` resource.
    """
    if tenant is None:
        return False
    mode = tenant.ai_execution_mode if tenant.ai_execution_mode in EXECUTION_MODES else "agent_first"
    if mode == "api_first":
        return False
    claimable = find_claimable_agent_tokens(
        db,
        tenant,
        job_type=job_type,
        subject=subject,
        require_write=require_write,
        require_owner=require_owner,
        student_id=student_id,
        draft_owner_id=draft_owner_id,
    )
    if claimable:
        return True
    return False


def ensure_agent_route_claimable(
    db: Session,
    tenant: Tenant | None,
    *,
    job_type: str,
    subject: str | None = None,
    require_write: bool = True,
    require_owner: bool = False,
    student_id: int | None = None,
    draft_owner_id: int | None = None,
) -> bool:
    """Decide whether to route to Agent; in ``agent_only`` mode, raise 409 if no online token can claim this resource.

    - ``api_first``  -> False
    - ``agent_first``-> True iff at least one active token can claim this exact resource (otherwise False so no zombie job is created)
    - ``agent_only`` -> True iff at least one active token can claim this exact resource; otherwise raises 409 with clear blocker reason
                        (NEVER falls back to cloud API Key, NEVER strands an unclaimable pending_agent job).
    """
    if tenant is None:
        return False
    mode = tenant.ai_execution_mode if tenant.ai_execution_mode in EXECUTION_MODES else "agent_first"
    if mode == "api_first":
        return False
    claimable = find_claimable_agent_tokens(
        db,
        tenant,
        job_type=job_type,
        subject=subject,
        require_write=require_write,
        require_owner=require_owner,
        student_id=student_id,
        draft_owner_id=draft_owner_id,
    )
    if claimable:
        return True
    if mode == "agent_only":
        target_id, target_name = resolve_agent_for_job_type(tenant, job_type)
        if require_owner or job_type == "distill_card":
            raise HTTPException(
                409,
                f"当前为「仅用 Agent」模式，但教材知识卡提炼任务仅空间管理员的 {target_name} 可写令牌可认领；"
                "请使用空间管理员账号签发可写令牌，或在「账号与设置」切换执行模式。",
            )
        if student_id is not None:
            raise HTTPException(
                409,
                f"当前为「仅用 Agent」模式，但暂无拥有该学生任教权限的 {target_name} 可写令牌可接单；"
                "请由空间管理员或该生任课教师签发可写令牌，或调整授权后再试（已阻止自动调用付费 API）。",
            )
        if draft_owner_id is not None:
            raise HTTPException(
                409,
                f"当前为「仅用 Agent」模式，但暂无属于本草稿作者的 {target_name} 可写令牌可接单；"
                "请先在「账号与设置 → Agent 桥接」签发自己的可写令牌。",
            )
        raise HTTPException(
            409,
            f"当前为「仅用 Agent」模式，但暂无可认领本任务（{target_name}）的在线可写令牌；"
            "请先在「账号与设置 → Agent 桥接」发放对应令牌，或切换为「Agent 优先，API 兜底」。",
        )
    return False


def enqueue_batch_variant_jobs_for_doc(
    db: Session,
    tenant: Tenant,
    doc: Paper | PaperDraft,
    *,
    created_by: int,
    max_jobs: int = 3,
) -> list[AgentJob]:
    """Automatically enqueue up to ``max_jobs`` ai_variant Agent jobs for eligible slots on a newly created draft/paper."""
    from app.services.ai_variant import supports_ai_variant

    is_draft = isinstance(doc, PaperDraft)
    resource_kind = "draft" if is_draft else "paper"
    resource_id = doc.exam_id if is_draft else doc.id
    cur_rev = int(getattr(doc, "revision", 1) or 1)
    queued: list[AgentJob] = []
    for idx, it in enumerate(list(doc.items or [])):
        if len(queued) >= max_jobs:
            break
        if not supports_ai_variant(it):
            continue
        job = enqueue_agent_job(
            db,
            tenant=tenant,
            created_by=created_by,
            subject=doc.exam.subject,
            job_type="ai_variant",
            resource_kind=resource_kind,
            resource_id=resource_id,
            slot_index=idx,
            expected_revision=cur_rev,
            payload={
                "paper_title": doc.exam.title,
                "stage": doc.exam.stage,
                "subject": doc.exam.subject,
                "slot_index": idx,
                "batch_variant": True,
                "slot_snapshot": slot_snapshot(it),
                "slot_id": it.get("slot_id") or f"s{idx + 1}",
                "node_id": it.get("node"),
                "node_code": it.get("code") or "",
                "node_name": it.get("name") or "",
                "tier": it.get("tier") or "medium",
                "points": int(it.get("points") or 5),
                "question_kind": it.get("question_kind") or ("single_choice" if it.get("choices") else "blank"),
                "original_stem": it.get("stem") or "",
                "original_choices": it.get("choices") or [],
                "original_key": it.get("key") or "",
                "original_family_id": it.get("family_id") or "",
                "extra_instructions": "批量组卷自动派发：请为本题创作新情境变式，教师核准后再应用到试卷。",
            },
        )
        queued.append(job)
    return queued


def resolve_agent_for_job_type(tenant: Tenant | None, job_type: str) -> tuple[str, str]:
    """Resolve effective ``(agent_id, display_name)`` honoring optional Vision vs Reasoning split."""
    pref, pref_name, _ = selected_agent_info(tenant)
    if tenant is None:
        return pref, pref_name
    override: str | None = None
    if job_type in VISION_JOB_TYPES:
        override = (getattr(tenant, "vision_agent", None) or "").strip() or None
    elif job_type in REASONING_JOB_TYPES:
        override = (getattr(tenant, "reasoning_agent", None) or "").strip() or None
    if override and (override in AGENT_IDS or override == "any"):
        name = "任意已接入 Agent" if override == "any" else AGENT_NAMES.get(override, override)
        return override, name
    return pref, pref_name


def describe_unmatched_vision_route(
    db: Session,
    tenant: Tenant | None,
    *,
    subject: str | None = None,
    student_id: int | None = None,
) -> str | None:
    """When upload falls through with neither matching Agent nor API key, explain if another Agent is online/ready."""
    if tenant is None:
        return None
    mode = tenant.ai_execution_mode if tenant.ai_execution_mode in EXECUTION_MODES else "agent_first"
    if mode == "api_first":
        return None
    vis_id, vis_name = resolve_agent_for_job_type(tenant, "grade_submission")
    if vis_id == "any":
        return None
    active_other = [
        t
        for t in (
            db.query(AgentToken)
            .filter(AgentToken.tenant_id == tenant.id, AgentToken.revoked.is_(False))
            .all()
        )
        if t.agent_kind != vis_id
        and _token_matches_route(
            db,
            t,
            target_agent="any",
            subject=subject,
            require_write=True,
            student_id=student_id,
        )
    ]
    if not active_other:
        return None
    online_other = [t for t in active_other if _is_online(t.last_seen_at)]
    shown = online_other or active_other
    names = "、".join(sorted({AGENT_NAMES.get(t.agent_kind, t.agent_kind) for t in shown}))
    state_label = "在线" if online_other else "已签发令牌"
    return (
        f"当前检测到 {state_label} 的 Agent（{names}），但本空间拍卷识图路由仍设置为「{vis_name}」且未配置视觉 API；"
        f"请到「账号与设置 → AI 与 Agent」将默认/识图 Agent 切换为「{names}」或开启「允许任意已接入 Agent 抢单」。"
    )


def get_global_ai_routing_matrix(db: Session, tenant: Tenant, has_api_key: bool) -> list[dict[str, Any]]:
    """Build the 7-capability global AI routing table distinguishing configured / token_ready / online."""
    _, _, mode = selected_agent_info(tenant)
    tokens = (
        db.query(AgentToken)
        .filter(AgentToken.tenant_id == tenant.id, AgentToken.revoked.is_(False))
        .all()
    )
    rows: list[dict[str, Any]] = []
    for cap in GLOBAL_AI_CAPABILITIES:
        jtype = cap["job_type"]
        eff_agent, eff_name = resolve_agent_for_job_type(tenant, jtype)
        req_write = jtype != "heartbeat"
        matching_tokens = [
            t for t in tokens
            if _token_matches_route(db, t, target_agent=eff_agent, subject=None, require_write=req_write)
        ]
        token_ready = bool(matching_tokens)
        online = any(_is_online(t.last_seen_at) for t in matching_tokens)
        if mode == "agent_only" or (mode == "agent_first" and token_ready):
            route = "agent"
            if online:
                target_label = f"→ {eff_name}（在线）"
            elif token_ready:
                target_label = f"→ {eff_name}（已签发令牌，待连接）"
            else:
                target_label = f"→ {eff_name}（仅用 Agent，请签发对应可写令牌）"
        elif has_api_key:
            route = "api_fallback"
            target_label = "→ 传统 API（未签发匹配的 Agent 令牌时兜底）" if mode == "agent_first" else "→ 传统 API 优先"
        else:
            route = "unconfigured"
            target_label = f"待为 {eff_name} 签发可写令牌或配置 API"
        rows.append(
            {
                **cap,
                "route": route,
                "target_label": target_label,
                "target_agent": eff_agent,
                "configured": mode != "api_first",
                "token_ready": token_ready,
                "online": online,
            }
        )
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
    """Create and persist a typed AgentJob targeted at the tenant's selected (or split) Agent."""
    resolved_id, _ = resolve_agent_for_job_type(tenant, job_type)
    eff_target = (target_agent or resolved_id or "any").strip()
    if eff_target not in AGENT_IDS and eff_target != "any":
        eff_target = resolved_id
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
        notify_agent_jobs_changed(tenant.id)
    else:
        db.flush()
        # Notify SSE subscribers ONLY when the enclosing transaction commits cleanly (never on rollback).
        db.info.setdefault("_pending_job_notify_tenants", set()).add(int(tenant.id))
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


def _sanitize_job_payload_for_external(raw_payload: dict[str, Any] | None, job_type: str) -> dict[str, Any]:
    """Strip host absolute/upload paths and internal worker counters from serialized payloads & prompts."""
    p = dict(raw_payload or {})
    local_list = p.pop("local_image_paths", None)
    local_one = p.pop("local_image_path", None)
    raw_imgs = p.pop("raw_images", None)
    step_url = p.pop("step_image_url", None)
    p.pop("_retry_count", None)
    if job_type in ("grade_submission", "step_check"):
        if job_type == "grade_submission":
            img_count = (
                len(raw_imgs)
                if isinstance(raw_imgs, list) and raw_imgs
                else (len(local_list) if isinstance(local_list, list) else 0)
            )
        else:
            img_count = 1 if (step_url or local_one) else 0
        p["image_count"] = img_count
        p["image_indices"] = list(range(img_count))
        p["image_access_tool"] = "lixi_get_job_image"
    return p


def serialize_job(row: AgentJob) -> dict[str, Any]:
    raw_payload = row.payload or {}
    return {
        "id": row.id,
        "tenant_id": row.tenant_id,
        "subject": row.subject,
        "job_type": row.job_type,
        "target_agent": row.target_agent,
        "target_agent_name": "任意已接入 Agent" if row.target_agent in ("", "any") else AGENT_NAMES.get(row.target_agent, row.target_agent),
        "status": row.status,
        "claimed_by_agent": row.claimed_by_agent or None,
        "retry_count": int(raw_payload.get("_retry_count") or 0),
        "resource_kind": row.resource_kind,
        "resource_id": row.resource_id,
        "slot_index": row.slot_index,
        "expected_revision": row.expected_revision,
        "payload": _sanitize_job_payload_for_external(raw_payload, row.job_type),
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
    log_event(
        "INFO",
        "agent_bridge",
        "agent_bridge.token_issued",
        f"已签发 {AGENT_NAMES[kind]} 令牌（{row.token_prefix}，{'可写' if row.can_write else '只读'}，学科 {len(clean_subjects)} 科）",
        tenant_id=tenant.id,
    )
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


_SAFE_STEP_EVIDENCE: dict[str, str] = {
    "hit": "已检测到该关键步骤，请继续保持规范书写",
    "partial": "该步骤尚不完整，请核对公式条件、代入过程或单位",
    "miss": "暂未检测到该关键步骤，请先检查核心方程与已知条件",
    "pending": "待对照核查（交卷后可查看标准采分点与详解）",
}


def sanitize_step_check_for_audience(
    raw_res: dict[str, Any],
    rubric: list[dict[str, Any]] | None,
    *,
    reveal_solution: bool,
    scaffolding_hints: list[str] | None = None,
) -> dict[str, Any]:
    """Unified audience serializer for ALL step-check paths (VLM, Agent, and offline fallback).

    When ``reveal_solution`` is False (student or parent before paper submission):
    - NEVER expose raw rubric step names (which often contain intermediate answers like k=12 or area=9).
    - NEVER forward raw model/Agent free-text ``evidence``, ``student_steps_summary``, or ``coaching_tip``.
    - ALWAYS derive step points and ``max_score`` from the server-owned ``rubric``.
    """
    rubric_list = [r for r in (rubric or []) if isinstance(r, dict)]
    raw_hits = [h for h in (raw_res.get("hits") or []) if isinstance(h, dict)]
    server_max = round(sum(float(r.get("points", 2)) for r in rubric_list), 1) if rubric_list else round(
        sum(float(h.get("points") or 0) for h in raw_hits), 1
    )

    ratios = {"hit": 1.0, "partial": 0.5, "miss": 0.0}
    safe_hits: list[dict[str, Any]] = []
    all_graded = bool(raw_hits) and (not rubric_list or len(raw_hits) == len(rubric_list))
    earned = 0.0

    count = len(rubric_list) if rubric_list else len(raw_hits)
    for idx in range(count):
        r_ref = rubric_list[idx] if idx < len(rubric_list) else {}
        h = raw_hits[idx] if idx < len(raw_hits) else {}
        st = str(h.get("status") or "pending")
        if st not in ("hit", "partial", "miss", "pending"):
            st = "pending"
        pts = float(r_ref.get("points", 2)) if r_ref else float(h.get("points") or 0)
        if st in ratios:
            earned += pts * ratios[st]
        else:
            all_graded = False
        if reveal_solution:
            step_name = str(r_ref.get("name") or h.get("name") or f"步骤 {idx + 1}")
            ev_text = str(h.get("evidence") or _SAFE_STEP_EVIDENCE[st])
        else:
            step_name = f"步骤 {idx + 1}"
            ev_text = _SAFE_STEP_EVIDENCE[st]
        safe_hits.append(
            {
                "name": step_name,
                "points": pts,
                "status": st,
                "evidence": ev_text,
            }
        )

    auto_graded = bool(raw_res.get("auto_graded")) and all_graded and count > 0
    earned_out = round(earned, 1) if auto_graded else None

    if reveal_solution:
        summary_text = str(raw_res.get("student_steps_summary") or "已完成手写解题步骤核对")
        tip_text = str(raw_res.get("coaching_tip") or "请对照采分点补全漏写步骤后再复练。")
    else:
        if auto_graded:
            n_hit = sum(1 for x in safe_hits if x["status"] == "hit")
            n_part = sum(1 for x in safe_hits if x["status"] == "partial")
            n_miss = sum(1 for x in safe_hits if x["status"] == "miss")
            summary_text = (
                f"已完成步骤结构核查：命中 {n_hit} 项、部分命中 {n_part} 项、待补全 {n_miss} 项"
                "（交卷后可查看标准采分点与详细解析）。"
            )
        else:
            summary_text = "未取得完整步骤核查结果，请自查后交卷查看标准采分点与解析。"
        vetted = [str(x).strip() for x in (scaffolding_hints or []) if str(x).strip()]
        tip_text = (
            f"审题思路提示：{'；'.join(vetted[:2])}"
            if vetted
            else "请逐条检查已知条件、主方程、代入数据与单位换算，交卷后可对照完整解析复盘。"
        )

    return {
        "student_steps_summary": summary_text,
        "earned_score": earned_out,
        "max_score": server_max,
        "hits": safe_hits,
        "coaching_tip": tip_text,
        "auto_graded": auto_graded,
        "provider": str(raw_res.get("provider") or ""),
    }


def serialize_step_check_job_for_family(row: AgentJob, *, reveal_solution: bool = False) -> dict[str, Any]:
    """Family-safe serializer for student/parent step_check polling: NEVER exposes payload, prompt, solution, rubric, or paths."""
    raw_res = row.result if isinstance(row.result, dict) else None
    safe_res: dict[str, Any] | None = None
    if raw_res is not None:
        payload = row.payload if isinstance(row.payload, dict) else {}
        safe_res = sanitize_step_check_for_audience(
            raw_res,
            payload.get("rubric") or [],
            reveal_solution=reveal_solution,
            scaffolding_hints=payload.get("scaffolding_hints") or [],
        )
    return {
        "id": row.id,
        "job_type": row.job_type,
        "target_agent": row.target_agent,
        "target_agent_name": "任意已接入 Agent" if row.target_agent in ("", "any") else AGENT_NAMES.get(row.target_agent, row.target_agent),
        "status": row.status,
        "claimed_by_agent": row.claimed_by_agent or None,
        "result": safe_res,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "completed_at": row.completed_at.isoformat() if row.completed_at else None,
    }


def cleanup_step_check_file(job: AgentJob) -> None:
    """Safely delete an ephemeral step-check photo strictly inside UPLOAD_DIR."""
    if job.job_type != "step_check":
        return
    p = job.payload or {}
    raw_path = str(p.get("local_image_path") or "").strip()
    if not raw_path:
        return
    try:
        upload_root = get_settings().upload_path.resolve()
        candidate = Path(raw_path).resolve()
        candidate.relative_to(upload_root)
        candidate.unlink(missing_ok=True)
    except Exception:
        pass


def can_actor_access_job(
    db: Session,
    job: AgentJob,
    tenant: Tenant,
    member: TenantMembership,
    token_row: AgentToken | None,
    *,
    write: bool = False,
) -> tuple[bool, int, str]:
    """Unified RBAC check for EVERY AgentJob read, list, claim, cancel, submit, and image fetch."""
    if job.tenant_id != tenant.id:
        return False, 404, "任务不存在"
    if write and token_row is not None and not token_row.can_write:
        return False, 403, "该 Agent 令牌为只读权限，禁止写入"
    if token_row is not None:
        if job.subject and token_row.subjects and job.subject not in token_row.subjects:
            return False, 403, f"该 Agent 令牌未获得 {job.subject} 学科授权"
        if job.target_agent not in ("", "any") and job.target_agent != token_row.agent_kind:
            target_label = AGENT_NAMES.get(job.target_agent, job.target_agent)
            return False, 403, f"该任务定向派发给 {target_label}，当前令牌无权访问"
    if job.subject and member.role != "owner":
        has_subj = (
            db.query(Assignment.id)
            .filter_by(teacher_id=member.user_id, tenant_id=member.tenant_id, subject=job.subject)
            .first()
            is not None
        )
        if not has_subj:
            return False, 403, "没有该学科的任教权限"
    if job.job_type == "distill_card" and member.role != "owner":
        return False, 403, "仅空间管理员可操作教材知识卡提炼任务"
    if job.resource_kind == "draft" and job.resource_id is not None:
        draft = db.get(PaperDraft, job.resource_id)
        if not draft or draft.exam.tenant_id != tenant.id:
            return False, 404, "目标试卷草稿不存在"
        if draft.exam.created_by != member.user_id:
            return False, 403, "无权访问他人私有试卷草稿任务"
    elif job.resource_kind == "paper" and job.resource_id is not None:
        paper = db.get(Paper, job.resource_id)
        if not paper or paper.exam.tenant_id != tenant.id:
            return False, 404, "目标试卷不存在"
        subj = job.subject or paper.exam.subject
        if db.query(Student.id).filter(Student.id == paper.student_id, allowed(db, member, subj)).first() is None:
            return False, 403, "无权访问该学生的试卷任务"
    elif job.resource_kind == "submission" and job.resource_id is not None:
        sub = db.get(ExamSubmission, job.resource_id)
        if not sub or sub.status == "withdrawn" or sub.tenant_id != tenant.id:
            return False, 404, "目标提交记录不存在"
        subj = job.subject or sub.exam.subject
        if db.query(Student.id).filter(Student.id == sub.student_id, allowed(db, member, subj)).first() is None:
            return False, 403, "无权访问该学生的批改任务"
    return True, 200, ""


def assert_job_access(
    db: Session,
    job: AgentJob | None,
    tenant: Tenant,
    member: TenantMembership,
    token_row: AgentToken | None,
    *,
    write: bool = False,
) -> AgentJob:
    if job is None:
        raise HTTPException(404, "任务不存在")
    ok, code, msg = can_actor_access_job(db, job, tenant, member, token_row, write=write)
    if not ok:
        raise HTTPException(code, msg)
    return job


def slot_snapshot(item: dict) -> str:
    encoded = json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def check_variant_target(job: AgentJob, doc: Paper | PaperDraft) -> int:
    """Only server-created batches may rebase an unchanged slot across revisions."""
    idx = job.slot_index
    items = doc.items or []
    if idx is None or not 0 <= idx < len(items):
        raise HTTPException(409, "原题位已移除，请重新发起变式")
    item = items[idx]
    data = job.payload or {}
    current = int(doc.revision or 1)
    slot_id = item.get("slot_id") or f"s{idx + 1}"
    fingerprint = data.get("slot_snapshot")
    if data.get("slot_id") != slot_id or (fingerprint and fingerprint != slot_snapshot(item)):
        raise HTTPException(409, "原题已移动或内容已更改，已保留卷面，请重新发起变式")
    if not fingerprint and (data.get("original_stem") != item.get("stem")
                            or data.get("original_key") != (item.get("key") or "")):
        raise HTTPException(409, "无法核对原题，请重新发起变式")
    if not (data.get("batch_variant") and fingerprint):
        revisions = (job.expected_revision, (job.result or {}).get("base_revision"))
        if any(rev is not None and int(rev) != current for rev in revisions):
            raise HTTPException(409, f"试卷已更新至第 {current} 版，请重新发起变式")
    return idx


def reclaim_expired_agent_jobs(
    db: Session,
    tenant_id: int,
    *,
    lease_minutes: int = 30,
) -> int:
    """Automatically return claimed jobs whose lease exceeded ``lease_minutes`` back to pending."""
    now = utcnow()
    lease_cutoff = now - timedelta(minutes=lease_minutes)
    dialect_name = getattr(getattr(db.get_bind(), "dialect", None), "name", "") or ""
    if dialect_name == "sqlite":
        now_cmp = now.replace(tzinfo=None)
        lease_cmp = lease_cutoff.replace(tzinfo=None)
    else:
        now_cmp = now
        lease_cmp = lease_cutoff
    # Read-first fast path: avoid acquiring a SQLite write lock during concurrent read-only GET/SSE requests
    # when there are no expired leases to reclaim (99.9%+ of calls).
    expired_id = (
        db.query(AgentJob.id)
        .filter(
            AgentJob.tenant_id == tenant_id,
            AgentJob.status == "claimed",
            AgentJob.updated_at < lease_cmp,
        )
        .first()
    )
    if expired_id is None:
        return 0

    stmt = (
        update(AgentJob)
        .where(
            AgentJob.tenant_id == tenant_id,
            AgentJob.status == "claimed",
            AgentJob.updated_at < lease_cmp,
        )
        .values(
            status="pending",
            claimed_by_token_id=None,
            claimed_by_agent="",
            validation_error=f"上次认领超过 {lease_minutes} 分钟未回传，已自动回收等待重试",
            updated_at=now_cmp,
        )
        .execution_options(synchronize_session=False)
    )
    try:
        res = db.execute(stmt)
        reclaimed = int(res.rowcount or 0)
        if reclaimed > 0:
            db.commit()
            notify_agent_jobs_changed(tenant_id)
        elif not db.new and not db.dirty and not db.deleted:
            db.rollback()
        return reclaimed
    except OperationalError as exc:
        msg = str(exc).lower()
        if "locked" in msg or "busy" in msg:
            if not db.new and not db.dirty and not db.deleted:
                db.rollback()
            return 0
        raise


def list_visible_jobs(
    db: Session,
    tenant: Tenant,
    member: TenantMembership,
    token_row: AgentToken | None,
    *,
    statuses: tuple[str, ...] | None = None,
    job_type: str | None = None,
    limit: int | None = 10,
    asc: bool = True,
    resource_kind: str | None = None,
    resource_id: int | None = None,
    approvals_only: bool = False,
) -> list[AgentJob]:
    """Filter strictly by RBAC/target_agent/subject BEFORE applying limit (reclaiming expired leases first)."""
    if statuses is None or "pending" in statuses or "claimed" in statuses:
        reclaim_expired_agent_jobs(db, tenant.id)
    q = db.query(AgentJob).filter(AgentJob.tenant_id == tenant.id)
    if statuses:
        q = q.filter(AgentJob.status.in_(statuses))
    if job_type:
        q = q.filter(AgentJob.job_type == job_type)
    if resource_kind:
        q = q.filter(AgentJob.resource_kind == resource_kind)
    if resource_id is not None:
        q = q.filter(AgentJob.resource_id == resource_id)
    if token_row is not None:
        if token_row.subjects:
            q = q.filter((AgentJob.subject == "") | (AgentJob.subject.in_(token_row.subjects)))
        q = q.filter(AgentJob.target_agent.in_(("", "any", token_row.agent_kind)))
    q = q.order_by(AgentJob.id.asc() if asc else AgentJob.id.desc())
    cap = max(1, min(100, int(limit))) if limit is not None else None
    visible: list[AgentJob] = []
    for row in q.yield_per(50):
        ok, _, _ = can_actor_access_job(db, row, tenant, member, token_row, write=False)
        if ok:
            if approvals_only:
                result = row.result or {}
                if result.get("applied_directly") is not False or not result.get("candidate_item"):
                    continue
                if row.resource_kind not in ("draft", "paper"):
                    continue
                doc = db.get(PaperDraft if row.resource_kind == "draft" else Paper, row.resource_id)
                if not doc or (isinstance(doc, Paper) and doc.submission_id):
                    continue
                try:
                    check_variant_target(row, doc)
                except HTTPException:
                    continue
            visible.append(row)
            if cap is not None and len(visible) >= cap:
                break
    return visible


def claim_agent_job(
    db: Session,
    job_id: int,
    *,
    tenant: Tenant,
    member: TenantMembership,
    token_row: AgentToken | None,
    lease_minutes: int = 30,
) -> AgentJob:
    """Atomically claim a pending job (or renew own active claim / expired lease); rejects hijack with 409."""
    job = assert_job_access(db, db.get(AgentJob, job_id), tenant, member, token_row, write=True)
    agent_kind = token_row.agent_kind if token_row else (tenant.preferred_agent or "antigravity")
    tok_id = token_row.id if token_row else None
    now = utcnow()
    lease_cutoff = now - timedelta(minutes=lease_minutes)
    dialect_name = getattr(getattr(db.get_bind(), "dialect", None), "name", "") or ""
    if dialect_name == "sqlite":
        now_cmp = now.replace(tzinfo=None)
        lease_cmp = lease_cutoff.replace(tzinfo=None)
    else:
        now_cmp = now
        lease_cmp = lease_cutoff

    same_claimer = (
        (AgentJob.claimed_by_token_id == tok_id)
        if tok_id is not None
        else and_(AgentJob.claimed_by_token_id.is_(None), AgentJob.claimed_by_agent == agent_kind)
    )
    stmt = (
        update(AgentJob)
        .where(
            AgentJob.id == job.id,
            AgentJob.tenant_id == tenant.id,
            or_(
                AgentJob.status == "pending",
                and_(AgentJob.status == "claimed", same_claimer),
                and_(AgentJob.status == "claimed", AgentJob.updated_at < lease_cmp),
            ),
        )
        .values(
            status="claimed",
            claimed_by_token_id=tok_id,
            claimed_by_agent=agent_kind,
            updated_at=now_cmp,
        )
        .execution_options(synchronize_session=False)
    )
    res = db.execute(stmt)
    if res.rowcount == 0:
        db.rollback()
        fresh = db.get(AgentJob, job_id)
        if fresh and fresh.status == "claimed":
            raise HTTPException(409, "任务已被其他 Agent 认领，禁止抢占")
        raise HTTPException(409, f"任务当前状态为 {fresh.status if fresh else 'unknown'}，无法认领")
    db.commit()
    db.expire(job)
    db.refresh(job)
    notify_agent_jobs_changed(tenant.id)
    return job


def release_agent_job(
    db: Session,
    job_id: int,
    *,
    tenant: Tenant,
    member: TenantMembership,
    token_row: AgentToken | None,
    reason: str = "",
    retryable: bool = True,
    max_retries: int = 3,
) -> AgentJob:
    """Atomically release a claimed job after handler failure or deterministic rejection.

    - Strictly requires ``status == "claimed"`` and matching claim ownership (conditional UPDATE),
      preventing duplicate releases from inflating ``_retry_count`` or overwriting completed work.
    - Token callers may ONLY release jobs currently claimed by that exact token.
    - Commits before notifying SSE subscribers.
    """
    from app.services.runtime_logs import redact_sensitive_text

    job = assert_job_access(db, db.get(AgentJob, job_id), tenant, member, token_row, write=True)
    if job.status != "claimed":
        raise HTTPException(409, f"任务当前状态为 {job.status}，仅已认领（claimed）的任务可释放")
    if token_row is not None and job.claimed_by_token_id != token_row.id:
        raise HTTPException(409, "该任务已由其他 Agent 认领，禁止越权释放")

    clean_reason = redact_sensitive_text(str(reason or "外部处理器执行失败")).strip()[:400]
    payload = dict(job.payload or {})
    retries = int(payload.get("_retry_count") or 0)
    limit = max(1, int(max_retries))
    if retryable and retries < limit:
        payload["_retry_count"] = retries + 1
        next_status = "pending"
        next_claimed_agent = ""
        next_error = f"第 {retries + 1} 次尝试失败（已重新入队等待重试）：{clean_reason}"[:400]
    else:
        payload["_retry_count"] = retries + 1 if retryable else retries
        next_status = "rejected"
        next_claimed_agent = job.claimed_by_agent or ""
        next_error = (
            f"已达最大重试次数（{limit} 次），已暂停待人工处理：{clean_reason}"
            if retryable
            else f"回传结果被校验拒绝（待人工处理或重试）：{clean_reason}"
        )[:400]

    now = utcnow()
    dialect_name = getattr(getattr(db.get_bind(), "dialect", None), "name", "") or ""
    now_cmp = now.replace(tzinfo=None) if dialect_name == "sqlite" else now
    where_conds = [
        AgentJob.id == job.id,
        AgentJob.tenant_id == tenant.id,
        AgentJob.status == "claimed",
    ]
    if token_row is not None:
        where_conds.append(AgentJob.claimed_by_token_id == token_row.id)
    stmt = (
        update(AgentJob)
        .where(*where_conds)
        .values(
            status=next_status,
            claimed_by_token_id=None,
            claimed_by_agent=next_claimed_agent,
            payload=payload,
            validation_error=next_error,
            updated_at=now_cmp,
        )
        .execution_options(synchronize_session=False)
    )
    res = db.execute(stmt)
    if res.rowcount == 0:
        db.rollback()
        fresh = db.get(AgentJob, job_id)
        if fresh and fresh.status == "claimed":
            raise HTTPException(409, "该任务已由其他 Agent 认领，禁止越权释放")
        raise HTTPException(409, f"任务当前状态为 {fresh.status if fresh else 'unknown'}，不可重复释放")

    if next_status == "rejected" and job.job_type == "grade_submission" and job.resource_id is not None:
        sub = db.get(ExamSubmission, job.resource_id)
        if sub and sub.tenant_id == tenant.id and sub.status == "pending_agent":
            sub.ai_summary = f"外部 Agent 批改未完成：{clean_reason}（可在 Agent 协作中心查看原因并重试）"[:400]
    db.commit()
    db.expire(job)
    db.refresh(job)
    notify_agent_jobs_changed(tenant.id)
    return job


def retry_agent_job(
    db: Session,
    job_id: int,
    *,
    tenant: Tenant,
    member: TenantMembership,
) -> AgentJob:
    """Teacher-only manual retry: move a rejected/cancelled/stalled job cleanly back to pending."""
    job = assert_job_access(db, db.get(AgentJob, job_id), tenant, member, None, write=True)
    if job.status == "completed":
        raise HTTPException(409, "已完成任务不可重置")
    if job.job_type == "grade_submission" and job.resource_id is not None:
        sub = db.get(ExamSubmission, job.resource_id)
        if sub and sub.tenant_id == tenant.id:
            if sub.status == "confirmed":
                raise HTTPException(409, "对应答卷已由教师确认，禁止重试覆盖")
            if sub.status in ("cancelled_agent", "pending_agent"):
                sub.status = "pending_agent"
                sub.ai_summary = "教师已重新发起外部 Agent 批改，等待接单。"
    payload = dict(job.payload or {})
    payload["_retry_count"] = 0
    job.payload = payload
    job.status = "pending"
    job.claimed_by_token_id = None
    job.claimed_by_agent = ""
    job.validation_error = ""
    job.updated_at = utcnow()
    db.commit()
    db.refresh(job)
    notify_agent_jobs_changed(tenant.id)
    return job


def assert_can_submit_job(
    job: AgentJob,
    *,
    token_row: AgentToken | None,
    agent_kind: str,
) -> None:
    """Verify job status and claim ownership before allowing submission."""
    if job.status in ("completed", "cancelled"):
        raise HTTPException(409, f"任务状态为 {job.status}，不可提交")
    if job.status == "claimed":
        if job.claimed_by_token_id is not None:
            if token_row is None or token_row.id != job.claimed_by_token_id:
                raise HTTPException(409, "该任务已由其他 Agent 认领，禁止越权提交")
        elif token_row is not None:
            raise HTTPException(409, "该任务已由其他会话认领，禁止越权提交")


def resolve_authorized_job_image(
    db: Session,
    job_id: int,
    image_index: int,
    *,
    tenant: Tenant,
    member: TenantMembership,
    token_row: AgentToken | None,
) -> tuple[Path, str, int]:
    """Resolve one upload image strictly owned by an authorized grade_submission or step_check job."""
    job = assert_job_access(db, db.get(AgentJob, job_id), tenant, member, token_row, write=False)
    if job.job_type not in ("grade_submission", "step_check"):
        raise HTTPException(422, "仅拍卷批改与步骤核对任务包含图片附件")
    p = job.payload or {}
    candidates: list[str] = []
    if job.job_type == "grade_submission":
        local_list = p.get("local_image_paths") or []
        raw_list = p.get("raw_images") or []
        candidates = [str(x) for x in (local_list if local_list else raw_list) if str(x).strip()]
    else:
        one = str(p.get("local_image_path") or p.get("step_image_url") or "").strip()
        if one:
            candidates = [one]
    if not candidates:
        raise HTTPException(404, "该任务没有可用的图片附件")
    if image_index < 0 or image_index >= len(candidates):
        raise HTTPException(404, f"图片序号越界（共 {len(candidates)} 张）")

    upload_root = get_settings().upload_path.resolve()
    raw_ref = candidates[image_index]
    if raw_ref.startswith("/uploads/"):
        rel = raw_ref.removeprefix("/uploads/").lstrip("/\\")
        if ".." in Path(rel).parts:
            raise HTTPException(403, "非法图片路径")
        target = (upload_root / rel).resolve()
    else:
        target = Path(raw_ref).resolve()
    try:
        target.relative_to(upload_root)
    except ValueError:
        raise HTTPException(403, "禁止访问上传目录之外的文件")
    if not target.is_file():
        raise HTTPException(404, "图片文件不存在或已清理")
    mime = mimetypes.guess_type(target.name)[0] or "image/jpeg"
    return target, mime, len(candidates)


def _resolve_agent_bridge_script(filename: str) -> str:
    """Resolve an absolute path to agent-bridge/<filename> across dev repo and packaged desktop builds."""
    here = Path(__file__).resolve()
    candidates = [
        here.parents[3] / "agent-bridge" / filename,  # repo root: backend/app/services -> root
        here.parents[2] / "agent-bridge" / filename,  # packaged backend sibling
        Path(sys.executable).resolve().parent / "agent-bridge" / filename,
    ]
    for cand in candidates:
        if cand.is_file():
            return str(cand)
    return str(candidates[0])


def _resolve_stable_desktop_bridge_paths(filename: str) -> tuple[str, str]:
    """Prefer upgrade-safe ``Programs/LixiStudy/current/...`` paths on Windows desktop so pruning old builds never breaks Agent configs."""
    import os

    if os.environ.get("LIXI_DESKTOP_MODE") == "1" and sys.platform == "win32":
        prog_override = (os.environ.get("LIXI_PROGRAMS_DIR") or "").strip()
        if prog_override:
            programs_dir = Path(prog_override)
        else:
            local_app = (os.environ.get("LOCALAPPDATA") or "").strip()
            programs_dir = Path(local_app) / "Programs" / "LixiStudy" if local_app else None
        if programs_dir is not None:
            cur_dir = programs_dir / "current"
            cur_py = cur_dir / "runtime" / "python.exe"
            cur_script = cur_dir / "agent-bridge" / filename
            if cur_py.is_file() and cur_script.is_file():
                return str(cur_py), str(cur_script)
    return sys.executable or "python", _resolve_agent_bridge_script(filename)


def build_agent_setup_snippets(base_url: str, token_placeholder: str = "<你的_LIXI_AGENT_TOKEN>") -> dict[str, Any]:
    """Generate ready-to-paste config snippets with stable upgrade-safe interpreter & script paths."""
    import os

    clean_base = (base_url or "http://127.0.0.1:8000").rstrip("/")
    stdio_base = "auto" if os.environ.get("LIXI_DESKTOP_MODE") == "1" else clean_base
    py_cmd, mcp_path = _resolve_stable_desktop_bridge_paths("mcp_server.py")
    _, cli_path = _resolve_stable_desktop_bridge_paths("cli.py")
    _, worker_path = _resolve_stable_desktop_bridge_paths("worker.py")
    return {
        "antigravity": {
            "title": "Antigravity 插件 / MCP 配置",
            "format": "json",
            "snippet": json.dumps(
                {
                    "mcpServers": {
                        "lixi-studio": {
                            "command": py_cmd,
                            "args": [mcp_path],
                            "env": {
                                "LIXI_API_URL": stdio_base,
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
                f'command = {json.dumps(py_cmd)}\n'
                f'args = [{json.dumps(mcp_path)}]\n\n'
                '[mcp_servers.lixi_studio.env]\n'
                f'LIXI_API_URL = "{stdio_base}"\n'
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
                            "command": py_cmd,
                            "args": [mcp_path],
                            "env": {
                                "LIXI_API_URL": stdio_base,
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
            "title": "DeepSeek Harness（Tools Schema + CLI / 常驻自动接单 Worker）",
            "format": "json",
            "snippet": json.dumps(
                {
                    "tools_schema_url": f"{clean_base}/api/v1/agent-bridge/tools-schema",
                    "mcp_http_url": f"{clean_base}/mcp",
                    "cli_example": f'"{py_cmd}" "{cli_path}" --url {stdio_base} --token {token_placeholder} jobs',
                    "worker_example": f'"{py_cmd}" "{worker_path}" --url {stdio_base} --token {token_placeholder} --runner codex',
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
                            "command": py_cmd,
                            "args": [mcp_path],
                            "env": {
                                "LIXI_API_URL": stdio_base,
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


def build_agent_prompt_for_job(job: AgentJob, *, mode: str = "mcp") -> str:
    """Render a versioned, prompt-injection-safe instruction string from sanitized payload (zero host paths)."""
    from app.services.prompts import build_agent_job_instruction

    safe_payload = _sanitize_job_payload_for_external(job.payload or {}, job.job_type)
    return build_agent_job_instruction(
        job_id=int(job.id or 0),
        job_type=job.job_type,
        subject=job.subject,
        resource_id=job.resource_id,
        slot_index=job.slot_index,
        payload=safe_payload,
        mode=mode,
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


def _strip_numeric_unit(raw: Any) -> str:
    s = str(raw or "").strip()
    m = re.match(
        r"^\s*([+-]?\d+(?:\.\d+)?(?:/\d+)?(?:e[+-]?\d+)?)\s*(?:\\,|\s)*(?:[a-zA-Z°℃%Ωμ/^\-0-9\\text{}]+)?\s*$",
        s,
    )
    return m.group(1) if m else s


def _is_nontrivial_verify_expr(expr: str, answer_str: str) -> bool:
    """Require verify_expr to encode an independent calculation or symbolic expression, not a bare number copy."""
    s = (expr or "").strip()
    if not s:
        return False
    # Reject bare numeric constants such as "4", "-3.5", "(6)"
    unwrapped = s.strip("() \t")
    if re.fullmatch(r"[+-]?\s*\d+(?:\.\d+)?(?:e[+-]?\d+)?", unwrapped, flags=re.IGNORECASE):
        return False
    # Reject exact string duplicate of answer unless it actually contains arithmetic/function operations
    has_op = bool(re.search(r"(?:\*\*|[+\-*/^]|sqrt|sin|cos|tan|log|ln|pi|exp|abs|frac)", unwrapped, flags=re.IGNORECASE))
    if not has_op:
        return False
    # For pure fractions like "3/2", reject if identical to answer_str without further computation
    if re.fullmatch(r"[+-]?\d+/\d+", unwrapped) and unwrapped == (answer_str or "").strip():
        return False
    return True


def verify_and_apply_variant_job(
    db: Session,
    job: AgentJob,
    result_data: dict[str, Any],
    *,
    tenant: Tenant,
    member: TenantMembership,
    agent_kind: str,
    token_row: AgentToken | None = None,
) -> dict[str, Any]:
    """Deterministically verify an Agent-authored variant with independent SymPy sandbox + distinct options +
    family dedup + slot contract before atomically committing it in a single transaction."""
    from app.services.paper_documents import _commit_with_revision, summary
    from app.services.ai_variant import verify_variant_sandbox

    if job.job_type != "ai_variant":
        raise HTTPException(422, "任务类型不是变式出题")
    assert_can_submit_job(job, token_row=token_row, agent_kind=agent_kind)

    def _reject(msg: str):
        job.validation_error = msg
        job.updated_at = utcnow()
        db.commit()
        raise HTTPException(422, msg)

    verify_expr = str(result_data.get("verify_expr") or "").strip()
    allow_unverified_preview = bool(result_data.get("allow_unverified_preview"))

    def _run_independent_check(
        *,
        subject: str,
        stem: str,
        answer_str: str,
        unit: str,
        chem_eq: str,
    ) -> tuple[bool, list[str]]:
        if not verify_expr:
            if allow_unverified_preview:
                return False, ["Agent 创作", "未提供独立 verify_expr（待教师人工审校）"]
            _reject(
                "缺少可独立求值的验算算式 verify_expr（如 2*3），无法自动标记为已验算并写入试卷；"
                "请补充 verify_expr，或传 allow_unverified_preview=true 仅保存为待教师审校候选"
            )
        if not _is_nontrivial_verify_expr(verify_expr, answer_str):
            _reject("verify_expr 不能仅重复答案常量，请提供独立计算的数学表达式（例如 2*3）")
        ok, err_msg, v_log = verify_variant_sandbox(
            subject,
            {
                "stem": stem,
                "answer": answer_str,
                "verify_expr": verify_expr,
                "unit": unit,
                "chemical_equation": chem_eq,
            },
            choice=False,
        )
        if not ok:
            _reject(f"独立 SymPy 沙箱验算不通过：{err_msg}")
        return True, ["Agent 创作", *list(v_log.get("checks") or ["sympy_verified"])]

    # Standalone Knowledge-Library single-node variant (resource_kind == "node")
    if job.resource_kind == "node":
        node = db.get(KnowledgeNode, job.resource_id)
        if not node:
            raise HTTPException(404, "目标知识点不存在")
        check_subject(db, member, node.subject)
        p = job.payload or {}
        stem = str(result_data.get("stem") or "").strip()
        solution = str(result_data.get("solution") or "").strip()
        if len(stem) < 10:
            _reject("变式题干过短，请补充完整题目条件")
        if len(solution) < 6:
            _reject("变式缺少完整解析，请补充解题依据与步骤")
        is_choice = bool(p.get("choice")) or bool(result_data.get("choices"))
        choices_in = [str(c).strip() for c in (result_data.get("choices") or []) if str(c).strip()]
        key_raw = str(result_data.get("key") if result_data.get("key") is not None else result_data.get("answer") or "").strip()
        unit = str(result_data.get("unit") or "").strip()
        chem_eq = str(result_data.get("chemical_equation") or "").strip()
        if is_choice:
            if len(choices_in) != 4 or len({choice_identity(c) for c in choices_in}) != 4:
                _reject("选择题必须提供 4 个互异选项")
            key_norm = "".join(sorted(set(key_raw.upper())))
            if key_norm not in ("A", "B", "C", "D"):
                matched_idx = next((i for i, c in enumerate(choices_in) if choice_identity(c) == choice_identity(key_raw)), -1)
                if matched_idx < 0:
                    _reject("单选题答案必须为 A/B/C/D 或与某一选项一致")
                key_norm = "ABCD"[matched_idx]
            chosen_opt = choices_in["ABCD".index(key_norm)]
            ans_val = result_data.get("answer_value")
            if ans_val is not None and not _choice_matches_answer(chosen_opt, ans_val):
                _reject(f"验算不通过：选项 {key_norm} 与声明答案 {ans_val} 不等价")
            sandbox_ans = str(ans_val).strip() if ans_val is not None else _strip_numeric_unit(chosen_opt)
            final_key = key_norm
        else:
            if not key_raw:
                _reject("填空/计算题必须提供明确参考答案")
            sandbox_ans = key_raw
            final_key = key_raw
        verified_ok, checks = _run_independent_check(
            subject=node.subject,
            stem=stem,
            answer_str=sandbox_ans,
            unit=unit,
            chem_eq=chem_eq,
        )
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
            "verify_expr": verify_expr,
            "arithmetic_verified": verified_ok,
            "verified": False,
            "teacher_approved": False,
            "needs_teacher_review": True,
            "verification_status": "arithmetic_only" if verified_ok else "unverified",
            "sandbox_checks": checks,
            "provider": f"agent:{agent_kind}",
        }
        job.status = "completed"
        job.claimed_by_agent = agent_kind
        job.validation_error = ""
        job.result = {
            "variant": variant_obj,
            "arithmetic_verified": verified_ok,
            "verified": False,
            "teacher_approved": False,
            "needs_teacher_review": True,
            "verify_expr": verify_expr,
        }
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

    cur_rev = int(getattr(doc, "revision", 1) or 1)
    idx = check_variant_target(job, doc)
    items = list(doc.items or [])
    old = dict(items[idx])

    # Guard composite multi-part slots against stale sub_questions mismatch
    if old.get("sub_questions"):
        submitted_subs = result_data.get("sub_questions")
        if not isinstance(submitted_subs, list) or len(submitted_subs) != len(old.get("sub_questions") or []):
            _reject("多问解答题不可仅替换总题干而遗留旧小问，请完整提交数量一致的 sub_questions 或使用换题候选")

    stem = str(result_data.get("stem") or "").strip()
    solution = str(result_data.get("solution") or "").strip()
    if len(stem) < 10:
        _reject("变式题干过短，请补充完整题目条件")
    if len(solution) < 6:
        _reject("变式缺少完整解析，请补充解题依据与步骤")

    is_choice = bool(old.get("choices"))
    qk = str(old.get("question_kind") or ("single_choice" if is_choice else "blank"))
    choices_in = [str(c).strip() for c in (result_data.get("choices") or []) if str(c).strip()]
    key_raw = str(result_data.get("key") if result_data.get("key") is not None else result_data.get("answer") or "").strip()
    unit = str(result_data.get("unit") if result_data.get("unit") is not None else old.get("unit") or "").strip()
    chem_eq = str(result_data.get("chemical_equation") or "").strip()

    if is_choice:
        if len(choices_in) != 4:
            _reject("选择题必须提供 4 个完整选项")
        if len({choice_identity(c) for c in choices_in}) != 4:
            _reject("选择题 4 个选项存在重复或等价项，请重新设计干扰项")
        key_norm = "".join(sorted(set(key_raw.upper())))
        if qk == "multi_choice":
            if not (2 <= len(key_norm) <= 3 and all(c in "ABCD" for c in key_norm)):
                _reject("多选题答案必须为 2~3 个 A-D 字母组合")
            sandbox_ans = str(result_data.get("answer_value") or "").strip()
        else:
            if key_norm not in ("A", "B", "C", "D"):
                matched_idx = next((i for i, c in enumerate(choices_in) if choice_identity(c) == choice_identity(key_raw)), -1)
                if matched_idx < 0:
                    _reject("单选题答案必须为 A/B/C/D 或与某一选项完全一致")
                key_norm = "ABCD"[matched_idx]
            chosen_opt = choices_in["ABCD".index(key_norm)]
            ans_val = result_data.get("answer_value")
            if ans_val is not None and not _choice_matches_answer(chosen_opt, ans_val):
                _reject(f"验算不通过：选项 {key_norm}（{chosen_opt}）与声明答案 {ans_val} 不等价")
            sandbox_ans = str(ans_val).strip() if ans_val is not None else _strip_numeric_unit(chosen_opt)
        final_key = key_norm
    else:
        if not key_raw and not result_data.get("sub_questions"):
            _reject("填空/计算题必须提供明确参考答案")
        sandbox_ans = key_raw
        final_key = key_raw

    # Non-duplicate family check across the entire live paper (including original item)
    live_families = {stem_family(str(it.get("stem") or "")) for it in items if it.get("stem")}
    if stem_family(stem) in live_families:
        _reject("提交的变式与当前试卷已有题目属于同一问法模板（仅改数字），请设计新的情境或推理方式")

    # Independent arithmetic/sandbox check (proves arithmetic consistency ONLY — NOT physical/math modeling truth!)
    if qk == "multi_choice" and not verify_expr:
        if not allow_unverified_preview:
            _reject("多选题未提供可独立校验表达式 verify_expr，请传 allow_unverified_preview=true 保存为待教师审校候选")
        arithmetic_ok, checks = False, ["Agent 创作", "多选题待教师人工审校"]
    elif old.get("sub_questions"):
        arithmetic_ok, checks = False, ["Agent 创作", "多问解答题待教师人工审校"]
        if not allow_unverified_preview:
            _reject("多问解答题需教师人工审校后应用，请传 allow_unverified_preview=true 保存审校候选")
    else:
        arithmetic_ok, checks = _run_independent_check(
            subject=doc.exam.subject,
            stem=stem,
            answer_str=sandbox_ans,
            unit=unit,
            chem_eq=chem_eq,
        )

    new_item = dict(old)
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
        verify_expr=verify_expr,
        arithmetic_verified=arithmetic_ok,
        verified=False,
        teacher_approved=False,
        needs_teacher_review=True,
        verification_status="arithmetic_only" if arithmetic_ok else "unverified",
        sandbox_checks=checks,
        provider=f"agent:{agent_kind}",
        context_carrier=str(result_data.get("context_carrier") or old.get("context_carrier") or ""),
    )
    if result_data.get("sub_questions"):
        new_item["sub_questions"] = result_data["sub_questions"]
    if result_data.get("rubric"):
        new_item["rubric"] = result_data["rubric"]
    new_item["slot_id"] = old.get("slot_id") or f"s{idx + 1}"
    new_item["family_id"] = family_id_of(new_item)

    # CRITICAL TEACHING SAFETY GATE:
    # Free-form Agent variants NEVER silently overwrite live papers/drafts or mark themselves
    # teacher-approved (``verified=True`` / ``needs_teacher_review=False``). SymPy only proves
    # that ``verify_expr`` evaluates to ``answer``, NOT that the model's formula matches the stem.
    # Store as a validated candidate for explicit teacher approval via /jobs/{id}/approve.
    job.status = "completed"
    job.claimed_by_agent = agent_kind
    job.validation_error = ""
    job.result = {
        "applied_directly": False,
        "arithmetic_verified": arithmetic_ok,
        "verified": False,
        "teacher_approved": False,
        "needs_teacher_review": True,
        "verification_status": "arithmetic_only" if arithmetic_ok else "unverified",
        "verify_expr": verify_expr,
        "base_revision": cur_rev,
        "candidate_item": new_item,
        "family_id": new_item["family_id"],
        "sandbox_checks": checks,
        "item_preview": {
            "stem": stem,
            "choices": new_item["choices"],
            "key": final_key,
            "solution": solution,
            "verify_expr": verify_expr,
        },
        "review_notice": (
            "算式求值自洽，但尚未核对题干建模关系；请教师审阅题干、算式与答案后点击「核准并应用」写入试卷。"
            if arithmetic_ok
            else "未通过独立算式校验，请教师人工审校题干、解法与答案后再决定是否应用。"
        ),
    }
    job.completed_at = utcnow()
    db.commit()
    db.refresh(job)
    notify_agent_jobs_changed(tenant.id)
    return {
        "job": serialize_job(job),
        "paper": summary(doc, "teacher"),
        "candidate_item": new_item,
    }


def stage_direct_variant(db: Session, paper: Paper, actor_id: int, index: int, candidate: dict) -> dict:
    """Keep the published question intact until a teacher reviews the proposed replacement."""
    from app.services.paper_documents import summary

    old = paper.items[index]
    slot = old.get("slot_id") or f"s{index + 1}"
    revision = int(paper.revision or 1)
    item = dict(candidate, slot_id=slot, verified=False, teacher_approved=False, needs_teacher_review=True)
    item["family_id"] = family_id_of(item)
    job = AgentJob(
        tenant_id=paper.exam.tenant_id, created_by=actor_id, subject=paper.exam.subject,
        job_type="ai_variant", target_agent="direct_api", status="completed", completed_at=utcnow(),
        resource_kind="paper", resource_id=paper.id, slot_index=index, expected_revision=revision,
        payload={"paper_title": paper.exam.title, "slot_id": slot, "slot_snapshot": slot_snapshot(old),
                 "slot_index": index, "node_code": old.get("code"), "original_stem": old.get("stem")},
        result={"candidate_item": item, "applied_directly": False, "base_revision": revision,
                "verified": False, "teacher_approved": False, "needs_teacher_review": True,
                "arithmetic_verified": bool(item.get("arithmetic_verified")),
                "verify_expr": item.get("verify_expr"), "verification_status": "arithmetic_only"},
    )
    db.add(job)
    db.commit()
    return {**summary(paper, "teacher"), "pending_variant_id": job.id}


def approve_and_apply_variant_job(
    db: Session,
    job: AgentJob,
    *,
    tenant: Tenant,
    member: TenantMembership,
    expected_revision: int | None = None,
) -> dict[str, Any]:
    """Explicit teacher-only approval gate: review an Agent variant candidate and atomically apply it."""
    from app.services.paper_documents import _commit_with_revision, summary
    from app.services.audit import record_audit

    if job.job_type != "ai_variant":
        raise HTTPException(422, "仅变式出题任务支持核准入卷")
    if job.status != "completed" or not isinstance(job.result, dict):
        raise HTTPException(409, "该任务尚未提交可核准的候选题目")
    if job.result.get("applied_directly") and job.result.get("teacher_approved"):
        raise HTTPException(409, "该候选题目已经核准并应用到试卷")

    cand = job.result.get("candidate_item")
    if not isinstance(cand, dict) or not cand.get("stem"):
        raise HTTPException(422, "任务结果中缺少可应用的候选题目")

    doc: Paper | PaperDraft | None = None
    if job.resource_kind == "draft":
        doc = db.get(PaperDraft, job.resource_id)
        if not doc or doc.exam.tenant_id != tenant.id or doc.exam.created_by != member.user_id:
            raise HTTPException(404, "目标试卷草稿不存在或无权修改")
    elif job.resource_kind == "paper":
        doc = db.get(Paper, job.resource_id)
        if not doc or doc.exam.tenant_id != tenant.id:
            raise HTTPException(404, "目标试卷不存在或无权修改")
        if db.query(Student.id).filter(Student.id == doc.student_id, allowed(db, member, doc.exam.subject)).first() is None:
            raise HTTPException(403, "无权修改该学生的试卷")
        if doc.submission_id:
            raise HTTPException(409, "目标练习已提交，禁止修改")
    else:
        raise HTTPException(422, "该任务未绑定具体草稿或试卷，无法直接入卷")

    items = list(doc.items or [])
    idx = check_variant_target(job, doc)
    if cand.get("slot_id") != (items[idx].get("slot_id") or f"s{idx + 1}"):
        raise HTTPException(409, "候选与题位不匹配，请重新发起变式")

    other_fams = {
        stem_family(str(it.get("stem") or ""))
        for i, it in enumerate(items)
        if i != idx and it.get("stem")
    }
    if stem_family(str(cand.get("stem") or "")) in other_fams:
        raise HTTPException(409, "本卷其他题位已包含相同问法，无法应用该候选")

    approved_item = dict(cand)
    approved_item["slot_id"] = items[idx].get("slot_id") or approved_item.get("slot_id") or f"s{idx + 1}"
    approved_item["verified"] = True
    approved_item["teacher_approved"] = True
    approved_item["needs_teacher_review"] = False
    approved_item["verification_status"] = "teacher_approved"
    approved_item["approved_by"] = member.user_id
    approved_item["approved_at"] = utcnow().isoformat()

    cur_rev = int(getattr(doc, "revision", 1) or 1)
    if expected_revision is not None and expected_revision != cur_rev:
        raise HTTPException(409, "核准页面已过期，请刷新试卷")
    items[idx] = approved_item
    _commit_with_revision(db, doc, items, cur_rev, commit=False)

    new_result = dict(job.result)
    new_result.update(
        {
            "applied_directly": True,
            "verified": True,
            "teacher_approved": True,
            "needs_teacher_review": False,
            "verification_status": "teacher_approved",
            "approved_by": member.user_id,
            "approved_at": approved_item["approved_at"],
            "applied_revision": int(getattr(doc, "revision", 1) or 1),
            "manifest_version": getattr(doc, "manifest_version", None),
            "candidate_item": approved_item,
        }
    )
    job.result = new_result
    job.updated_at = utcnow()
    record_audit(
        db,
        tenant.id,
        member.user_id,
        "agent_variant.teacher_approve",
        job.resource_kind,
        job.resource_id or 0,
        {
            "job_id": job.id,
            "slot_index": idx,
            "arithmetic_verified": bool(new_result.get("arithmetic_verified")),
            "verify_expr": str(new_result.get("verify_expr") or ""),
            "applied_revision": new_result["applied_revision"],
        },
    )
    db.commit()
    db.refresh(doc)
    db.refresh(job)
    notify_agent_jobs_changed(tenant.id)
    return {
        "job": serialize_job(job),
        "paper": summary(doc, "teacher"),
    }


def _check_submission_safe_for_agent_grading(db: Session, sub: ExamSubmission) -> None:
    """Block destructive Agent grading on confirmed, teacher-verified, or appealed submissions."""
    if sub.status == "withdrawn":
        raise HTTPException(409, "该答卷已撤回")
    if sub.status == "confirmed":
        raise HTTPException(409, "该试卷成绩已由教师确认，禁止 Agent 覆盖或回退为待复核")
    verified_exists = (
        db.query(QuestionRecord.id)
        .filter(QuestionRecord.submission_id == sub.id, QuestionRecord.teacher_verified.is_(True))
        .first()
        is not None
    )
    if verified_exists:
        raise HTTPException(409, "该试卷包含教师已复核题目，禁止 Agent 覆盖")
    open_appeal_exists = (
        db.query(Appeal.id)
        .join(QuestionRecord, QuestionRecord.id == Appeal.question_id)
        .filter(QuestionRecord.submission_id == sub.id, Appeal.resolved.is_(False))
        .first()
        is not None
    )
    if open_appeal_exists:
        raise HTTPException(409, "该试卷存在未处理申诉，禁止 Agent 覆盖")


def verify_and_apply_grading_job(
    db: Session,
    job: AgentJob,
    result_data: dict[str, Any],
    *,
    tenant: Tenant,
    member: TenantMembership,
    agent_kind: str,
    token_row: AgentToken | None = None,
) -> dict[str, Any]:
    """Validate Agent-graded questions and write them strictly as ``review_needed`` (never overwriting confirmed/verified/appealed records)."""
    if job.job_type != "grade_submission":
        raise HTTPException(422, "任务类型不是拍卷批改")
    assert_can_submit_job(job, token_row=token_row, agent_kind=agent_kind)

    sub = db.get(ExamSubmission, job.resource_id)
    if not sub or sub.tenant_id != tenant.id:
        raise HTTPException(404, "目标试卷提交记录不存在或无权操作")
    exam = db.get(Exam, sub.exam_id)
    if not exam or exam.tenant_id != tenant.id:
        raise HTTPException(404, "目标考试记录不存在")
    check_subject(db, member, exam.subject)
    if db.query(Student.id).filter(Student.id == sub.student_id, allowed(db, member, exam.subject)).first() is None:
        raise HTTPException(403, "无权操作该学生的试卷提交记录")
    _check_submission_safe_for_agent_grading(db, sub)
    from app.api.common import lock_submission
    lock_submission(db, sub)

    raw_qs = result_data.get("questions") or []
    if not isinstance(raw_qs, list) or not raw_qs:
        raise HTTPException(422, "请至少提交 1 道识别并评分的题目")

    valid_nodes = {
        n.id: n
        for n in db.query(KnowledgeNode).filter_by(stage=exam.stage, subject=exam.subject).all()
    }
    valid_codes = {n.code: n.id for n in valid_nodes.values()}

    def _reject(msg: str) -> None:
        from app.services.runtime_logs import redact_sensitive_text

        job.validation_error = redact_sensitive_text(msg)[:400]
        job.updated_at = utcnow()
        db.commit()
        notify_agent_jobs_changed(tenant.id)
        raise HTTPException(422, msg)

    # Validate all submitted questions upfront before touching DB
    seen_qnos: set[str] = set()
    parsed_items: list[dict[str, Any]] = []
    total_obt = 0.0
    total_max = 0.0
    total_uploaded_pages = len(sub.raw_images or [])
    max_allowed_page = total_uploaded_pages if total_uploaded_pages > 0 else 20
    for i, rq in enumerate(raw_qs, 1):
        if not isinstance(rq, dict):
            _reject(f"第 {i} 题格式无效")
        qno = str(rq.get("question_no") or i).strip()
        if not qno or qno in seen_qnos:
            _reject(f"题号 {qno!r} 为空或重复")
        seen_qnos.add(qno)
        raw_max = rq.get("max_score")
        if raw_max is None:
            _reject(f"第 {i} 题（题号 {qno}）缺少满分 max_score")
        raw_obt = rq.get("obtained_score")
        if raw_obt is None:
            _reject(f"第 {i} 题（题号 {qno}）缺少实得分 obtained_score")
        try:
            max_sc = float(raw_max)
            obt_sc = float(raw_obt)
        except (TypeError, ValueError):
            _reject(f"第 {i} 题（题号 {qno}）分值不是有效数字")
        import math as _math
        if (not _math.isfinite(max_sc)) or (not _math.isfinite(obt_sc)) or max_sc <= 0 or obt_sc < 0 or obt_sc > max_sc + 1e-6:
            _reject(f"第 {i} 题（题号 {qno}）分值不合法（得分 {obt_sc} / 满分 {max_sc}）")
        if rq.get("is_correct") is not None:
            declared_ok = bool(rq["is_correct"])
            if declared_ok and obt_sc < max_sc - 1e-6:
                _reject(
                    f"第 {i} 题（题号 {qno}）得分 {obt_sc}/{max_sc} 未达满分，不可同时标记 is_correct=true",
                )
            if (not declared_ok) and obt_sc >= max_sc - 1e-6:
                _reject(
                    f"第 {i} 题（题号 {qno}）已得满分 {obt_sc}/{max_sc}，不可同时标记 is_correct=false",
                )
            is_ok = declared_ok
        else:
            is_ok = obt_sc >= max_sc - 1e-6

        raw_conf = rq.get("confidence")
        if raw_conf is None:
            clean_conf = 0.85
        else:
            try:
                clean_conf = float(raw_conf)
            except (TypeError, ValueError):
                _reject(f"第 {i} 题（题号 {qno}）置信度不是有效数字：{raw_conf!r}")
            if (not _math.isfinite(clean_conf)) or not (0.0 <= clean_conf <= 1.0):
                _reject(f"第 {i} 题（题号 {qno}）置信度 {clean_conf} 超出合法范围（0~1）")

        raw_nids = rq.get("knowledge_node_ids") or []
        raw_codes = rq.get("knowledge_codes") or []
        if not isinstance(raw_nids, list) or not isinstance(raw_codes, list):
            _reject(f"第 {i} 题（题号 {qno}）知识点字段必须为列表")
        linked_ids: list[int] = []
        invalid_refs: list[str] = []
        for nid in raw_nids:
            if isinstance(nid, int) and nid in valid_nodes:
                if nid not in linked_ids:
                    linked_ids.append(nid)
            else:
                invalid_refs.append(f"node_id={nid}")
        for code in raw_codes:
            c_str = str(code).strip()
            nid = valid_codes.get(c_str)
            if nid:
                if nid not in linked_ids:
                    linked_ids.append(nid)
            elif c_str:
                invalid_refs.append(c_str)
        if invalid_refs:
            _reject(
                f"第 {i} 题（题号 {qno}）包含不属于当前试卷学段/学科（{exam.stage}/{exam.subject}）的知识点：{', '.join(invalid_refs[:6])}",
            )
        # Preserve Agent-submitted step rubric, bounding box, page, and red_score so the teacher review desk
        # and grading_audit Fold-1 (red_score vs rubric sum) operate identically to direct VLM grading.
        raw_rubric = rq.get("rubric") if isinstance(rq.get("rubric"), list) else rq.get("rubric_hits")
        clean_rubric: list[dict[str, Any]] = []
        if isinstance(raw_rubric, list):
            for step in raw_rubric[:12]:
                if not isinstance(step, dict):
                    continue
                st_name = str(step.get("name") or "").strip()
                st_status = str(step.get("status") or "pending").strip()
                if not st_name or st_status not in ("hit", "partial", "miss", "pending"):
                    continue
                try:
                    st_pts = round(float(step.get("points") or 0.0), 2)
                except (TypeError, ValueError):
                    continue
                if st_pts <= 0 or st_pts > max_sc + 1e-6:
                    continue
                st_ratio = {"hit": 1.0, "partial": 0.5, "miss": 0.0}.get(st_status, 0.0)
                clean_rubric.append(
                    {
                        "name": st_name[:120],
                        "points": st_pts,
                        "status": st_status,
                        "score": round(st_pts * st_ratio, 2),
                        "evidence": str(step.get("evidence") or "").strip()[:300],
                    }
                )
        raw_box = rq.get("box")
        clean_box: list[int] | None = None
        if isinstance(raw_box, list) and len(raw_box) == 4:
            try:
                bx = [max(0, min(1000, int(round(float(v))))) for v in raw_box]
                if bx[2] > bx[0] and bx[3] > bx[1]:
                    clean_box = bx
            except (TypeError, ValueError):
                clean_box = None
        raw_page = rq.get("page")
        clean_page: int | None = None
        if raw_page is not None:
            try:
                pg = int(raw_page)
            except (TypeError, ValueError):
                _reject(f"第 {i} 题（题号 {qno}）页码格式无效：{raw_page!r}")
            if not (1 <= pg <= max_allowed_page):
                _reject(
                    f"第 {i} 题（题号 {qno}）页码 {pg} 超出原卷页数范围（1~{max_allowed_page} 页）",
                )
            clean_page = pg
        raw_red = rq.get("red_score")
        clean_red: float | None = None
        if raw_red is not None:
            try:
                rv = round(float(raw_red), 2)
            except (TypeError, ValueError):
                _reject(f"第 {i} 题（题号 {qno}）红笔分格式无效：{raw_red!r}")
            if (not _math.isfinite(rv)) or not (0 <= rv <= max_sc + 1e-6):
                _reject(f"第 {i} 题（题号 {qno}）红笔分 {rv} 超出满分 {max_sc}")
            clean_red = rv

        parsed_items.append(
            {
                "order_index": int(rq.get("order_index") or i),
                "question_no": qno,
                "question_type": str(rq.get("question_type") or "calculation"),
                "stem_latex": str(rq.get("stem_latex") or rq.get("stem") or f"第 {i} 题").strip(),
                "figure_desc": str(rq.get("figure_desc") or "").strip() or None,
                "student_answer_summary": str(rq.get("student_answer_summary") or rq.get("student_answer") or ""),
                "max_score": round(max_sc, 2),
                "obtained_score": round(obt_sc, 2),
                "is_correct": is_ok,
                "error_type": None if is_ok else (str(rq.get("error_type") or "").strip() or None),
                "ai_analysis": str(rq.get("ai_analysis") or rq.get("analysis") or ""),
                "confidence": round(clean_conf, 4),
                "slot_id": str(rq.get("slot_id") or f"s{i}"),
                "family_id": str(rq.get("family_id") or "").strip() or None,
                "linked_ids": linked_ids,
                "rubric": clean_rubric,
                "box": clean_box,
                "page": clean_page,
                "red_score": clean_red,
            }
        )
        total_obt += obt_sc
        total_max += max_sc

    expected_total = float(exam.total_score or 0)
    if expected_total > 0 and total_max > expected_total + 0.01:
        _reject(f"提交题目满分之和（{round(total_max, 2)}）超过试卷设定总分（{round(expected_total, 2)}）")

    mismatch_warning = ""
    if expected_total > 0 and abs(total_max - expected_total) > 0.01:
        mismatch_warning = f"（注意：Agent 仅识别出 {round(total_max, 2)} 分题目，与原卷总分 {round(expected_total, 2)} 分不一致，已保留原卷总分待核对）"

    existing_count = db.query(QuestionRecord.id).filter(QuestionRecord.submission_id == sub.id).count()
    if existing_count > 0:
        # Never blindly wipe existing QuestionRecords on an already-parsed submission: save as review suggestions!
        job.status = "completed"
        job.claimed_by_agent = agent_kind
        job.validation_error = ""
        job.result = {
            "submission_id": sub.id,
            "status": sub.status,
            "applied_directly": False,
            "question_count": len(parsed_items),
            "suggested_questions": parsed_items,
            "suggested_total_obtained": round(total_obt, 2),
            "suggested_total_max": round(total_max, 2),
            "score_mismatch_warning": mismatch_warning,
            "notice": "原提交已有识别题目，Agent 批改结果已保存为待人工对比建议，未覆盖原记录。",
        }
        job.completed_at = utcnow()
        db.commit()
        return {"job": serialize_job(job), "submission": job.result}

    for item in parsed_items:
        qr = QuestionRecord(
            submission_id=sub.id,
            order_index=item["order_index"],
            question_no=item["question_no"],
            question_type=item["question_type"],
            stem_latex=item["stem_latex"],
            figure_desc=item.get("figure_desc"),
            student_answer_summary=item["student_answer_summary"],
            max_score=item["max_score"],
            obtained_score=item["obtained_score"],
            is_correct=item["is_correct"],
            error_type=item["error_type"],
            ai_analysis=item["ai_analysis"],
            confidence=item["confidence"],
            teacher_verified=False,
            slot_id=item["slot_id"],
            family_id=item["family_id"],
        )
        for nid in item["linked_ids"]:
            qr.knowledge_links.append(QuestionKnowledgeLink(knowledge_node_id=nid))
        db.add(qr)
        db.flush()
        if item["rubric"] or item["box"] or item["page"] is not None or item["red_score"] is not None:
            db.add(
                Evidence(
                    question_id=qr.id,
                    hits=item["rubric"],
                    page=item["page"],
                    box=item["box"],
                    red_score=item["red_score"],
                )
            )

    # CRITICAL: Agent grading ALWAYS lands in review_needed — never auto-confirmed!
    sub.status = "review_needed"
    sub.parser_provider = f"agent:{agent_kind}"
    sub.total_obtained = round(total_obt, 2)
    sub.total_max = round(expected_total if expected_total > 0 else total_max, 2)
    summary_text = str(result_data.get("ai_summary") or "").strip()
    if not summary_text:
        agent_label = AGENT_NAMES.get(agent_kind, agent_kind)
        summary_text = (
            f"外部 Agent（{agent_label}）已完成识图批改"
            f"（共 {len(parsed_items)} 题，初判 {sub.total_obtained:g}/{sub.total_max:g} 分），请教师复核确认。"
        )
    if mismatch_warning:
        summary_text = (summary_text + " " + mismatch_warning).strip()
    sub.ai_summary = summary_text[:2000]

    job.status = "completed"
    job.claimed_by_agent = agent_kind
    job.validation_error = ""
    job.result = {
        "submission_id": sub.id,
        "status": sub.status,
        "applied_directly": True,
        "question_count": len(parsed_items),
        "total_obtained": sub.total_obtained,
        "total_max": sub.total_max,
        "parsed_max": round(total_max, 2),
        "score_mismatch_warning": mismatch_warning,
    }
    job.completed_at = utcnow()
    db.commit()
    notify_agent_jobs_changed(tenant.id)
    return {"job": serialize_job(job), "submission": job.result}


def verify_and_apply_distill_job(
    db: Session,
    job: AgentJob,
    result_data: dict[str, Any],
    *,
    tenant: Tenant,
    member: TenantMembership,
    agent_kind: str,
    token_row: AgentToken | None = None,
) -> dict[str, Any]:
    if job.job_type != "distill_card":
        raise HTTPException(422, "任务类型不是知识提炼")
    if member.role != "owner":
        raise HTTPException(403, "仅空间管理员可提交教材知识卡提炼结果")
    assert_can_submit_job(job, token_row=token_row, agent_kind=agent_kind)
    node = db.get(KnowledgeNode, job.resource_id)
    if not node:
        raise HTTPException(404, "知识点不存在")
    check_subject(db, member, node.subject)

    # Tenant-scoped override ONLY: never mutate the shared global KnowledgeCard baseline!
    card = db.get(TenantKnowledgeCard, (tenant.id, node.id))
    if card is None:
        base = db.get(KnowledgeCard, node.id)
        card = TenantKnowledgeCard(
            tenant_id=tenant.id,
            node_id=node.id,
            textbook_book=base.textbook_book if base else "",
            section_title=base.section_title if base else "",
            exam_frequency=base.exam_frequency if base else 0.75,
        )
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
    job.result = {"node_id": node.id, "code": node.code, "tenant_id": tenant.id, "updated": True}
    job.completed_at = utcnow()
    db.commit()
    notify_agent_jobs_changed(tenant.id)
    return {"job": serialize_job(job), "card": job.result}


def verify_and_apply_review_hints_job(
    db: Session,
    job: AgentJob,
    result_data: dict[str, Any],
    *,
    tenant: Tenant,
    member: TenantMembership,
    agent_kind: str,
    token_row: AgentToken | None = None,
) -> dict[str, Any]:
    """Validate read-only review hints from an Agent (NEVER modifies scores, status, or verification flags)."""
    if job.job_type != "review_hints":
        raise HTTPException(422, "任务类型不是采分点核验建议")
    assert_can_submit_job(job, token_row=token_row, agent_kind=agent_kind)

    sub = db.get(ExamSubmission, job.resource_id)
    if not sub or sub.tenant_id != tenant.id:
        raise HTTPException(404, "提交记录不存在")
    check_subject(db, member, sub.exam.subject)
    if db.query(Student.id).filter(Student.id == sub.student_id, allowed(db, member, sub.exam.subject)).first() is None:
        raise HTTPException(403, "无权访问该学生的提交记录")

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
    notify_agent_jobs_changed(tenant.id)
    return {"job": serialize_job(job), "suggestions": suggestions}


def verify_and_apply_innovate_job(
    db: Session,
    job: AgentJob,
    result_data: dict[str, Any],
    *,
    tenant: Tenant,
    member: TenantMembership,
    agent_kind: str,
    token_row: AgentToken | None = None,
) -> dict[str, Any]:
    """Validate an Agent-synthesized innovative question preview (never auto-saves without teacher confirmation)."""
    from app.services.ai_variant import verify_variant_sandbox

    if job.job_type != "innovate_question":
        raise HTTPException(422, "任务类型不是创新题合成")
    assert_can_submit_job(job, token_row=token_row, agent_kind=agent_kind)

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
            if not _choice_matches_answer(choices["ABCD".index(key_up)], str(ans_val)):
                raise HTTPException(422, "创新题选项与声明答案不等价，请复核计算")

    # Honest verification: mark verified=True ONLY when independent verify_expr passes SymPy sandbox
    verify_expr = str(result_data.get("verify_expr") or "").strip()
    verified_ok = False
    if verify_expr:
        ans_check = str(result_data.get("answer_value") or key_raw).strip()
        if not _is_nontrivial_verify_expr(verify_expr, ans_check):
            raise HTTPException(422, "创新题 verify_expr 不能仅重复答案常量，请提供独立计算表达式")
        ok, err_msg, _ = verify_variant_sandbox(
            node.subject,
            {
                "stem": stem,
                "answer": ans_check,
                "verify_expr": verify_expr,
                "unit": str(result_data.get("unit") or "").strip(),
                "chemical_equation": str(result_data.get("chemical_equation") or "").strip(),
            },
            choice=False,
        )
        if not ok:
            raise HTTPException(422, f"创新题独立 SymPy 验算不通过：{err_msg}")
        verified_ok = True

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
        "verified": verified_ok,
        "needs_teacher_review": True,
        "provider": f"agent:{agent_kind}",
    }
    job.status = "completed"
    job.claimed_by_agent = agent_kind
    job.validation_error = ""
    job.result = {
        "item": item,
        "verified": verified_ok,
        "needs_teacher_review": True,
        "is_fallback": False,
        "node_matched": True,
        "type_matched": True,
        "source_node_code": node.code,
    }
    job.completed_at = utcnow()
    db.commit()
    notify_agent_jobs_changed(tenant.id)
    return {"job": serialize_job(job), **job.result}


def verify_and_apply_step_check_job(
    db: Session,
    job: AgentJob,
    result_data: dict[str, Any],
    *,
    tenant: Tenant,
    member: TenantMembership,
    agent_kind: str,
    token_row: AgentToken | None = None,
) -> dict[str, Any]:
    if job.job_type != "step_check":
        raise HTTPException(422, "任务类型不是步骤核对")
    assert_can_submit_job(job, token_row=token_row, agent_kind=agent_kind)
    raw_hits = result_data.get("hits") or []
    if not isinstance(raw_hits, list) or not raw_hits:
        raise HTTPException(422, "请提供逐条采分点核对结果 hits")

    ratios = {"hit": 1.0, "partial": 0.5, "miss": 0.0}
    rubric = [r for r in ((job.payload or {}).get("rubric") or []) if isinstance(r, dict)]
    if rubric and len(raw_hits) != len(rubric):
        raise HTTPException(
            422,
            f"采分点核对条数（{len(raw_hits)}）与服务端标准采分点数（{len(rubric)}）不一致，请逐条核对完整",
        )

    clean_hits: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    rubric_has_unique_names = bool(rubric) and len({str(r.get("name") or "").strip() for r in rubric}) == len(rubric)
    earned = 0.0
    max_pts = 0.0
    has_pending = False

    for idx_h, h in enumerate(raw_hits):
        if not isinstance(h, dict):
            raise HTTPException(422, f"第 {idx_h + 1} 条采分点格式不合法")
        st = str(h.get("status") or "pending")
        if st not in ("hit", "partial", "miss", "pending"):
            raise HTTPException(422, f"第 {idx_h + 1} 条采分点状态不合法：{st}")
        if rubric:
            expected_name = str(rubric[idx_h].get("name") or f"步骤 {idx_h + 1}").strip()
            submitted_name = str(h.get("name") or "").strip()
            if submitted_name and rubric_has_unique_names and submitted_name != expected_name:
                raise HTTPException(
                    422,
                    f"第 {idx_h + 1} 条采分点名称与服务端标准不一致（收到：{submitted_name[:40]}）",
                )
            if rubric_has_unique_names:
                if expected_name in seen_names:
                    raise HTTPException(422, f"采分点存在重复条目：{expected_name[:40]}")
                seen_names.add(expected_name)
            # ALWAYS take step score & name from server-side rubric, never trust arbitrary client max points
            pts = float(rubric[idx_h].get("points", 2))
            name = expected_name
        else:
            name = str(h.get("name") or f"步骤 {idx_h + 1}").strip()
            if name in seen_names:
                raise HTTPException(422, f"采分点存在重复条目：{name[:40]}")
            seen_names.add(name)
            pts = float(h.get("points") if h.get("points") is not None else 2)
            if pts <= 0 or pts > 100:
                raise HTTPException(422, f"第 {idx_h + 1} 条采分点分值越界")

        max_pts += pts
        if st in ratios:
            earned += pts * ratios[st]
        else:
            has_pending = True
        clean_hits.append(
            {
                "name": name,
                "points": pts,
                "status": st,
                "evidence": str(h.get("evidence") or "Agent 已核对"),
            }
        )

    # Clean up temporary step-check photo once verified
    cleanup_step_check_file(job)

    auto_graded = not has_pending and len(clean_hits) > 0
    job.status = "completed"
    job.claimed_by_agent = agent_kind
    job.validation_error = ""
    job.result = {
        "student_steps_summary": str(result_data.get("student_steps_summary") or "已完成手写解题步骤核对"),
        "earned_score": round(earned, 1) if auto_graded else None,
        "max_score": round(max_pts, 1),
        "hits": clean_hits,
        "coaching_tip": str(result_data.get("coaching_tip") or "对照采分点补全漏写步骤后再复练。"),
        "auto_graded": auto_graded,
        "provider": f"agent:{agent_kind}",
    }
    job.completed_at = utcnow()
    db.commit()
    notify_agent_jobs_changed(tenant.id)
    return {"job": serialize_job(job), "step_check": job.result}


# ============================================================================
# Standard MCP Tool Definitions + OpenAI Function Calling + OpenAPI 3.1 Export
# ============================================================================
WORKBENCH_APP_URI = "ui://lixi/workbench.html"

_DRAFT_EXPORT_LOCK = Lock()
_DRAFT_EXPORT_TICKETS: OrderedDict[str, dict[str, Any]] = OrderedDict()
_DRAFT_EXPORT_TTL_SECONDS = 300
_DRAFT_EXPORT_MAX_TICKETS = 256


def _prune_export_tickets_locked(now: float) -> None:
    expired = [k for k, v in _DRAFT_EXPORT_TICKETS.items() if float(v.get("expires_at", 0)) <= now]
    for k in expired:
        _DRAFT_EXPORT_TICKETS.pop(k, None)
    while len(_DRAFT_EXPORT_TICKETS) > _DRAFT_EXPORT_MAX_TICKETS:
        _DRAFT_EXPORT_TICKETS.popitem(last=False)


def issue_draft_export_ticket(
    db: Session,
    draft: PaperDraft,
    *,
    tenant: Tenant,
    member: TenantMembership,
    token_row: AgentToken | None,
    kind: str = "student",
    layout: str = "a3_double",
    spacing: str = "writing",
    api_base_url: str = "http://127.0.0.1:8000",
) -> dict[str, Any]:
    """Create a short-lived, single-use download ticket for an owned private paper draft."""
    if kind not in ("student", "word", "sheet", "key"):
        raise HTTPException(422, "kind 仅支持 student / word / sheet / key")
    if layout not in ("a3_double", "a4_single", "a4_double"):
        raise HTTPException(422, "layout 仅支持 a3_double / a4_single / a4_double")
    if spacing not in ("writing", "compact"):
        raise HTTPException(422, "spacing 仅支持 writing / compact")
    if (
        not draft
        or not draft.exam
        or draft.exam.tenant_id != tenant.id
        or draft.exam.created_by != member.user_id
        or draft.exam.source_mode != "draft"
    ):
        raise HTTPException(404, "试卷草稿不存在")
    assert_agent_scope(db, member, token_row, subject=draft.exam.subject, write=False)

    ticket_id = "lxexp_" + secrets.token_urlsafe(24)
    now = time.monotonic()
    with _DRAFT_EXPORT_LOCK:
        _prune_export_tickets_locked(now)
        _DRAFT_EXPORT_TICKETS[ticket_id] = {
            "tenant_id": tenant.id,
            "user_id": member.user_id,
            "token_id": token_row.id if token_row else None,
            "draft_id": draft.id,
            "revision": int(draft.revision or 1),
            "subject": draft.exam.subject,
            "kind": kind,
            "layout": layout,
            "spacing": spacing,
            "expires_at": now + _DRAFT_EXPORT_TTL_SECONDS,
        }
    clean_base = (api_base_url or "http://127.0.0.1:8000").rstrip("/")
    return {
        "url": f"{clean_base}/api/v1/agent-bridge/draft-exports/{ticket_id}",
        "draft_id": draft.id,
        "revision": int(draft.revision or 1),
        "kind": kind,
        "layout": layout,
        "spacing": spacing,
        "answers_included": kind == "key",
        "single_use": True,
        "expires_in_seconds": _DRAFT_EXPORT_TTL_SECONDS,
    }


def consume_draft_export_ticket(db: Session, ticket_id: str) -> tuple[bytes, str, str]:
    """Consume a one-time draft export ticket, re-verifying live ownership, subject scope, and revocation."""
    if not ticket_id.startswith("lxexp_"):
        raise HTTPException(404, "导出链接无效或已失效")
    now = time.monotonic()
    with _DRAFT_EXPORT_LOCK:
        _prune_export_tickets_locked(now)
        entry = _DRAFT_EXPORT_TICKETS.pop(ticket_id, None)
    if not entry:
        raise HTTPException(404, "导出链接不存在、已使用或已过期")
    if float(entry["expires_at"]) <= now:
        raise HTTPException(410, "导出链接已过期，请重新生成")

    token_row: AgentToken | None = None
    if entry["token_id"] is not None:
        token_row = db.get(AgentToken, int(entry["token_id"]))
        if not token_row or token_row.revoked or token_row.tenant_id != entry["tenant_id"]:
            raise HTTPException(403, "签发该链接的 Agent 令牌已被吊销")

    member = (
        db.query(TenantMembership)
        .filter(
            TenantMembership.tenant_id == entry["tenant_id"],
            TenantMembership.user_id == entry["user_id"],
            TenantMembership.role.in_(("owner", "teacher")),
        )
        .first()
    )
    if not member:
        raise HTTPException(403, "当前账号已无该教学空间教师权限")

    draft = db.get(PaperDraft, int(entry["draft_id"]))
    if (
        not draft
        or not draft.exam
        or draft.exam.tenant_id != entry["tenant_id"]
        or draft.exam.created_by != entry["user_id"]
        or draft.exam.source_mode != "draft"
    ):
        raise HTTPException(404, "对应试卷草稿不存在或已删除")

    assert_agent_scope(db, member, token_row, subject=draft.exam.subject, write=False)
    if int(draft.revision or 1) != int(entry["revision"]):
        raise HTTPException(409, "草稿版本已更新，请重新生成导出链接")

    kind = str(entry["kind"])
    layout = str(entry["layout"])
    spacing = str(entry.get("spacing") or "writing")
    if kind == "word":
        from app.services import omr

        data = omr.word(draft, "________", show_key=False, layout=layout, spacing=spacing)
        return (
            data,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            f"lixi-draft-{draft.id}-{layout}-{spacing}.docx",
        )
    from app.services import preview_render

    _, data = preview_render.document(draft, "________", kind, layout, spacing=spacing)
    return data, "application/pdf", f"lixi-draft-{draft.id}-{kind}-{layout}-{spacing}.pdf"


def _allowed_subjects_for_scope(
    db: Session, member: TenantMembership, token_row: AgentToken | None
) -> list[str]:
    if member.role == "owner":
        teacher_subjs = list(SUBJECTS)
    else:
        rows = (
            db.query(Assignment.subject)
            .filter_by(teacher_id=member.user_id, tenant_id=member.tenant_id)
            .distinct()
            .all()
        )
        teacher_subjs = [r[0] for r in rows if r[0] in SUBJECTS]
    if token_row is not None and token_row.subjects:
        tok_set = set(token_row.subjects)
        return [s for s in teacher_subjs if s in tok_set]
    return teacher_subjs


MCP_TOOLS_SPEC: list[dict[str, Any]] = [
    {
        "name": "lixi_teacher_scope",
        "title": "查询当前授权教学范围与学生简表",
        "description": "返回当前令牌已授权的教学空间、学科、班级与在读学生简表（含 SID 末四位用于区分同名，不含敏感凭据或路径）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subject": {"type": "string", "enum": ["math", "physics", "chemistry", "biology"]},
                "stage": {"type": "string", "enum": ["junior", "senior"]},
            },
        },
    },
    {
        "name": "lixi_search_catalog_and_bank",
        "title": "检索教材目录、知识卡与题库储备",
        "description": "检索人教版 252 节点目录、精讲知识卡及结构化母题储备；可选检索外部参考题包并明确区分「原创结构化母题」与「待核对外部参考题」。",
        "inputSchema": {
            "type": "object",
            "required": ["subject"],
            "properties": {
                "subject": {"type": "string", "enum": ["math", "physics", "chemistry", "biology"]},
                "stage": {"type": "string", "enum": ["junior", "senior"]},
                "query": {"type": "string", "description": "知识点、章节、关键词或考点编码（如 SP-01、导数）"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20, "default": 10},
                "include_open_bank": {"type": "boolean", "default": False, "description": "是否同时检索外部参考题包（仅作参考，默认不自动入正式卷）"},
            },
        },
    },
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
                "verify_expr": {"type": "string", "description": "必填（自动写入时）：独立计算的纯数学验算表达式，如 28-4*3，不可仅重复答案常量"},
                "allow_unverified_preview": {"type": "boolean", "default": False, "description": "无 verify_expr 时仅保存为待教师审校候选，不自动写入试卷"},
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
                            "figure_desc": {"type": "string"},
                            "student_answer_summary": {"type": "string"},
                            "max_score": {"type": "number", "exclusiveMinimum": 0},
                            "obtained_score": {"type": "number", "minimum": 0},
                            "is_correct": {"type": "boolean", "description": "必须与 obtained_score/max_score 一致"},
                            "error_type": {"type": "string"},
                            "ai_analysis": {"type": "string"},
                            "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                            "page": {"type": "integer", "minimum": 1, "description": "所属原卷页码（1-based，不得超过原卷总页数）"},
                            "box": {
                                "type": "array",
                                "items": {"type": "integer"},
                                "minItems": 4,
                                "maxItems": 4,
                                "description": "归一化坐标框 [x1, y1, x2, y2] (0~1000)",
                            },
                            "red_score": {"type": "number", "minimum": 0, "description": "可选：卷面红笔手写给分"},
                            "rubric": {
                                "type": "array",
                                "description": "分步采分点命中证据列表",
                                "items": {
                                    "type": "object",
                                    "required": ["name", "points", "status"],
                                    "properties": {
                                        "name": {"type": "string"},
                                        "points": {"type": "number"},
                                        "status": {"type": "string", "enum": ["hit", "partial", "miss", "pending"]},
                                        "evidence": {"type": "string"},
                                    },
                                },
                            },
                            "knowledge_codes": {"type": "array", "items": {"type": "string"}, "description": "必须属于当前试卷学段与学科的考点编码"},
                            "knowledge_node_ids": {"type": "array", "items": {"type": "integer"}},
                            "slot_id": {"type": "string"},
                            "family_id": {"type": "string"},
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
                "verify_expr": {"type": "string", "description": "可选：独立数学验算式，通过本地 SymPy 验算后才标记 verified=true"},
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
        "description": "调用理析本地组卷引擎按学段、学科、蓝图、指定薄弱知识点 node_ids 或自定义配比生成私有试卷草稿（100% 离线，零 API Key，不会派发给学生）。",
        "inputSchema": {
            "type": "object",
            "required": ["stage", "subject"],
            "properties": {
                "stage": {"type": "string", "enum": ["junior", "senior"]},
                "subject": {"type": "string", "enum": ["math", "physics", "chemistry", "biology"]},
                "blueprint": {"type": "string"},
                "node_ids": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "description": "可选：指定薄弱知识点 ID 列表（可先由 lixi_weak_points 或 lixi_search_catalog_and_bank 获取）",
                },
                "paper_format": {"type": "string", "enum": ["auto", "all_choice", "all_blank", "all_essay", "exam_mix", "custom_mix"]},
                "count": {"type": "integer", "minimum": 1, "maximum": 30},
                "total": {"type": "integer", "minimum": 1, "maximum": 200},
                "target": {"type": "integer", "minimum": 35, "maximum": 90},
                "choice_count": {"type": "integer", "minimum": 0, "maximum": 30},
                "blank_count": {"type": "integer", "minimum": 0, "maximum": 30},
                "essay_count": {"type": "integer", "minimum": 0, "maximum": 20},
                "use_open_bank": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "lixi_get_draft_detail",
        "title": "查看私有试卷草稿详情",
        "description": "按 draft_id 读取本人已建私有试卷草稿的题位清单、知识点、分值与当前版本号，便于核对或继续换题。",
        "inputSchema": {
            "type": "object",
            "required": ["draft_id"],
            "properties": {
                "draft_id": {"type": "integer"},
                "include_solutions": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "lixi_get_draft_export_url",
        "title": "生成草稿短效一次性导出链接",
        "description": "为本人私有草稿生成 5 分钟内单次有效的本地导出下载链接（默认输出 A3 双栏学生卷 PDF，不含答案与解析；绝不向上下文塞入 Base64 大文件）。",
        "inputSchema": {
            "type": "object",
            "required": ["draft_id"],
            "properties": {
                "draft_id": {"type": "integer"},
                "kind": {"type": "string", "enum": ["student", "word", "sheet", "key"], "default": "student"},
                "layout": {"type": "string", "enum": ["a3_double", "a4_single", "a4_double"], "default": "a3_double"},
                "spacing": {"type": "string", "enum": ["writing", "compact"], "default": "writing"},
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
                "include_open_bank": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "lixi_get_job_image",
        "title": "读取已授权任务的试卷/步骤图片",
        "description": "按任务 ID 和图片序号安全读取已授权的拍卷或步骤核对图片（返回标准 MCP image 内容块与 base64），严禁越权读取其他路径。",
        "inputSchema": {
            "type": "object",
            "required": ["job_id"],
            "properties": {
                "job_id": {"type": "integer"},
                "image_index": {"type": "integer", "minimum": 0, "default": 0},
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
    {
        "name": "lixi_list_drafts",
        "title": "列出本人私有试卷草稿",
        "description": "查询当前教师/令牌名下最近创建的私有试卷草稿清单（不含他人草稿，按授权学科过滤）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subject": {"type": "string", "enum": ["math", "physics", "chemistry", "biology"]},
                "stage": {"type": "string", "enum": ["junior", "senior"]},
                "limit": {"type": "integer", "minimum": 1, "maximum": 30, "default": 15},
            },
        },
    },
    {
        "name": "lixi_list_submissions",
        "title": "查询授权范围内的答卷提交记录",
        "description": "列出当前空间及任教学科内的学生答卷记录，清晰区分待复核、已确认、待 Agent 批改与演示数据；不暴露完整学号或本机文件路径。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subject": {"type": "string", "enum": ["math", "physics", "chemistry", "biology"]},
                "student_id": {"type": "integer"},
                "status": {"type": "string", "enum": ["pending", "parsing", "pending_agent", "review_needed", "confirmed", "cancelled_agent"]},
                "limit": {"type": "integer", "minimum": 1, "maximum": 30, "default": 15},
            },
        },
    },
    {
        "name": "lixi_get_submission_detail",
        "title": "查看单份答卷逐题批改与复核详情",
        "description": "按 submission_id 查看逐题得分、知识点关联、错因分类、采分点命中及未处理申诉状态（只读，不暴露本机原卷路径或完整学号）。",
        "inputSchema": {
            "type": "object",
            "required": ["submission_id"],
            "properties": {
                "submission_id": {"type": "integer"},
            },
        },
    },
    {
        "name": "lixi_grade_preview",
        "title": "无副作用调用理科判断引擎试判答案",
        "description": "直接调用软件内置理科判断引擎（数值/单位/分数/温标/区间/公式/化学方程式/多选/多空/开放函数约束）进行试判，供 Agent 自动化测试或核验，绝不写库。",
        "inputSchema": {
            "type": "object",
            "required": ["item", "student_answer"],
            "properties": {
                "item": {
                    "type": "object",
                    "description": "题目判定结构，如 {\"kind\":\"number\",\"key\":\"3/2\",\"unit\":\"m/s\",\"points\":4} 或 {\"kind\":\"reaction\",\"key\":\"2H2O2=MnO2=2H2O+O2↑\"}",
                },
                "student_answer": {"type": "string", "description": "待试判的学生作答文本"},
                "subject": {"type": "string", "enum": ["math", "physics", "chemistry", "biology"]},
                "max_points": {"type": "number"},
            },
        },
    },
    {
        "name": "lixi_run_self_check",
        "title": "运行非破坏性系统与引擎一键自检",
        "description": "只读检测数据库完整性、252 考点图谱、判断引擎探针、OMR/版面模块、本地题库包、双向桥接状态与近期报错统计，绝不改动任何业务数据。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "include_bank_check": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "lixi_tail_logs",
        "title": "查看脱敏后的实时运行与报错日志",
        "description": "读取当前教学空间近期已自动脱敏的 HTTP 异常、MCP 调用、OMR/批改告警与系统运行日志（严禁跨空间读取，不含任何令牌或 API Key）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "level": {"type": "string", "enum": ["DEBUG", "INFO", "WARNING", "ERROR"], "default": "WARNING"},
                "category": {"type": "string", "description": "可选分类过滤，如 mcp / agent_bridge / grading / omr / paper / auth / system / http"},
                "query": {"type": "string", "description": "可选关键词或 request_id 检索"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 30},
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
            "version": PRODUCT_VERSION,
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
            "/api/v1/agent-bridge/jobs/{job_id}/images/{image_index}": {
                "get": {
                    "operationId": "lixi_get_job_image",
                    "summary": "获取已授权拍卷/步骤核对任务的单张图片附件",
                    "parameters": [
                        {"name": "job_id", "in": "path", "required": True, "schema": {"type": "integer"}},
                        {"name": "image_index", "in": "path", "required": True, "schema": {"type": "integer"}},
                    ],
                    "responses": {"200": {"description": "图片二进制内容"}},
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
    appInfo: {{ name: "lixi-workbench", version: "{PRODUCT_VERSION}" }},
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
        jobs = list_visible_jobs(
            db,
            tenant,
            member,
            token_row,
            statuses=("pending", "claimed"),
            limit=15,
            asc=False,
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
        jtype = str(args["job_type"]) if args.get("job_type") else None
        limit = max(1, min(50, int(args.get("limit") or 10)))
        statuses = None if status_f == "all" else (status_f,)
        rows = list_visible_jobs(
            db,
            tenant,
            member,
            token_row,
            statuses=statuses,
            job_type=jtype,
            limit=limit,
            asc=True,
        )
        out = []
        for j in rows:
            item = serialize_job(j)
            item["prompt"] = build_agent_prompt_for_job(j)
            out.append(item)
        return {
            "content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}],
            "structuredContent": {"jobs": out},
        }

    if name == "lixi_claim_job":
        jid = int(args["job_id"])
        job = claim_agent_job(db, jid, tenant=tenant, member=member, token_row=token_row)
        data = serialize_job(job)
        data["prompt"] = build_agent_prompt_for_job(job)
        return {
            "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}],
            "structuredContent": data,
        }

    if name == "lixi_get_job_image":
        jid = int(args["job_id"])
        img_idx = int(args.get("image_index") or 0)
        path, mime, total = resolve_authorized_job_image(
            db, jid, img_idx, tenant=tenant, member=member, token_row=token_row
        )
        raw = path.read_bytes()
        b64 = base64.b64encode(raw).decode("ascii")
        return {
            "content": [{"type": "image", "data": b64, "mimeType": mime}],
            "structuredContent": {
                "job_id": jid,
                "image_index": img_idx,
                "total_images": total,
                "mime_type": mime,
                "size_bytes": len(raw),
                "data_base64": b64,
            },
        }

    if name == "lixi_submit_variant":
        jid = int(args["job_id"])
        job = assert_job_access(db, db.get(AgentJob, jid), tenant, member, token_row, write=True)
        res = verify_and_apply_variant_job(
            db, job, args, tenant=tenant, member=member, agent_kind=agent_kind, token_row=token_row
        )
        return {
            "content": [{"type": "text", "text": json.dumps(res["job"], ensure_ascii=False)}],
            "structuredContent": res,
        }

    if name == "lixi_submit_grading":
        jid = int(args["job_id"])
        job = assert_job_access(db, db.get(AgentJob, jid), tenant, member, token_row, write=True)
        res = verify_and_apply_grading_job(
            db, job, args, tenant=tenant, member=member, agent_kind=agent_kind, token_row=token_row
        )
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "structuredContent": res,
        }

    if name == "lixi_submit_knowledge_card":
        jid = int(args["job_id"])
        job = assert_job_access(db, db.get(AgentJob, jid), tenant, member, token_row, write=True)
        res = verify_and_apply_distill_job(
            db, job, args, tenant=tenant, member=member, agent_kind=agent_kind, token_row=token_row
        )
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "structuredContent": res,
        }

    if name == "lixi_submit_review_hints":
        jid = int(args["job_id"])
        job = assert_job_access(db, db.get(AgentJob, jid), tenant, member, token_row, write=True)
        res = verify_and_apply_review_hints_job(
            db, job, args, tenant=tenant, member=member, agent_kind=agent_kind, token_row=token_row
        )
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "structuredContent": res,
        }

    if name == "lixi_submit_innovate_question":
        jid = int(args["job_id"])
        job = assert_job_access(db, db.get(AgentJob, jid), tenant, member, token_row, write=True)
        res = verify_and_apply_innovate_job(
            db, job, args, tenant=tenant, member=member, agent_kind=agent_kind, token_row=token_row
        )
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "structuredContent": res,
        }

    if name == "lixi_submit_step_check":
        jid = int(args["job_id"])
        job = assert_job_access(db, db.get(AgentJob, jid), tenant, member, token_row, write=True)
        res = verify_and_apply_step_check_job(
            db, job, args, tenant=tenant, member=member, agent_kind=agent_kind, token_row=token_row
        )
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "structuredContent": res,
        }

    if name == "lixi_weak_points":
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

    if name == "lixi_teacher_scope":
        subj_filter = str(args.get("subject") or "").strip() or None
        stage_filter = str(args.get("stage") or "").strip() or None
        allowed_subjs = _allowed_subjects_for_scope(db, member, token_row)
        if subj_filter:
            assert_agent_scope(db, member, token_row, subject=subj_filter, write=False)
            active_subjs = [subj_filter]
        else:
            active_subjs = allowed_subjs
        cls_rows = (
            db.query(Classroom)
            .filter(Classroom.tenant_id == tenant.id)
            .order_by(Classroom.id.asc())
            .all()
        )
        cls_map = {c.id: c for c in cls_rows}
        enroll_map = {
            e.student_id: e
            for e in db.query(Enrollment)
            .join(Student, Student.id == Enrollment.student_id)
            .filter(Student.tenant_id == tenant.id)
            .all()
        }
        visible_students: dict[int, dict[str, Any]] = {}
        for subj in active_subjs:
            q = db.query(Student).filter(Student.tenant_id == tenant.id, allowed(db, member, subj))
            if stage_filter in ("junior", "senior"):
                q = q.filter(Student.stage == stage_filter)
            for stu in q.order_by(Student.id.asc()).all():
                enr = enroll_map.get(stu.id)
                if enr and enr.status != "active":
                    continue
                row = visible_students.get(stu.id)
                if row is None:
                    cls_obj = cls_map.get(stu.classroom_id) if stu.classroom_id else None
                    sid_val = enr.sid if enr and enr.sid else ""
                    visible_students[stu.id] = {
                        "student_id": stu.id,
                        "name": stu.name,
                        "stage": stu.stage,
                        "grade_label": stu.grade_label,
                        "classroom_id": stu.classroom_id,
                        "classroom_name": cls_obj.name if cls_obj else "",
                        "sid_tail": sid_val[-4:] if len(sid_val) >= 4 else sid_val,
                        "subjects": [subj],
                    }
                elif subj not in row["subjects"]:
                    row["subjects"].append(subj)
        stu_list = list(visible_students.values())
        cls_counts: dict[int, int] = {}
        for s_item in stu_list:
            if s_item["classroom_id"]:
                cls_counts[s_item["classroom_id"]] = cls_counts.get(s_item["classroom_id"], 0) + 1
        out_classes = [
            {
                "classroom_id": c.id,
                "name": c.name,
                "stage": c.stage,
                "grade_label": c.grade_label,
                "student_count": cls_counts.get(c.id, 0),
            }
            for c in cls_rows
            if (not stage_filter or c.stage == stage_filter)
            and (member.role == "owner" or cls_counts.get(c.id, 0) > 0)
        ]
        res = {
            "tenant": {"id": tenant.id, "name": tenant.name},
            "role": member.role,
            "allowed_subjects": allowed_subjs,
            "can_write": bool(token_row.can_write) if token_row is not None else True,
            "classrooms": out_classes,
            "students": stu_list,
        }
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "structuredContent": res,
        }

    if name == "lixi_search_catalog_and_bank":
        from app.services import open_bank
        from app.services.tiered_bank import TIERED_TEMPLATES, available_tiers_for_code
        from app.services.variants import question_bank_templates

        subj = str(args["subject"])
        stage_filter = str(args.get("stage") or "").strip() or None
        query_text = str(args.get("query") or "").strip()
        limit = max(1, min(20, int(args.get("limit") or 10)))
        include_open_bank = bool(args.get("include_open_bank", False))
        assert_agent_scope(db, member, token_row, subject=subj, write=False)

        q = db.query(KnowledgeNode).filter(KnowledgeNode.subject == subj)
        if stage_filter in ("junior", "senior"):
            q = q.filter(KnowledgeNode.stage == stage_filter)
        nodes = q.order_by(KnowledgeNode.stage.asc(), KnowledgeNode.code.asc()).all()
        q_low = query_text.lower()
        if q_low:
            matched_nodes = [
                n for n in nodes
                if q_low in (n.code or "").lower()
                or q_low in (n.name or "").lower()
                or q_low in (n.module or "").lower()
                or q_low in (n.chapter or "").lower()
                or q_low in (n.curriculum_ref or "").lower()
            ]
        else:
            matched_nodes = nodes
        selected_nodes = matched_nodes[:limit]
        node_ids = [n.id for n in selected_nodes]
        base_cards = (
            {c.node_id: c for c in db.query(KnowledgeCard).filter(KnowledgeCard.node_id.in_(node_ids)).all()}
            if node_ids else {}
        )
        tenant_cards = (
            {
                c.node_id: c
                for c in db.query(TenantKnowledgeCard)
                .filter(TenantKnowledgeCard.tenant_id == tenant.id, TenantKnowledgeCard.node_id.in_(node_ids))
                .all()
            }
            if node_ids else {}
        )
        qb_map = question_bank_templates()
        structured_nodes = []
        for n in selected_nodes:
            tc = tenant_cards.get(n.id)
            bc = base_cards.get(n.id)
            raw_concepts = (tc.core_concepts if tc and tc.core_concepts else (bc.core_concepts if bc else [])) or []
            if isinstance(raw_concepts, list):
                card_summary = "；".join(str(x) for x in raw_concepts[:3])[:200]
            else:
                card_summary = str(raw_concepts)[:200]
            book_label = (tc.textbook_book if tc and tc.textbook_book else (bc.textbook_book if bc else "")) or ""
            tmpl_count = len(TIERED_TEMPLATES.get(n.code, ())) + len(qb_map.get(n.code, ()))
            structured_nodes.append(
                {
                    "node_id": n.id,
                    "code": n.code,
                    "stage": n.stage,
                    "subject": n.subject,
                    "book": book_label,
                    "module": n.module,
                    "chapter": n.chapter,
                    "name": n.name,
                    "curriculum_ref": n.curriculum_ref or "",
                    "source_category": "structured_template_catalog",
                    "structured_template_count": tmpl_count,
                    "available_tiers": available_tiers_for_code(n.code),
                    "card_summary": card_summary,
                }
            )

        open_bank_refs: list[dict[str, Any]] = []
        if include_open_bank:
            stages_to_search = [stage_filter] if stage_filter in ("junior", "senior") else ["senior", "junior"]
            per_limit = max(1, min(limit, 10))
            is_code_query = bool(re.fullmatch(r"[JS][MPBC]-\d{2}", query_text.upper()))
            for stg in stages_to_search:
                if len(open_bank_refs) >= limit:
                    break
                found = open_bank.search(
                    subj,
                    stg,
                    q="" if is_code_query else query_text,
                    code=query_text.upper() if is_code_query else "",
                    limit=per_limit,
                )
                for row in found.get("items") or []:
                    open_bank_refs.append(
                        {
                            "external_id": row.get("id") or row.get("external_id") or "",
                            "stage": stg,
                            "subject": subj,
                            "code": row.get("code") or "",
                            "source": row.get("source") or "",
                            "question_kind": row.get("question_kind") or "single_choice",
                            "stem_preview": str(row.get("stem") or "")[:180],
                            "has_solution": bool(row.get("solution")),
                            "source_category": "external_open_bank_reference",
                            "needs_teacher_review": True,
                        }
                    )
                    if len(open_bank_refs) >= limit:
                        break

        res = {
            "subject": subj,
            "stage": stage_filter or "all",
            "query": query_text,
            "structured_nodes": structured_nodes,
            "external_open_bank_references": open_bank_refs,
            "note": "structured_nodes 为本地原创可离线出卷的结构化考点与母题模板；external_open_bank_references 为外部开源参考题包，默认不自动入正式卷，入卷需教师核对。",
        }
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "structuredContent": res,
        }

    if name == "lixi_create_draft":
        from app.schemas.paper_requests import DraftRequest
        from app.services.paper_plan.builder import filter_pool, paper_details, prepare_structure
        from app.services.paper_assembly import build_items
        from app.services.paper_documents import summary

        stage = str(args["stage"])
        subj = str(args["subject"])
        assert_agent_scope(db, member, token_row, subject=subj, write=True)
        raw_node_ids = args.get("node_ids")
        clean_node_ids: list[int] | None = None
        if raw_node_ids:
            clean_node_ids = [int(nid) for nid in raw_node_ids]
            matched = (
                db.query(KnowledgeNode.id)
                .filter(
                    KnowledgeNode.id.in_(clean_node_ids),
                    KnowledgeNode.stage == stage,
                    KnowledgeNode.subject == subj,
                )
                .all()
            )
            found_ids = {r[0] for r in matched}
            missing = [nid for nid in clean_node_ids if nid not in found_ids]
            if missing:
                raise HTTPException(422, f"知识点 {missing} 不属于当前学段与学科（{stage}/{subj}）")
        req_kwargs: dict[str, Any] = {
            "stage": stage,
            "subject": subj,
            "blueprint": args.get("blueprint") or None,
            "node_ids": clean_node_ids,
            "paper_format": args.get("paper_format") or ("exam_mix" if args.get("blueprint") else "all_choice"),
            "count": int(args.get("count") or (max(len(clean_node_ids), 6) if clean_node_ids else 6)),
            "target": int(args.get("target") or 65),
            "use_open_bank": bool(args.get("use_open_bank", False)),
        }
        for opt_k in ("total", "choice_count", "blank_count", "essay_count"):
            if args.get(opt_k) is not None:
                req_kwargs[opt_k] = int(args[opt_k])
        req = DraftRequest(**req_kwargs)
        bp, slots = prepare_structure(req)
        pool, full_cat = filter_pool(db, stage, subj, req)
        title, total = paper_details(req, bp, slots)
        items = build_items(
            db, req, bp, slots, pool, stage, req.target, total, {n.id: 0 for n in pool},
            allow_ai=False, student_ids=[], tenant_id=tenant.id, full_catalog=full_cat,
            created_by=member.user_id,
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
        slot_brief = [
            {
                "index": idx,
                "slot_id": it.get("slot_id"),
                "code": it.get("code"),
                "node_id": it.get("node"),
                "name": it.get("name"),
                "question_kind": it.get("question_kind") or it.get("kind"),
                "tier": it.get("tier"),
                "points": it.get("points"),
            }
            for idx, it in enumerate(res["items"])
        ]
        compact = {
            "draft_id": res["id"],
            "title": res["title"],
            "stage": res["stage"],
            "subject": res["subject"],
            "count": len(res["items"]),
            "total": res["total"],
            "revision": res["revision"],
            "slots": slot_brief,
        }
        return {
            "content": [{"type": "text", "text": json.dumps(compact, ensure_ascii=False)}],
            "structuredContent": res,
        }

    if name == "lixi_get_draft_detail":
        from app.services.paper_documents import summary

        did = int(args["draft_id"])
        include_solutions = bool(args.get("include_solutions", False))
        draft = db.get(PaperDraft, did)
        if (
            not draft
            or not draft.exam
            or draft.exam.tenant_id != tenant.id
            or draft.exam.created_by != member.user_id
            or draft.exam.source_mode != "draft"
        ):
            raise HTTPException(404, "试卷草稿不存在")
        assert_agent_scope(db, member, token_row, subject=draft.exam.subject, write=False)
        full = summary(draft, "teacher")
        items_out = []
        for idx, it in enumerate(full["items"]):
            row: dict[str, Any] = {
                "index": idx,
                "slot_id": it.get("slot_id"),
                "section": it.get("section") or "",
                "code": it.get("code") or "",
                "node_id": it.get("node"),
                "name": it.get("name") or "",
                "question_kind": it.get("question_kind") or it.get("kind") or "",
                "tier": it.get("tier") or "basic",
                "points": it.get("points") or 5,
                "has_figure": bool(it.get("figure_svg")),
                "needs_teacher_review": bool(it.get("needs_teacher_review")),
                "stem": it.get("stem") or "",
                "choices": it.get("choices") or [],
                "sub_questions": [
                    {"label": sq.get("label"), "prompt": sq.get("prompt"), "points": sq.get("points")}
                    for sq in (it.get("sub_questions") or [])
                ],
            }
            if include_solutions:
                row["key"] = it.get("key")
                row["solution"] = it.get("solution") or ""
            items_out.append(row)
        res = {
            "draft_id": full["id"],
            "title": full["title"],
            "stage": full["stage"],
            "subject": full["subject"],
            "revision": full["revision"],
            "manifest_version": full["manifest_version"],
            "total": full["total"],
            "count": len(items_out),
            "items": items_out,
        }
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "structuredContent": res,
        }

    if name == "lixi_get_draft_export_url":
        did = int(args["draft_id"])
        kind = str(args.get("kind") or "student")
        layout = str(args.get("layout") or "a3_double")
        spacing = str(args.get("spacing") or "writing")
        draft = db.get(PaperDraft, did)
        ticket = issue_draft_export_ticket(
            db,
            draft,
            tenant=tenant,
            member=member,
            token_row=token_row,
            kind=kind,
            layout=layout,
            spacing=spacing,
            api_base_url=api_base_url,
        )
        return {
            "content": [{"type": "text", "text": json.dumps(ticket, ensure_ascii=False)}],
            "structuredContent": ticket,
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
            include_open_bank=bool(args.get("include_open_bank", False)),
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

    if name == "lixi_list_drafts":
        subj_filter = str(args.get("subject") or "").strip() or None
        stage_filter = str(args.get("stage") or "").strip() or None
        limit = max(1, min(30, int(args.get("limit") or 15)))
        allowed_subjs = _allowed_subjects_for_scope(db, member, token_row)
        if subj_filter:
            assert_agent_scope(db, member, token_row, subject=subj_filter, write=False)
            active_subjs = [subj_filter]
        else:
            active_subjs = allowed_subjs
        if not active_subjs:
            rows = []
        else:
            q = (
                db.query(PaperDraft)
                .join(Exam, Exam.id == PaperDraft.exam_id)
                .filter(
                    Exam.tenant_id == tenant.id,
                    Exam.created_by == member.user_id,
                    Exam.source_mode == "draft",
                    Exam.subject.in_(active_subjs),
                )
            )
            if stage_filter in ("junior", "senior"):
                q = q.filter(Exam.stage == stage_filter)
            rows = q.order_by(PaperDraft.exam_id.desc()).limit(limit).all()
        items_out = [
            {
                "draft_id": d.id,
                "title": d.exam.title,
                "stage": d.exam.stage,
                "subject": d.exam.subject,
                "count": len(d.items or []),
                "total": sum(int(it.get("points", 5)) for it in (d.items or [])),
                "revision": int(d.revision or 1),
                "created_at": d.exam.created_at.isoformat() if d.exam.created_at else None,
            }
            for d in rows
        ]
        res = {"count": len(items_out), "drafts": items_out}
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "structuredContent": res,
        }

    if name == "lixi_list_submissions":
        subj_filter = str(args.get("subject") or "").strip() or None
        student_filter = int(args["student_id"]) if args.get("student_id") is not None else None
        status_filter = str(args.get("status") or "").strip() or None
        limit = max(1, min(30, int(args.get("limit") or 15)))
        allowed_subjs = _allowed_subjects_for_scope(db, member, token_row)
        if subj_filter:
            assert_agent_scope(db, member, token_row, subject=subj_filter, write=False)
            active_subjs = [subj_filter]
        else:
            active_subjs = allowed_subjs
        if not active_subjs:
            res = {"count": 0, "submissions": []}
            return {
                "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
                "structuredContent": res,
            }
        # Precompute authorized student IDs per allowed subject to enforce strict RBAC without leaking others
        auth_stu_by_subj: dict[str, set[int]] = {}
        for subj in active_subjs:
            sq = db.query(Student.id).filter(Student.tenant_id == tenant.id, allowed(db, member, subj))
            if student_filter is not None:
                sq = sq.filter(Student.id == student_filter)
            auth_stu_by_subj[subj] = {r[0] for r in sq.all()}
        if student_filter is not None and not any(student_filter in s for s in auth_stu_by_subj.values()):
            raise HTTPException(403, "无权查看该学生的答卷记录或学生不存在")

        q = (
            db.query(ExamSubmission)
            .join(Exam, Exam.id == ExamSubmission.exam_id)
            .filter(
                ExamSubmission.tenant_id == tenant.id,
                ExamSubmission.status != "withdrawn",
                Exam.subject.in_(active_subjs),
            )
        )
        if student_filter is not None:
            q = q.filter(ExamSubmission.student_id == student_filter)
        if status_filter:
            q = q.filter(ExamSubmission.status == status_filter)
        q = q.order_by(ExamSubmission.id.desc())

        visible_subs: list[ExamSubmission] = []
        for sub in q.yield_per(40):
            if sub.student_id in auth_stu_by_subj.get(sub.exam.subject, set()):
                visible_subs.append(sub)
                if len(visible_subs) >= limit:
                    break

        stu_ids = list({s.student_id for s in visible_subs})
        enroll_map = (
            {e.student_id: e.sid for e in db.query(Enrollment).filter(Enrollment.student_id.in_(stu_ids)).all()}
            if stu_ids
            else {}
        )
        out_subs = []
        for sub in visible_subs:
            sid_val = enroll_map.get(sub.student_id) or ""
            is_demo = (sub.parser_provider == "demo") or (sub.exam.source_mode == "demo")
            out_subs.append(
                {
                    "submission_id": sub.id,
                    "exam_id": sub.exam_id,
                    "exam_title": sub.exam.title,
                    "stage": sub.exam.stage,
                    "subject": sub.exam.subject,
                    "student_id": sub.student_id,
                    "student_name": sub.student.name if sub.student else "",
                    "sid_tail": sid_val[-4:] if len(sid_val) >= 4 else sid_val,
                    "status": sub.status,
                    "is_demo": is_demo,
                    "total_obtained": round(float(sub.total_obtained or 0.0), 2),
                    "total_max": round(float(sub.total_max or 0.0), 2),
                    "parser_provider": sub.parser_provider or "",
                    "question_count": len(sub.questions or []),
                    "image_count": len(sub.raw_images or []),
                    "created_at": sub.created_at.isoformat() if sub.created_at else None,
                }
            )
        res = {"count": len(out_subs), "submissions": out_subs}
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "structuredContent": res,
        }

    if name == "lixi_get_submission_detail":
        sub_id = int(args["submission_id"])
        sub = db.get(ExamSubmission, sub_id)
        if not sub or sub.tenant_id != tenant.id or sub.status == "withdrawn":
            raise HTTPException(404, "答卷提交记录不存在")
        assert_agent_scope(db, member, token_row, subject=sub.exam.subject, write=False)
        if (
            db.query(Student.id)
            .filter(Student.id == sub.student_id, allowed(db, member, sub.exam.subject))
            .first()
            is None
        ):
            raise HTTPException(403, "无权查看该学生的答卷详情")
        from app.services.grading_evidence import collect_question_evidence_bundle, derive_question_feedback

        enr = db.query(Enrollment).filter_by(student_id=sub.student_id).first()
        sid_val = enr.sid if enr and enr.sid else ""
        excluded_qids, meta_by_qid, item_by_qid = collect_question_evidence_bundle(db, [sub])
        q_rows = []
        open_appeals_total = 0
        suspect_count = 0
        for qr in sub.questions or []:
            node_codes = [lnk.knowledge_node.code for lnk in (qr.knowledge_links or []) if lnk.knowledge_node]
            open_app = sum(1 for a in (qr.appeals or []) if not a.resolved)
            open_appeals_total += open_app
            ev = qr.evidence
            q_meta = meta_by_qid.get(qr.id) or {}
            fb = derive_question_feedback(
                sub, qr, role="teacher", meta=q_meta, paper_item=item_by_qid.get(qr.id)
            )
            if q_meta.get("assessment") == "suspect":
                suspect_count += 1
            q_rows.append(
                {
                    "id": qr.id,
                    "order_index": qr.order_index,
                    "question_no": qr.question_no,
                    "question_type": qr.question_type,
                    "stem_preview": (qr.stem_latex or "")[:240],
                    "student_answer_summary": (qr.student_answer_summary or "")[:240],
                    "obtained_score": round(float(qr.obtained_score or 0.0), 2),
                    "max_score": round(float(qr.max_score or 0.0), 2),
                    "is_correct": bool(qr.is_correct),
                    "error_type": qr.error_type,
                    "teacher_verified": bool(qr.teacher_verified),
                    "confidence": round(float(qr.confidence or 0.0), 3),
                    "knowledge_codes": node_codes,
                    "open_appeals": open_app,
                    "rubric_hits": fb["rubric"],
                    "red_score": ev.red_score if ev else None,
                    "feedback_state": fb["feedback_state"],
                    "counts_for_mastery": fb["counts_for_mastery"],
                    "answer_state": fb["answer_state"],
                    "assessment": q_meta.get("assessment", "normal"),
                    "reason_code": q_meta.get("reason_code"),
                }
            )
        res = {
            "submission_id": sub.id,
            "exam_id": sub.exam_id,
            "exam_title": sub.exam.title,
            "stage": sub.exam.stage,
            "subject": sub.exam.subject,
            "student_id": sub.student_id,
            "student_name": sub.student.name if sub.student else "",
            "sid_tail": sid_val[-4:] if len(sid_val) >= 4 else sid_val,
            "status": sub.status,
            "is_demo": (sub.parser_provider == "demo") or (sub.exam.source_mode == "demo"),
            "total_obtained": round(float(sub.total_obtained or 0.0), 2),
            "total_max": round(float(sub.total_max or 0.0), 2),
            "parser_provider": sub.parser_provider or "",
            "ai_summary": (sub.ai_summary or "")[:600],
            "image_count": len(sub.raw_images or []),
            "open_appeals_total": open_appeals_total,
            "suspect_question_count": suspect_count,
            "excluded_question_count": len(excluded_qids),
            "questions": q_rows,
        }
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "structuredContent": res,
        }

    if name == "lixi_grade_preview":
        from app.services.grading import evaluate_score

        raw_item = args.get("item")
        if not isinstance(raw_item, dict) or not raw_item:
            raise HTTPException(422, "item 必须为非空对象（例如 {\"kind\":\"number\",\"key\":\"3/2\",\"unit\":\"m/s\"}）")
        student_answer = str(args.get("student_answer") if args.get("student_answer") is not None else "")
        subj = str(args.get("subject") or raw_item.get("subject") or "").strip() or None
        if subj:
            if subj not in SUBJECTS:
                raise HTTPException(422, f"不支持的学科：{subj}")
            assert_agent_scope(db, member, token_row, subject=subj, write=False)
        max_pts = float(args["max_points"]) if args.get("max_points") is not None else None
        verdict = evaluate_score(dict(raw_item), student_answer, max_points=max_pts, subject=subj)
        res = {
            "side_effect_free": True,
            "subject": subj,
            "student_answer": student_answer,
            "result": verdict,
        }
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "structuredContent": res,
        }

    if name == "lixi_run_self_check":
        from app.services.self_check import run_non_destructive_self_check

        include_bank = bool(args.get("include_bank_check", True))
        report = run_non_destructive_self_check(
            db,
            tenant=tenant,
            member=member,
            include_bank_check=include_bank,
        )
        return {
            "content": [{"type": "text", "text": json.dumps(report, ensure_ascii=False)}],
            "structuredContent": report,
        }

    if name == "lixi_tail_logs":
        lvl = str(args.get("level") or "WARNING").upper()
        cat = str(args.get("category") or "").strip() or None
        q_str = str(args.get("query") or "").strip() or None
        lim = max(1, min(100, int(args.get("limit") or 30)))
        snap = query_runtime_logs(
            tenant_id=tenant.id,
            include_system=(member.role == "owner"),
            min_level=lvl,
            category=cat,
            query=q_str,
            limit=lim,
        )
        return {
            "content": [{"type": "text", "text": json.dumps(snap, ensure_ascii=False)}],
            "structuredContent": snap,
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
    if not isinstance(payload, dict) or not payload.get("method"):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
    has_id = "id" in payload
    req_id = payload.get("id")
    method = str(payload.get("method") or "")
    params = payload.get("params") or {}
    if not isinstance(params, dict):
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": "Invalid params: expected object"}}

    # Per MCP 2025-03-26 & JSON-RPC 2.0: ALL notifications return HTTP 202 with empty body
    if method.startswith("notifications/") or not has_id:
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
                "serverInfo": {"name": "lixi-studio-mcp", "version": PRODUCT_VERSION},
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
        targs = params.get("arguments")
        if targs is None:
            targs = {}
        if not isinstance(targs, dict):
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": "Invalid params: arguments must be an object"}}
        t0 = time.perf_counter()
        actor_kind = token_row.agent_kind if token_row else (tenant.preferred_agent or "teacher_jwt")
        try:
            res = execute_mcp_tool(
                db, tenant=tenant, member=member, token_row=token_row,
                name=tname, arguments=targs, api_base_url=api_base_url,
            )
            dur_ms = (time.perf_counter() - t0) * 1000.0
            if tname != "lixi_tail_logs":
                log_event(
                    "INFO",
                    "mcp",
                    f"mcp.call.{tname}",
                    f"MCP 工具 {tname} 执行成功（{actor_kind}，{dur_ms:.1f} ms）",
                    tenant_id=tenant.id,
                    duration_ms=dur_ms,
                    path="/mcp",
                )
            return {"jsonrpc": "2.0", "id": req_id, "result": res}
        except (KeyError, ValueError, TypeError) as exc:
            dur_ms = (time.perf_counter() - t0) * 1000.0
            log_event(
                "WARNING",
                "mcp",
                f"mcp.invalid_params.{tname}",
                f"MCP 工具 {tname} 参数无效（{actor_kind}）",
                tenant_id=tenant.id,
                status_code=422,
                duration_ms=dur_ms,
                path="/mcp",
                detail=str(exc),
            )
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32602, "message": f"Invalid params: {exc}"},
            }
        except HTTPException as exc:
            dur_ms = (time.perf_counter() - t0) * 1000.0
            log_event(
                "ERROR" if exc.status_code >= 500 else "WARNING",
                "mcp",
                f"mcp.http_error.{tname}",
                f"MCP 工具 {tname} 被拒绝或失败（HTTP {exc.status_code} · {actor_kind}）",
                tenant_id=tenant.id,
                status_code=exc.status_code,
                duration_ms=dur_ms,
                path="/mcp",
                detail=str(exc.detail),
            )
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "isError": True,
                    "content": [{"type": "text", "text": str(exc.detail)}],
                },
            }
        except Exception as exc:
            dur_ms = (time.perf_counter() - t0) * 1000.0
            log_event(
                "ERROR",
                "mcp",
                f"mcp.exception.{tname}",
                f"MCP 工具 {tname} 发生未预期异常（{actor_kind}）",
                tenant_id=tenant.id,
                status_code=500,
                duration_ms=dur_ms,
                path="/mcp",
                exc=exc,
            )
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32603, "message": "Internal server error (details recorded in local runtime log)"},
            }
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}
