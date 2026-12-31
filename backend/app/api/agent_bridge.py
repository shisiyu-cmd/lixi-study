"""Agent-First Bridge HTTP API, OpenAPI 3.1 plugin manifest, OpenAI Tools schema, and Streamable HTTP /mcp."""

from __future__ import annotations

import asyncio
import json
from typing import Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import SUBJECTS, allowed, get_active_teacher_tenant, get_current_user, owner
from app.core.database import get_db
from app.models.entities import ExamSubmission, KnowledgeNode, QuestionRecord, Student, Tenant, TenantMembership, utcnow
from app.models.learning import AgentJob, AgentToken, Paper, PaperDraft
from app.schemas.schemas import SubjectType
from app.services.agent_bridge import (
    AGENT_CATALOG,
    AGENT_IDS,
    AGENT_NAMES,
    EXECUTION_MODES,
    MCP_TOOLS_SPEC,
    _check_submission_safe_for_agent_grading,
    _is_online,
    approve_and_apply_variant_job,
    assert_agent_scope,
    assert_job_access,
    authenticate_agent_token,
    build_agent_prompt_for_job,
    build_agent_setup_snippets,
    claim_agent_job,
    cleanup_step_check_file,
    consume_draft_export_ticket,
    create_agent_token,
    detect_local_agent_clis,
    get_global_ai_routing_matrix,
    handle_mcp_jsonrpc,
    has_active_agent_route,
    list_visible_jobs,
    notify_agent_jobs_changed,
    release_agent_job,
    retry_agent_job,
    slot_snapshot,
    openai_function_tools_schema,
    openapi_plugin_spec,
    resolve_agent_for_job_type,
    resolve_authorized_job_image,
    serialize_job,
    serialize_token,
    subscribe_agent_jobs,
    unsubscribe_agent_jobs,
    verify_and_apply_distill_job,
    verify_and_apply_grading_job,
    verify_and_apply_innovate_job,
    verify_and_apply_review_hints_job,
    verify_and_apply_step_check_job,
    verify_and_apply_variant_job,
)
from app.services.ai_providers import resolve_provider_runtime
from app.services.runtime_logs import (
    clear_memory_logs,
    entry_matches_filters,
    log_event,
    query_runtime_logs,
    subscribe_runtime_logs,
    unsubscribe_runtime_logs,
)
from app.services.self_check import run_non_destructive_self_check
from app.services.worker_host import (
    get_managed_worker_status,
    start_managed_worker,
    stop_managed_worker,
)

router = APIRouter()


def _resolve_agent_or_teacher(
    authorization: str | None = Header(default=None),
    x_tenant_id: int | None = Header(default=None, alias="X-Tenant-Id"),
    x_portal: str | None = Header(default=None, alias="X-Portal"),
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

    user = get_current_user(
        credentials=HTTPAuthorizationCredentials(scheme="Bearer", credentials=tok),
        portal=x_portal,
        db=db,
    )
    tenant, member = get_active_teacher_tenant(user=user, x_tenant_id=x_tenant_id, db=db)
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
    pending_count = len(
        list_visible_jobs(db, tenant, member, None, statuses=("pending", "claimed"), limit=100, asc=False)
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
        "configured_agent_kinds": sorted({t.agent_kind for t in active_tokens}),
        "online_agent_kinds": sorted({t.agent_kind for t in active_tokens if _is_online(t.last_seen_at)}),
        "connected_agent_kinds": sorted({t.agent_kind for t in active_tokens if _is_online(t.last_seen_at)}),
        "pending_jobs_count": pending_count,
        "mcp_tool_count": len(MCP_TOOLS_SPEC),
        "inbound_tools_ready": True,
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
    ctx: tuple[Tenant, TenantMembership] = Depends(owner),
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
    log_event(
        "INFO",
        "agent_bridge",
        "agent_bridge.token_revoked",
        f"已吊销 {AGENT_NAMES.get(row.agent_kind, row.agent_kind)} 令牌（{row.token_prefix}）",
        tenant_id=tenant.id,
    )
    return {"id": row.id, "revoked": True}


@router.get("/api/v1/agent-bridge/approvals")
def pending_approvals(
    offset: int = 0, limit: int = 30,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, member = ctx
    pending = list_visible_jobs(db, tenant, member, None, statuses=("completed",),
                                job_type="ai_variant", approvals_only=True, asc=False, limit=None)
    start, size = max(offset, 0), max(1, min(100, limit))
    return {"total": len(pending), "items": [serialize_job(j) for j in pending[start:start + size]]}


@router.get("/api/v1/agent-bridge/jobs")
def list_workbench_jobs(
    status: Literal["pending", "claimed", "completed", "rejected", "cancelled", "all"] = "all",
    limit: int = 30,
    resource_kind: Literal["draft", "paper"] | None = None,
    resource_id: int | None = None,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, member = ctx
    statuses = None if status == "all" else (status,)
    rows = list_visible_jobs(db, tenant, member, None, statuses=statuses, limit=limit, asc=False,
                             resource_kind=resource_kind, resource_id=resource_id)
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
            if db.query(Student.id).filter(Student.id == doc.student_id, allowed(db, member, doc.exam.subject)).first() is None:
                raise HTTPException(403, "无权操作该学生的试卷")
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
            "extra_instructions": body.extra_instructions,
        }
    elif body.job_type == "grade_submission":
        sub = db.get(ExamSubmission, body.resource_id)
        if not sub or sub.tenant_id != tenant.id:
            raise HTTPException(404, "提交记录不存在")
        subject = sub.exam.subject
        assert_agent_scope(db, member, None, subject=subject, write=True)
        if db.query(Student.id).filter(Student.id == sub.student_id, allowed(db, member, subject)).first() is None:
            raise HTTPException(403, "无权操作该学生的提交记录")
        _check_submission_safe_for_agent_grading(db, sub)
        payload = {
            "submission_id": sub.id,
            "exam_id": sub.exam_id,
            "exam_title": sub.exam.title,
            "stage": sub.exam.stage,
            "subject": subject,
            "expected_total_score": float(sub.exam.total_score or 100.0),
            "raw_images": list(sub.raw_images or []),
            "extra_instructions": body.extra_instructions,
        }
    elif body.job_type == "distill_card":
        if member.role != "owner":
            raise HTTPException(403, "仅空间管理员可创建教材知识卡提炼任务")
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
    notify_agent_jobs_changed(tenant.id)
    out = serialize_job(job)
    out["prompt"] = build_agent_prompt_for_job(job)
    return out


@router.get("/api/v1/agent-bridge/jobs/stream")
async def stream_workbench_jobs(
    request: Request,
    status: Literal["pending", "claimed", "completed", "rejected", "cancelled", "all"] = "all",
    limit: int = 12,
    once: bool = False,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
):
    """Real-time SSE stream pushing Agent collaboration job updates for the current workspace."""
    tenant, member = ctx
    tenant_id = int(tenant.id)
    member_id = int(member.id)
    request.state.tenant_id = tenant_id
    statuses = None if status == "all" else (status,)
    cap = max(1, min(50, int(limit or 12)))
    db_dep = request.app.dependency_overrides.get(get_db, get_db)

    def _snapshot_payload() -> dict[str, Any]:
        # Always open a fresh short-lived DB session inside a worker thread so SSE never
        # reuses a closed FastAPI dependency session, never holds SQLite connections open
        # across idle time, and never blocks the asyncio event loop.
        gen = db_dep()
        sess = next(gen)
        try:
            t_row = sess.get(Tenant, tenant_id)
            m_row = sess.get(TenantMembership, member_id)
            if t_row is None or m_row is None:
                return {"jobs": [], "pending_count": 0}
            rows = list_visible_jobs(sess, t_row, m_row, None, statuses=statuses, limit=cap, asc=False)
            pending_n = sum(1 for j in rows if j.status in ("pending", "claimed"))
            out = []
            for j in rows:
                item = serialize_job(j)
                item["prompt"] = build_agent_prompt_for_job(j)
                out.append(item)
            return {"jobs": out, "pending_count": pending_n}
        finally:
            try:
                next(gen, None)
            finally:
                gen.close()

    async def _gen():
        loop = asyncio.get_running_loop()
        q = subscribe_agent_jobs(tenant_id, loop)
        try:
            snap = await asyncio.to_thread(_snapshot_payload)
            yield f"event: jobs\ndata: {json.dumps(snap, ensure_ascii=False)}\n\n"
            if once:
                return
            while True:
                if await request.is_disconnected():
                    break
                try:
                    await asyncio.wait_for(q.get(), timeout=15.0)
                    # Drain coalesced signals
                    while not q.empty():
                        try:
                            q.get_nowait()
                        except asyncio.QueueEmpty:
                            break
                    snap = await asyncio.to_thread(_snapshot_payload)
                    yield f"event: jobs\ndata: {json.dumps(snap, ensure_ascii=False)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            unsubscribe_agent_jobs(tenant_id, loop, q)

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.get("/api/v1/agent-bridge/jobs/next")
def agent_next_jobs(
    job_type: str | None = None,
    limit: int = 10,
    prompt_mode: Literal["mcp", "worker"] = "mcp",
    auth=Depends(_resolve_agent_or_teacher),
    db: Session = Depends(get_db),
):
    tenant, member, token_row = auth
    rows = list_visible_jobs(
        db,
        tenant,
        member,
        token_row,
        statuses=("pending",),
        job_type=job_type,
        limit=max(1, min(50, limit)),
        asc=True,
    )
    out = []
    for j in rows:
        item = serialize_job(j)
        item["prompt"] = build_agent_prompt_for_job(j, mode=prompt_mode)
        out.append(item)
    return out


@router.get("/api/v1/agent-bridge/jobs/{job_id}")
def get_workbench_job(
    job_id: int,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, member = ctx
    job = assert_job_access(db, db.get(AgentJob, job_id), tenant, member, None, write=False)
    item = serialize_job(job)
    item["prompt"] = build_agent_prompt_for_job(job)
    return item


class ApproveJobBody(BaseModel):
    expected_revision: int | None = None


@router.post("/api/v1/agent-bridge/jobs/{job_id}/approve")
def teacher_approve_variant_job(
    job_id: int,
    body: ApproveJobBody | None = None,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    """Explicit teacher-only gate to approve an Agent variant candidate and apply it to the draft/paper."""
    tenant, member = ctx
    job = assert_job_access(db, db.get(AgentJob, job_id), tenant, member, None, write=True)
    return approve_and_apply_variant_job(
        db,
        job,
        tenant=tenant,
        member=member,
        expected_revision=body.expected_revision if body else None,
    )


@router.post("/api/v1/agent-bridge/jobs/{job_id}/cancel")
def cancel_workbench_job(
    job_id: int,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, member = ctx
    job = assert_job_access(db, db.get(AgentJob, job_id), tenant, member, None, write=True)
    if job.status in ("pending", "claimed"):
        job.status = "cancelled"
        job.updated_at = utcnow()
        if job.job_type == "step_check":
            cleanup_step_check_file(job)
        if job.job_type == "grade_submission" and job.resource_id is not None:
            sub = db.get(ExamSubmission, job.resource_id)
            if sub and sub.tenant_id == tenant.id and sub.status == "pending_agent":
                other_active = (
                    db.query(AgentJob.id)
                    .filter(
                        AgentJob.tenant_id == tenant.id,
                        AgentJob.job_type == "grade_submission",
                        AgentJob.resource_id == sub.id,
                        AgentJob.id != job.id,
                        AgentJob.status.in_(("pending", "claimed")),
                    )
                    .first()
                )
                q_cnt = db.query(QuestionRecord.id).filter(QuestionRecord.submission_id == sub.id).count()
                if other_active is None and q_cnt == 0:
                    from app.api.common import lock_submission
                    lock_submission(db, sub)
                    sub.status = "cancelled_agent"
                    sub.ai_summary = "已取消外部 Agent 批改任务，原卷图片已保留，可重新派发或切换视觉 API 识别。"
        db.commit()
        notify_agent_jobs_changed(tenant.id)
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


@router.get("/api/v1/agent-bridge/jobs/{job_id}/images/{image_index}")
def agent_get_job_image(
    job_id: int,
    image_index: int,
    auth=Depends(_resolve_agent_or_teacher),
    db: Session = Depends(get_db),
):
    """Scoped image download endpoint strictly bound to an authorized grade_submission/step_check job."""
    tenant, member, token_row = auth
    path, mime, _ = resolve_authorized_job_image(
        db, job_id, image_index, tenant=tenant, member=member, token_row=token_row
    )
    return Response(content=path.read_bytes(), media_type=mime)


@router.post("/api/v1/agent-bridge/jobs/{job_id}/retry")
def retry_workbench_job(
    job_id: int,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, member = ctx
    job = retry_agent_job(db, job_id, tenant=tenant, member=member)
    out = serialize_job(job)
    out["prompt"] = build_agent_prompt_for_job(job)
    return out


class ReleaseJobBody(BaseModel):
    reason: str = Field(default="", max_length=600)
    retryable: bool = True
    max_retries: int = Field(default=3, ge=1, le=10)


@router.post("/api/v1/agent-bridge/jobs/{job_id}/release")
def agent_release_job(
    job_id: int,
    body: ReleaseJobBody | None = None,
    auth=Depends(_resolve_agent_or_teacher),
    db: Session = Depends(get_db),
):
    tenant, member, token_row = auth
    job = release_agent_job(
        db,
        job_id,
        tenant=tenant,
        member=member,
        token_row=token_row,
        reason=(body.reason if body else ""),
        retryable=(body.retryable if body else True),
        max_retries=(body.max_retries if body else 3),
    )
    return serialize_job(job)


@router.post("/api/v1/agent-bridge/jobs/{job_id}/claim")
def agent_claim_job(
    job_id: int,
    prompt_mode: Literal["mcp", "worker"] = "mcp",
    auth=Depends(_resolve_agent_or_teacher),
    db: Session = Depends(get_db),
):
    tenant, member, token_row = auth
    job = claim_agent_job(db, job_id, tenant=tenant, member=member, token_row=token_row)
    out = serialize_job(job)
    out["prompt"] = build_agent_prompt_for_job(job, mode=prompt_mode)
    return out


@router.post("/api/v1/agent-bridge/jobs/{job_id}/submit")
def agent_submit_job(
    job_id: int,
    body: dict[str, Any],
    auth=Depends(_resolve_agent_or_teacher),
    db: Session = Depends(get_db),
):
    tenant, member, token_row = auth
    job = assert_job_access(db, db.get(AgentJob, job_id), tenant, member, token_row, write=True)
    agent_kind = token_row.agent_kind if token_row else str(body.get("agent_kind") or tenant.preferred_agent or "antigravity")
    if job.job_type == "ai_variant":
        return verify_and_apply_variant_job(
            db, job, body, tenant=tenant, member=member, agent_kind=agent_kind, token_row=token_row
        )
    if job.job_type == "grade_submission":
        return verify_and_apply_grading_job(
            db, job, body, tenant=tenant, member=member, agent_kind=agent_kind, token_row=token_row
        )
    if job.job_type == "review_hints":
        return verify_and_apply_review_hints_job(
            db, job, body, tenant=tenant, member=member, agent_kind=agent_kind, token_row=token_row
        )
    if job.job_type == "innovate_question":
        return verify_and_apply_innovate_job(
            db, job, body, tenant=tenant, member=member, agent_kind=agent_kind, token_row=token_row
        )
    if job.job_type == "distill_card":
        return verify_and_apply_distill_job(
            db, job, body, tenant=tenant, member=member, agent_kind=agent_kind, token_row=token_row
        )
    if job.job_type == "step_check":
        return verify_and_apply_step_check_job(
            db, job, body, tenant=tenant, member=member, agent_kind=agent_kind, token_row=token_row
        )
    raise HTTPException(422, f"未知任务类型：{job.job_type}")


# -------- Short-Lived One-Time Draft Export Download (No Bearer in URL) --------
@router.get("/api/v1/agent-bridge/draft-exports/{export_token}")
def download_one_time_draft_export(
    export_token: str,
    db: Session = Depends(get_db),
):
    """Redeem a single-use, 5-minute draft export ticket issued via MCP lixi_get_draft_export_url."""
    data, media_type, filename = consume_draft_export_ticket(db, export_token)
    return Response(
        content=data,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
        },
    )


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
@router.get("/mcp")
def mcp_streamable_http_get():
    """Per MCP 2025-03-26 Streamable HTTP: return 405 Method Not Allowed when server does not open an SSE stream."""
    return Response(status_code=405, headers={"Allow": "POST"})


@router.post("/mcp")
async def mcp_streamable_http(
    request: Request,
    auth=Depends(_resolve_agent_or_teacher),
    db: Session = Depends(get_db),
):
    tenant, member, token_row = auth
    request.state.tenant_id = tenant.id
    try:
        payload = await request.json()
    except Exception:
        return Response(
            content='{"jsonrpc":"2.0","id":null,"error":{"code":-32700,"message":"Parse error"}}',
            status_code=400,
            media_type="application/json",
        )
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


# -------- Tenant-Isolated Runtime Logs & Non-Destructive Self-Check --------
@router.get("/api/v1/system/logs")
def get_system_runtime_logs(
    request: Request,
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO",
    category: str | None = None,
    q: str | None = None,
    limit: int = 60,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
):
    """Return redacted, tenant-isolated runtime diagnostics & error logs for teachers and owners."""
    tenant, member = ctx
    request.state.tenant_id = tenant.id
    snap = query_runtime_logs(
        tenant_id=tenant.id,
        include_system=(member.role == "owner"),
        min_level=level,
        category=category,
        query=q,
        limit=limit,
    )
    return {**snap, "can_clear": member.role == "owner"}


@router.get("/api/v1/system/logs/stream")
async def stream_system_runtime_logs(
    request: Request,
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO",
    category: str | None = None,
    q: str | None = None,
    limit: int = 80,
    once: bool = False,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
):
    """Real-time SSE stream of redacted, strictly tenant-isolated runtime diagnostics & error logs."""
    tenant, member = ctx
    tenant_id = int(tenant.id)
    include_system = member.role == "owner"
    can_clear = member.role == "owner"
    request.state.tenant_id = tenant_id

    async def _gen():
        loop = asyncio.get_running_loop()
        queue = subscribe_runtime_logs(loop, maxsize=200)
        try:
            snap = query_runtime_logs(
                tenant_id=tenant_id,
                include_system=include_system,
                min_level=level,
                category=category,
                query=q,
                limit=limit,
            )
            payload = {**snap, "can_clear": can_clear}
            yield f"event: snapshot\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
            if once:
                return
            while True:
                if await request.is_disconnected():
                    break
                try:
                    entry = await asyncio.wait_for(queue.get(), timeout=20.0)
                    if entry_matches_filters(
                        entry,
                        tenant_id=tenant_id,
                        include_system=include_system,
                        min_level=level,
                        category=category,
                        query=q,
                    ):
                        yield f"event: log\ndata: {json.dumps(entry, ensure_ascii=False)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            unsubscribe_runtime_logs(loop, queue)

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.delete("/api/v1/system/logs")
def clear_system_runtime_logs(
    request: Request,
    ctx: tuple[Tenant, TenantMembership] = Depends(owner),
):
    """Clear in-memory runtime logs for the current workspace (owner-only; disk JSONL audit trail preserved)."""
    tenant, _ = ctx
    request.state.tenant_id = tenant.id
    removed = clear_memory_logs(tenant_id=tenant.id)
    return {"ok": True, "removed": removed}


class SelfCheckBody(BaseModel):
    include_bank_check: bool = True


@router.post("/api/v1/system/self-check")
def run_system_self_check_endpoint(
    request: Request,
    body: SelfCheckBody | None = None,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    """Run read-only live self-check covering DB, 252 KG, judgment engine, OMR/layout, bank, bridge, and logs."""
    tenant, member = ctx
    request.state.tenant_id = tenant.id
    include_bank = body.include_bank_check if body is not None else True
    return run_non_destructive_self_check(
        db,
        tenant=tenant,
        member=member,
        include_bank_check=include_bank,
    )


# -------- Managed Desktop / Local Resident Worker Host (Owner-Only) --------
class ManagedWorkerStartBody(BaseModel):
    runner: Literal["codex", "gemini", "claude", "exec"] = "codex"
    exec_cmd: str = Field(default="", max_length=300)
    subjects: list[SubjectType] | None = None
    interval: float = Field(default=3.0, ge=1.0, le=60.0)
    max_retries: int = Field(default=3, ge=1, le=10)


@router.get("/api/v1/agent-bridge/worker/status")
def managed_worker_status_endpoint(
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
):
    tenant, member = ctx
    return get_managed_worker_status(tenant.id, can_control=(member.role == "owner"), tenant=tenant)


@router.post("/api/v1/agent-bridge/worker/start")
def managed_worker_start_endpoint(
    request: Request,
    body: ManagedWorkerStartBody,
    ctx: tuple[Tenant, TenantMembership] = Depends(owner),
    db: Session = Depends(get_db),
):
    tenant, member = ctx
    base_url = str(request.base_url).rstrip("/")
    return start_managed_worker(
        db,
        tenant=tenant,
        member=member,
        base_url=base_url,
        runner=body.runner,
        exec_cmd=body.exec_cmd,
        subjects=body.subjects,
        interval=body.interval,
        max_retries=body.max_retries,
    )


@router.post("/api/v1/agent-bridge/worker/stop")
def managed_worker_stop_endpoint(
    ctx: tuple[Tenant, TenantMembership] = Depends(owner),
    db: Session = Depends(get_db),
):
    tenant, _ = ctx
    return stop_managed_worker(db, tenant_id=tenant.id, can_control=True, tenant=tenant)
