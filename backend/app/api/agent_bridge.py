"""Agent-First Bridge HTTP API, OpenAPI 3.1 plugin manifest, OpenAI Tools schema, and Streamable HTTP /mcp."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import SUBJECTS, get_active_teacher_tenant, get_current_user
from app.core.database import get_db
from app.models.entities import ExamSubmission, KnowledgeNode, Tenant, TenantMembership, utcnow
from app.models.learning import AgentJob, AgentToken, Paper, PaperDraft
from app.schemas.schemas import SubjectType
from app.services.agent_bridge import (
    AGENT_CATALOG,
    AGENT_IDS,
    AGENT_NAMES,
    EXECUTION_MODES,
    assert_agent_scope,
    authenticate_agent_token,
    build_agent_prompt_for_job,
    build_agent_setup_snippets,
    create_agent_token,
    detect_local_agent_clis,
    get_global_ai_routing_matrix,
    handle_mcp_jsonrpc,
    has_active_agent_route,
    openai_function_tools_schema,
    openapi_plugin_spec,
    resolve_agent_for_job_type,
    serialize_job,
    serialize_token,
    verify_and_apply_distill_job,
    verify_and_apply_grading_job,
    verify_and_apply_innovate_job,
    verify_and_apply_review_hints_job,
    verify_and_apply_step_check_job,
    verify_and_apply_variant_job,
)
from app.services.ai_providers import resolve_provider_runtime

router = APIRouter()


def _resolve_agent_or_teacher(
    authorization: str | None = Header(default=None),
    x_tenant_id: int | None = Header(default=None, alias="X-Tenant-Id"),
    db: Session = Depends(get_db),
) -> tuple[Tenant, TenantMembership, AgentToken | None]:
    """Authenticate either a scoped ``lxag_...`` Agent Token OR a teacher JWT."""
    raw = (authorization or "").strip()
    if raw.lower().startswith("bearer "):
        tok = raw[7:].strip()
    else:
        tok = raw
    if not tok:
        raise HTTPException(401, "请提供 Agent 令牌（lxag_...）或教师登录凭证")
    if tok.startswith("lxag_"):
        return authenticate_agent_token(db, tok)
    # Fallback to teacher JWT (reuses standard get_current_user + tenant resolution)
    from fastapi.security import HTTPAuthorizationCredentials

    user = get_current_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials=tok), db)
    tenant, member = get_active_teacher_tenant(user, x_tenant_id, db)
    return tenant, member, None


class AgentConfigUpdate(BaseModel):
    ai_execution_mode: Literal["agent_first", "agent_only", "api_first"]
    preferred_agent: str = Field(min_length=1, max_length=40)
    vision_agent: str | None = Field(default=None, max_length=40)
    reasoning_agent: str | None = Field(default=None, max_length=40)


class CreateTokenBody(BaseModel):
    agent_kind: str = Field(default="antigravity", min_length=1, max_length=40)
    label: str = Field(default="", max_length=80)
    subjects: list[SubjectType] | None = None
    can_write: bool = True


class CreateJobBody(BaseModel):
    job_type: Literal["ai_variant", "grade_submission", "review_hints", "innovate_question", "step_check", "distill_card"]
    target_agent: str = Field(default="", max_length=40)
    subject: SubjectType | None = None
    resource_kind: Literal["draft", "paper", "submission", "node", ""] = ""
    resource_id: int | None = None
    slot_index: int | None = None
    expected_revision: int | None = None
    extra_instructions: str = Field(default="", max_length=600)


@router.get("/api/v1/agent-bridge/config")
def get_agent_bridge_config(
    request: Request,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, member = ctx
    tokens = (
        db.query(AgentToken)
        .filter(AgentToken.tenant_id == tenant.id, AgentToken.user_id == member.user_id)
        .order_by(AgentToken.revoked.asc(), AgentToken.id.desc())
        .all()
    )
    active_tokens = [t for t in tokens if not t.revoked]
    pending_count = (
        db.query(AgentJob)
        .filter(AgentJob.tenant_id == tenant.id, AgentJob.status.in_(("pending", "claimed")))
        .count()
    )
    base_url = str(request.base_url).rstrip("/")
    mode = tenant.ai_execution_mode if tenant.ai_execution_mode in EXECUTION_MODES else "agent_first"
    pref = tenant.preferred_agent if (tenant.preferred_agent in AGENT_IDS or tenant.preferred_agent == "any") else "antigravity"
    vis_eff, vis_name = resolve_agent_for_job_type(tenant, "grade_submission")
    rea_eff, rea_name = resolve_agent_for_job_type(tenant, "ai_variant")
    from app.services.prompts import PROMPT_VERSIONS

    _, _, api_key, _ = resolve_provider_runtime(
        base_url_override=tenant.vision_base_url,
        model_override=tenant.vision_model,
    )
    return {
        "ai_execution_mode": mode,
        "preferred_agent": pref,
        "preferred_agent_name": "任意已接入 Agent" if pref == "any" else AGENT_NAMES.get(pref, pref),
        "vision_agent": tenant.vision_agent or "",
        "vision_agent_effective": vis_eff,
        "vision_agent_name": vis_name,
        "reasoning_agent": tenant.reasoning_agent or "",
        "reasoning_agent_effective": rea_eff,
        "reasoning_agent_name": rea_name,
        "prompt_versions": dict(PROMPT_VERSIONS),
        "global_routing_active": has_active_agent_route(db, tenant),
        "routing_matrix": get_global_ai_routing_matrix(db, tenant, bool(api_key)),
        "local_clis": detect_local_agent_clis(),
        "agent_catalog": list(AGENT_CATALOG),
        "tokens": [serialize_token(t) for t in tokens],
        "connected_agent_kinds": sorted({t.agent_kind for t in active_tokens}),
        "pending_jobs_count": pending_count,
        "setup_snippets": build_agent_setup_snippets(base_url),
        "endpoints": {
            "mcp_http": f"{base_url}/mcp",
            "openapi_plugin": f"{base_url}/api/v1/agent-bridge/openapi-plugin.json",
            "tools_schema": f"{base_url}/api/v1/agent-bridge/tools-schema",
        },
    }


@router.put("/api/v1/agent-bridge/config")
def update_agent_bridge_config(
    body: AgentConfigUpdate,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, _ = ctx
    pref = body.preferred_agent.strip()
    if pref not in AGENT_IDS and pref != "any":
        raise HTTPException(422, f"未知的 Agent 类型：{pref}")

    def _clean_override(val: str | None) -> str | None:
        if val is None:
            return None
        s = val.strip()
        if not s:
            return None
        if s not in AGENT_IDS and s != "any":
            raise HTTPException(422, f"未知的分流 Agent 类型：{s}")
        return s

    tenant.ai_execution_mode = body.ai_execution_mode
    tenant.preferred_agent = pref
    if body.vision_agent is not None:
        tenant.vision_agent = _clean_override(body.vision_agent)
    if body.reasoning_agent is not None:
        tenant.reasoning_agent = _clean_override(body.reasoning_agent)
    db.commit()
    vis_eff, vis_name = resolve_agent_for_job_type(tenant, "grade_submission")
    rea_eff, rea_name = resolve_agent_for_job_type(tenant, "ai_variant")
    return {
        "ai_execution_mode": tenant.ai_execution_mode,
        "preferred_agent": tenant.preferred_agent,
        "preferred_agent_name": "任意已接入 Agent" if pref == "any" else AGENT_NAMES.get(pref, pref),
        "vision_agent": tenant.vision_agent or "",
        "vision_agent_effective": vis_eff,
        "vision_agent_name": vis_name,
        "reasoning_agent": tenant.reasoning_agent or "",
        "reasoning_agent_effective": rea_eff,
        "reasoning_agent_name": rea_name,
    }


@router.post("/api/v1/agent-bridge/tokens")
def issue_agent_token(
    body: CreateTokenBody,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, member = ctx
    row, raw_token = create_agent_token(
        db,
        tenant,
        member,
        agent_kind=body.agent_kind,
        label=body.label,
        subjects=list(body.subjects) if body.subjects else list(SUBJECTS),
        can_write=body.can_write,
    )
    return {
        **serialize_token(row),
        "token": raw_token,
        "notice": "令牌仅完整展示一次，请立即复制到对应 Agent 配置中；可随时在此页面吊销。",
    }


@router.delete("/api/v1/agent-bridge/tokens/{token_id}")
def revoke_agent_token(
    token_id: int,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, member = ctx
    row = db.get(AgentToken, token_id)
    if not row or row.tenant_id != tenant.id or (row.user_id != member.user_id and member.role != "owner"):
        raise HTTPException(404, "Agent 令牌不存在")
    row.revoked = True
    db.commit()
    return {"id": row.id, "revoked": True}


@router.get("/api/v1/agent-bridge/jobs")
def list_workbench_jobs(
    status: Literal["pending", "claimed", "completed", "cancelled", "all"] = "all",
    limit: int = 30,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, _ = ctx
    q = db.query(AgentJob).filter(AgentJob.tenant_id == tenant.id)
    if status != "all":
        q = q.filter(AgentJob.status == status)
    rows = q.order_by(AgentJob.id.desc()).limit(max(1, min(100, limit))).all()
    out = []
    for j in rows:
        item = serialize_job(j)
        item["prompt"] = build_agent_prompt_for_job(j)
        out.append(item)
    return out


@router.post("/api/v1/agent-bridge/jobs")
def create_workbench_job(
    body: CreateJobBody,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, member = ctx
    default_for_type, _ = resolve_agent_for_job_type(tenant, body.job_type)
    target_agent = (body.target_agent or default_for_type or "any").strip()
    if target_agent not in AGENT_IDS and target_agent != "any":
        raise HTTPException(422, f"未知目标 Agent：{target_agent}")

    payload: dict[str, Any] = {}
    subject = body.subject or ""
    expected_rev = body.expected_revision

    if body.job_type == "ai_variant":
        doc: Paper | PaperDraft | None = None
        if body.resource_kind == "draft":
            doc = db.get(PaperDraft, body.resource_id)
            if not doc or doc.exam.tenant_id != tenant.id or doc.exam.created_by != member.user_id:
                raise HTTPException(404, "试卷草稿不存在")
        elif body.resource_kind == "paper":
            doc = db.get(Paper, body.resource_id)
            if not doc or doc.exam.tenant_id != tenant.id:
                raise HTTPException(404, "试卷不存在")
            if doc.submission_id:
                raise HTTPException(409, "已提交练习禁止修改")
        else:
            raise HTTPException(422, "请指定草稿或试卷")
        subject = doc.exam.subject
        assert_agent_scope(db, member, None, subject=subject, write=True)
        items = list(doc.items or [])
        idx = int(body.slot_index if body.slot_index is not None else -1)
        if idx < 0 or idx >= len(items):
            raise HTTPException(422, "题位索引超出范围")
        it = items[idx]
        expected_rev = expected_rev if expected_rev is not None else int(getattr(doc, "revision", 1) or 1)
        payload = {
            "paper_title": doc.exam.title,
            "stage": doc.exam.stage,
            "subject": subject,
            "slot_index": idx,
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
            "extra_instructions": body.extra_instructions,
        }
    elif body.job_type == "grade_submission":
        sub = db.get(ExamSubmission, body.resource_id)
        if not sub or sub.tenant_id != tenant.id:
            raise HTTPException(404, "提交记录不存在")
        subject = sub.exam.subject
        assert_agent_scope(db, member, None, subject=subject, write=True)
        payload = {
            "submission_id": sub.id,
            "exam_id": sub.exam_id,
            "exam_title": sub.exam.title,
            "stage": sub.exam.stage,
            "subject": subject,
            "raw_images": list(sub.raw_images or []),
            "extra_instructions": body.extra_instructions,
        }
    elif body.job_type == "distill_card":
        node = db.get(KnowledgeNode, body.resource_id)
        if not node:
            raise HTTPException(404, "知识点不存在")
        subject = node.subject
        assert_agent_scope(db, member, None, subject=subject, write=True)
        payload = {
            "node_id": node.id,
            "node_code": node.code,
            "node_name": node.name,
            "stage": node.stage,
            "subject": subject,
            "extra_instructions": body.extra_instructions,
        }
    else:
        assert_agent_scope(db, member, None, subject=subject or None, write=True)
        payload = {"extra_instructions": body.extra_instructions}

    job = AgentJob(
        tenant_id=tenant.id,
        created_by=member.user_id,
        subject=subject,
        job_type=body.job_type,
        target_agent=target_agent,
        status="pending",
        resource_kind=body.resource_kind,
        resource_id=body.resource_id,
        slot_index=body.slot_index,
        expected_revision=expected_rev,
        payload=payload,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    out = serialize_job(job)
    out["prompt"] = build_agent_prompt_for_job(job)
    return out


@router.get("/api/v1/agent-bridge/jobs/next")
def agent_next_jobs(
    job_type: str | None = None,
    limit: int = 10,
    auth=Depends(_resolve_agent_or_teacher),
    db: Session = Depends(get_db),
):
    tenant, _, token_row = auth
    q = db.query(AgentJob).filter(AgentJob.tenant_id == tenant.id, AgentJob.status == "pending")
    if job_type:
        q = q.filter(AgentJob.job_type == job_type)
    if token_row and token_row.subjects:
        q = q.filter((AgentJob.subject == "") | (AgentJob.subject.in_(token_row.subjects)))
    rows = q.order_by(AgentJob.id.asc()).limit(max(1, min(50, limit))).all()
    out = []
    for j in rows:
        if j.target_agent not in ("", "any") and token_row and j.target_agent != token_row.agent_kind:
            continue
        item = serialize_job(j)
        item["prompt"] = build_agent_prompt_for_job(j)
        out.append(item)
    return out


@router.get("/api/v1/agent-bridge/jobs/{job_id}")
def get_workbench_job(
    job_id: int,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, _ = ctx
    job = db.get(AgentJob, job_id)
    if not job or job.tenant_id != tenant.id:
        raise HTTPException(404, "任务不存在")
    item = serialize_job(job)
    item["prompt"] = build_agent_prompt_for_job(job)
    return item


@router.post("/api/v1/agent-bridge/jobs/{job_id}/cancel")
def cancel_workbench_job(
    job_id: int,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, _ = ctx
    job = db.get(AgentJob, job_id)
    if not job or job.tenant_id != tenant.id:
        raise HTTPException(404, "任务不存在")
    if job.status in ("pending", "claimed"):
        job.status = "cancelled"
        job.updated_at = utcnow()
        db.commit()
    return serialize_job(job)


# -------- Agent Runtime Endpoints (authenticated via lxag_... token or teacher JWT) --------
@router.post("/api/v1/agent-bridge/heartbeat")
def agent_heartbeat(
    auth=Depends(_resolve_agent_or_teacher),
    db: Session = Depends(get_db),
):
    tenant, _, token_row = auth
    return {
        "ok": True,
        "tenant_id": tenant.id,
        "ai_execution_mode": tenant.ai_execution_mode or "agent_first",
        "preferred_agent": tenant.preferred_agent or "antigravity",
        "token": serialize_token(token_row) if token_row else None,
    }


@router.post("/api/v1/agent-bridge/jobs/{job_id}/claim")
def agent_claim_job(
    job_id: int,
    auth=Depends(_resolve_agent_or_teacher),
    db: Session = Depends(get_db),
):
    tenant, member, token_row = auth
    assert_agent_scope(db, member, token_row, write=True)
    job = db.get(AgentJob, job_id)
    if not job or job.tenant_id != tenant.id:
        raise HTTPException(404, "任务不存在")
    assert_agent_scope(db, member, token_row, subject=job.subject or None, write=True)
    if job.status not in ("pending", "claimed"):
        raise HTTPException(409, f"任务当前状态为 {job.status}")
    job.status = "claimed"
    job.claimed_by_token_id = token_row.id if token_row else None
    job.claimed_by_agent = token_row.agent_kind if token_row else (tenant.preferred_agent or "antigravity")
    job.updated_at = utcnow()
    db.commit()
    out = serialize_job(job)
    out["prompt"] = build_agent_prompt_for_job(job)
    return out


@router.post("/api/v1/agent-bridge/jobs/{job_id}/submit")
def agent_submit_job(
    job_id: int,
    body: dict[str, Any],
    auth=Depends(_resolve_agent_or_teacher),
    db: Session = Depends(get_db),
):
    tenant, member, token_row = auth
    assert_agent_scope(db, member, token_row, write=True)
    job = db.get(AgentJob, job_id)
    if not job or job.tenant_id != tenant.id:
        raise HTTPException(404, "任务不存在")
    assert_agent_scope(db, member, token_row, subject=job.subject or None, write=True)
    agent_kind = token_row.agent_kind if token_row else str(body.get("agent_kind") or tenant.preferred_agent or "antigravity")
    if job.job_type == "ai_variant":
        return verify_and_apply_variant_job(db, job, body, tenant=tenant, member=member, agent_kind=agent_kind)
    if job.job_type == "grade_submission":
        return verify_and_apply_grading_job(db, job, body, tenant=tenant, member=member, agent_kind=agent_kind)
    if job.job_type == "review_hints":
        return verify_and_apply_review_hints_job(db, job, body, tenant=tenant, member=member, agent_kind=agent_kind)
    if job.job_type == "innovate_question":
        return verify_and_apply_innovate_job(db, job, body, tenant=tenant, member=member, agent_kind=agent_kind)
    if job.job_type == "distill_card":
        return verify_and_apply_distill_job(db, job, body, tenant=tenant, member=member, agent_kind=agent_kind)
    if job.job_type == "step_check":
        return verify_and_apply_step_check_job(db, job, body, tenant=tenant, member=member, agent_kind=agent_kind)
    raise HTTPException(422, f"未知任务类型：{job.job_type}")


# -------- Schema & OpenAPI Plugin Discovery Endpoints --------
@router.get("/api/v1/agent-bridge/tools-schema")
def get_tools_schema():
    """OpenAI / DeepSeek Harness compatible Function Calling tool schema (non-sensitive)."""
    return {"tools": openai_function_tools_schema()}


@router.get("/api/v1/agent-bridge/openapi-plugin.json")
def get_openapi_plugin(request: Request):
    """OpenAPI 3.1 plugin manifest for Doubao Work (豆包工作 / Coze) and HTTP Agents."""
    return openapi_plugin_spec(str(request.base_url).rstrip("/"))


# -------- Standard Streamable HTTP MCP Endpoint (/mcp) --------
@router.post("/mcp")
async def mcp_streamable_http(
    request: Request,
    auth=Depends(_resolve_agent_or_teacher),
    db: Session = Depends(get_db),
):
    tenant, member, token_row = auth
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(400, "无效的 MCP JSON-RPC 请求体")
    base_url = str(request.base_url).rstrip("/")
    res = handle_mcp_jsonrpc(
        db,
        payload,
        tenant=tenant,
        member=member,
        token_row=token_row,
        api_base_url=base_url,
    )
    if res is None:
        return Response(status_code=202)
    return res
