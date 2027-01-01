import type {
  Classroom,
  KnowledgeGraph,
  StageType,
  Student,
  StudentDiagnosisReport,
  StudentPanorama,
  SubjectType,
  SubmissionDetail,
  SubmissionListItem,
  TeacherDashboard,
  TextbookExperiment,
  UserProfile,
} from '../types'
import type { KnowledgeCardData, Paper } from '../features/exam-studio/models'
import type { BuildInfoData } from '../desktop/AboutModal'
import { hasNativeWebView, markPendingDownload, recordWebExport } from '../desktop/bridge'

const TOKEN_KEY = 'lixi_access_token'
const TENANT_KEY = 'lixi_tenant_id'

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

export function setStoredToken(token: string | null) {
  if (token) localStorage.setItem(TOKEN_KEY, token)
  else localStorage.removeItem(TOKEN_KEY)
}

export function getStoredTenantId(): number | null {
  const v = localStorage.getItem(TENANT_KEY)
  return v ? Number(v) : null
}

export function setStoredTenantId(id: number | null) {
  if (id !== null) localStorage.setItem(TENANT_KEY, String(id))
  else localStorage.removeItem(TENANT_KEY)
}

export class ApiError extends Error {
  readonly status: number
  readonly data?: Record<string, unknown>

  constructor(status: number, message: string, data?: Record<string, unknown>) {
    super(message)
    this.status = status
    this.data = data
  }
}

export async function authorized(path: string, init: RequestInit = {}): Promise<Response> {
  const token = getStoredToken()
  const tenantId = getStoredTenantId()
  const headers = new Headers(init.headers || {})

  if (sessionStorage.portal) headers.set('X-Portal', sessionStorage.portal)
  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }
  if (tenantId !== null) {
    headers.set('X-Tenant-Id', String(tenantId))
  }
  if (!(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  const res = await fetch(path, { ...init, headers })
  if (!res.ok) {
    let detail = `请求失败 (${res.status})`
    let detailData: Record<string, unknown> | undefined
    try {
      const err = await res.json()
      if (Array.isArray(err.detail)) {
        const issue = err.detail[0]
        const num = issue?.loc?.[1] === 'items' ? Number(issue.loc[2]) + 1 : 0
        const message = String(issue?.msg || '').replace(/^Value error, /, '')
        detail =
          (num ? '第 ' + num + ' 题 · ' : '') +
          (/[一-龥]/.test(message) ? message : '请检查必填项、格式和长度')
      } else if (err.detail && typeof err.detail === 'object') {
        detailData = err.detail as Record<string, unknown>
        detail = String(detailData.message || detailData.detail || detail)
      } else if (typeof err.detail === 'string' && err.detail) {
        detail = err.detail
      }
    } catch {
      // ignore
    }
    throw new ApiError(res.status, res.status === 403 ? '当前账号无权访问。' + detail : detail, detailData)
  }
  return res
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  return (await authorized(path, init)).json()
}

export function action<T = unknown>(path: string, data?: unknown, method = 'POST') {
  return request<T>('/api/v1' + path, {
    method,
    body: data instanceof FormData ? data : JSON.stringify(data),
  })
}

export async function download(
  path: string,
  name: string,
  meta?: { kind?: string; layout?: string; spacing?: string; paperId?: number; paperMode?: string; paperTitle?: string },
) {
  const res = await authorized('/api/v1' + path)
  const blob = await res.blob()
  if (hasNativeWebView()) {
    markPendingDownload({
      kind: meta?.kind || 'file',
      layout: meta?.layout,
      spacing: meta?.spacing,
      paperId: meta?.paperId,
      paperMode: meta?.paperMode,
      paperTitle: meta?.paperTitle,
      fileName: name,
    })
  }
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = name
  a.click()
  if (!hasNativeWebView()) {
    recordWebExport({
      fileName: name,
      kind: meta?.kind || 'file',
      layout: meta?.layout,
      spacing: meta?.spacing,
      paperId: meta?.paperId,
      paperMode: meta?.paperMode,
      paperTitle: meta?.paperTitle,
      state: 'completed',
    })
  }
  setTimeout(() => URL.revokeObjectURL(a.href), 30000)
}

export const api = {
  login: (phone_or_email: string, password: string) =>
    request<{ access_token: string; user: UserProfile }>('/api/v1/auth/login', {
      method: 'POST',
      body: JSON.stringify({ phone_or_email, password }),
    }),

  register: (payload: {
    phone_or_email: string
    full_name: string
    password: string
    portal: 'teacher' | 'parent'
    tenant_name?: string
    tenant_type?: 'tutor' | 'school'
  }) =>
    request<{ access_token: string; user: UserProfile }>('/api/v1/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  me: () => request<UserProfile>('/api/v1/auth/me'),

  getAISettings: () =>
    request<{
      ai_execution_mode?: 'agent_first' | 'agent_only' | 'api_first'
      preferred_agent?: string
      calls: number
      limit: number
      pages: number
      has_api_key: boolean
      provider_id: string
      effective_base_url: string
      effective_model: string
      tenant_base_url: string | null
      tenant_model: string | null
      providers: {
        id: string
        name: string
        base_url: string
        default_model: string
        suggested_models: string[]
        has_api_key: boolean
        key_env_hint: string
        supports_vision: boolean
        note: string
      }[]
      fallback_demo_enabled: boolean
      local_ocr?: { configured: boolean; provider: string; endpoint: string | null }
    }>('/api/v1/system/ai-settings'),

  getAIModels: (providerId?: string) =>
    request<{
      provider_id: string
      provider_name: string
      base_url: string
      source: 'live' | 'preset'
      has_api_key: boolean
      models: { id: string; label: string; vision: boolean; recommended: boolean }[]
      message: string
    }>(
      '/api/v1/system/ai-models' + (providerId ? '?provider_id=' + encodeURIComponent(providerId) : ''),
    ),

  updateAISettings: (payload: { provider_id?: string; vision_base_url?: string; vision_model?: string }) =>
    request('/api/v1/system/ai-settings', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  testVision: (
    payload?: { provider_id?: string; vision_base_url?: string; vision_model?: string },
    opts?: { forceApi?: boolean },
  ) =>
    request<{ ok: boolean; mode?: string; base_url?: string; model?: string; message: string }>(
      `/api/v1/system/test-vision${opts?.forceApi ? '?force_api=true' : ''}`,
      {
        method: 'POST',
        ...(payload ? { body: JSON.stringify(payload) } : {}),
      },
    ),

  getKnowledgeGraph: (stage: StageType, subject: SubjectType) =>
    request<KnowledgeGraph>(`/api/v1/knowledge-graph?stage=${stage}&subject=${subject}`),
  getKnowledgeCard: (nodeId: number) =>
    request<{
      node_id: number
      code: string
      name: string
      stage: StageType
      subject: SubjectType
      card: KnowledgeCardData | null
    }>(`/api/v1/knowledge/cards/${nodeId}`),
  getKnowledgeExperiments: (stage: StageType, subject: SubjectType) =>
    request<{ stage: string; subject: string; count: number; items: TextbookExperiment[] }>(
      `/api/v1/knowledge/experiments?stage=${stage}&subject=${subject}`,
    ),

  listPrivateBank: (params: { subject?: SubjectType; stage?: StageType; innovation_only?: boolean; q?: string; offset?: number }) => {
    const sp = new URLSearchParams()
    if (params.subject) sp.set('subject', params.subject)
    if (params.stage) sp.set('stage', params.stage)
    if (params.offset) sp.set('offset', String(params.offset))
    if (params.innovation_only) sp.set('innovation_only', 'true')
    if (params.q) sp.set('q', params.q)
    return request<{ count: number; items: Record<string, unknown>[] }>(`/api/v1/my-bank?${sp.toString()}`)
  },
  saveToPrivateBank: (payload: Record<string, unknown>) =>
    request<Record<string, unknown>>('/api/v1/my-bank', { method: 'POST', body: JSON.stringify(payload) }),
  updatePrivateBankItem: (
    id: number,
    payload: { node_id?: number; title?: string; stem?: string; points?: number; key?: string; solution?: string; shared_in_tenant?: boolean },
  ) =>
    request<Record<string, unknown>>(`/api/v1/my-bank/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  deletePrivateBankItem: (id: number) =>
    request<{ ok: boolean }>(`/api/v1/my-bank/${id}`, { method: 'DELETE' }),
  aiInnovateQuestion: (
    payload: {
      node_id: number
      background_material: string
      innovation_type: 'new_definition' | 'tech_context' | 'open_ended' | 'lab_innovation' | 'cross_discipline'
      save_to_bank?: boolean
      auto_save_on_fallback?: boolean
    },
    signal?: AbortSignal,
  ) =>
    request<{
      item: Record<string, unknown> | null
      bank_item_id?: number | null
      saved_id?: number | null
      verified?: boolean
      needs_teacher_review?: boolean
      is_fallback?: boolean
      fallback_reason?: string
      verify_error?: string
      node_matched?: boolean
      type_matched?: boolean
      source_node_code?: string
      requires_confirmation?: boolean
      agent_queued?: boolean
      agent_job?: {
        id: number
        status: 'pending' | 'claimed' | 'completed' | 'cancelled'
        target_agent: string
        target_agent_name: string
        prompt: string
        result: Record<string, unknown> | null
      } | null
    }>('/api/v1/my-bank/ai-innovate', {
      method: 'POST',
      body: JSON.stringify(payload),
      signal,
    }),
  preflightCheckPaper: (id: number, days = 30, isDraft = false) =>
    request<{
      paper_id: number
      draft_id?: number | null
      item_count: number
      duplicate_count: number
      duplicate_indices: number[]
      innovation_count: number
      innovation_ratio: number
      figure_count: number
      avg_reading_chars: number
      health_score: number
      warnings: string[]
    }>('/api/v1/papers/preflight-check', {
      method: 'POST',
      body: JSON.stringify(isDraft ? { draft_id: id, days } : { paper_id: id, days }),
    }),
  aiPregradeSubmission: (submissionId: number, mode: 'checklist' | 'model') =>
    request<{
      mode?: 'checklist' | 'model' | 'agent'
      agent_queued?: boolean
      agent_job?: {
        id: number
        status: 'pending' | 'claimed' | 'completed' | 'cancelled'
        target_agent: string
        target_agent_name: string
        prompt: string
        result: Record<string, unknown> | null
      } | null
      suggestions: Record<number, string[]>
      pregraded_questions: number
      flagged_steps: number
      submission: SubmissionDetail
    }>(
      `/api/v1/submissions/${submissionId}/ai-pregrade?mode=${mode}`,
      { method: 'POST' },
    ),

  listClassrooms: () => request<Classroom[]>('/api/v1/classrooms'),
  createClassroom: (payload: {
    name: string
    stage: StageType
    grade_label: string
    mode: 'tutor_group' | 'school_class'
  }) =>
    request<Classroom>('/api/v1/classrooms', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  listStudents: (params?: { classroom_id?: number; stage?: StageType }) => {
    const qs = new URLSearchParams()
    if (params?.classroom_id) qs.set('classroom_id', String(params.classroom_id))
    if (params?.stage) qs.set('stage', params.stage)
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return request<Student[]>(`/api/v1/students${suffix}`)
  },

  createStudent: (payload: {
    name: string
    classroom_id?: number | null
    student_no?: string
    stage: StageType
    grade_label: string
    notes?: string
  }) =>
    request<Student>('/api/v1/students', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  listParentStudents: () => request<Student[]>('/api/v1/parent/students'),
  bindStudent: (bind_code: string, relation_label = '家长') =>
    request<Student>('/api/v1/parent/bind', {
      method: 'POST',
      body: JSON.stringify({ bind_code, relation_label }),
    }),

  uploadSubmission: (formData: FormData) =>
    request<SubmissionDetail>('/api/v1/submissions/upload', {
      method: 'POST',
      body: formData,
    }),

  listSubmissions: (params?: { subject?: SubjectType; student_id?: number; status_filter?: string }) => {
    const qs = new URLSearchParams()
    if (params?.subject) qs.set('subject', params.subject)
    if (params?.student_id) qs.set('student_id', String(params.student_id))
    if (params?.status_filter) qs.set('status_filter', params.status_filter)
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return request<SubmissionListItem[]>(`/api/v1/submissions${suffix}`)
  },

  getSubmissionDetail: (id: number) => request<SubmissionDetail>(`/api/v1/submissions/${id}`),

  transitionSubmission: (sub: SubmissionDetail, kind: 'withdraw' | 'reopen' | 'repair-rubric', reason: string) =>
    request<{status: string}>('/api/v1/submissions/' + sub.id + '/transition/' + kind, {
      method: 'POST', body: JSON.stringify({expected_review_version: sub.review_version, reason}),
    }),

  reviewSubmission: (
    id: number,
    payload: {
      expected_review_version: string
      questions: {
        id: number
        appeal_id?: number | null
        obtained_score: number
        max_score: number
        is_correct: boolean
        error_type: string | null
        ai_analysis?: string | null
        teacher_note?: string | null
        resolution_action?: 'corrected' | 'confirmed_original' | null
        resolution_reason?: string | null
        knowledge_node_ids: number[]
        marks?: { status: string; evidence: string }[]
        teacher_verified: boolean
      }[]
      confirm: boolean
      confirm_question_ids?: number[]
      confirm_total_max_adjustment?: boolean
      adjusted_total_max?: number
      adjustment_reason?: string
    },
  ) =>
    request<SubmissionDetail>(`/api/v1/submissions/${id}/review`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  getTeacherDashboard: (params: { subject: SubjectType; stage?: StageType; classroom_id?: number }) => {
    const qs = new URLSearchParams({ subject: params.subject })
    if (params.stage) qs.set('stage', params.stage)
    if (params.classroom_id) qs.set('classroom_id', String(params.classroom_id))
    return request<TeacherDashboard>(`/api/v1/analytics/dashboard?${qs.toString()}`)
  },

  getStudentDiagnosis: (studentId: number, subject: SubjectType) =>
    request<StudentDiagnosisReport>(`/api/v1/analytics/students/${studentId}?subject=${subject}`),

  getStudentPanorama: (studentId: number) =>
    request<StudentPanorama>(`/api/v1/analytics/students/${studentId}/panorama`),

  getTeacherProfile: () =>
    request<{ user_id: number; subjects: SubjectType[]; stages: StageType[]; bio: string }>('/api/v1/teacher/profile'),

  updateTeacherProfile: (payload: { subjects: SubjectType[]; stages: StageType[]; bio: string }) =>
    request<{ ok: boolean; subjects: SubjectType[]; stages: StageType[]; bio: string }>('/api/v1/teacher/profile', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  getTenantCompliance: () =>
    request<{ tenant_id: number; can_edit: boolean; show_ranking_to_family: boolean }>('/api/v1/tenant/compliance'),

  updateTenantCompliance: (show_ranking_to_family: boolean) =>
    request<{ ok: boolean; show_ranking_to_family: boolean }>('/api/v1/tenant/compliance', {
      method: 'PUT',
      body: JSON.stringify({ show_ranking_to_family }),
    }),

  getClassroomJoinCode: (cid: number) =>
    request<{ classroom_id: number; classroom_name: string; join_code: string }>(`/api/v1/classrooms/${cid}/join-code`),

  requestJoinClassroom: (payload: { join_code: string; student_name: string; student_no?: string }) =>
    request<{ id: number; classroom_id: number; classroom_name: string; student_name: string; status: string }>(
      '/api/v1/classrooms/join',
      { method: 'POST', body: JSON.stringify(payload) },
    ),

  listClassJoinRequests: () =>
    request<
      {
        id: number
        classroom_id: number
        classroom_name: string
        student_name: string
        student_no?: string
        status: string
        created_at: string
      }[]
    >('/api/v1/classrooms/join-requests'),

  reviewClassJoinRequest: (reqId: number, approve: boolean) =>
    request<{ ok: boolean; status: string; student_id?: number; sid?: string }>(
      `/api/v1/classrooms/join-requests/${reqId}`,
      { method: 'PUT', body: JSON.stringify({ approve }) },
    ),

  gradeStepPhoto: (pid: number, itemIndex: number, file: File) => {
    const fd = new FormData()
    fd.append('item_index', String(itemIndex))
    fd.append('file', file)
    return request<{
      provider: string
      auto_graded?: boolean
      agent_queued?: boolean
      agent_job?: {
        id: number
        status: 'pending' | 'claimed' | 'completed' | 'cancelled'
        target_agent: string
        target_agent_name: string
        prompt: string
      } | null
      student_steps_summary: string
      hits: { name: string; points: number; status: 'hit' | 'partial' | 'miss' | 'pending'; evidence: string }[]
      earned_score: number | null
      max_score: number
      coaching_tip: string
    }>(`/api/v1/papers/${pid}/grade-step-photo`, { method: 'POST', body: fd })
  },

  getStepCheckJob: (pid: number, jobId: number) =>
    request<{
      id: number
      status: 'pending' | 'claimed' | 'completed' | 'cancelled'
      result: {
        provider: string
        auto_graded?: boolean
        student_steps_summary: string
        hits: { name: string; points: number; status: 'hit' | 'partial' | 'miss' | 'pending'; evidence: string }[]
        earned_score: number | null
        max_score: number
        coaching_tip: string
      } | null
    }>(`/api/v1/papers/${pid}/step-check-jobs/${jobId}`),

  // --- Desktop Upgrade: Build Info, Paper Recovery, Workspace, Tasks, Presentation & Maintenance ---

  getBuildInfo: () => request<BuildInfoData>('/api/v1/system/build-info'),

  getPaper: (pid: number) => request<Paper>(`/api/v1/papers/${pid}`),

  getPaperDraft: (pid: number) => request<Paper>(`/api/v1/paper-drafts/${pid}`),

  deletePaperDraft: (pid: number) =>
    request<{ deleted: boolean; id: number }>(`/api/v1/paper-drafts/${pid}`, {
      method: 'DELETE',
    }),

  clonePaperToDraft: (pid: number, isDraft: boolean) =>
    request<Paper>(isDraft ? `/api/v1/paper-drafts/${pid}/clone-draft` : `/api/v1/papers/${pid}/clone-draft`, {
      method: 'POST',
    }),

  getPresentation: (pid: number, isDraft: boolean) =>
    request<{
      id: number
      mode: string
      title: string
      subject: SubjectType
      stage: StageType
      revision: number
      items: {
        index: number
        section: string
        stem: string
        choices: string[]
        figure_svg: string | null
        figure_caption: string
        sub_questions: { label: string; prompt: string }[]
        scaffolding_hints: string[]
        points: number
        module: string
        name: string
      }[]
    }>(isDraft ? `/api/v1/paper-drafts/${pid}/presentation` : `/api/v1/papers/${pid}/presentation`),

  getWorkspaceState: () =>
    request<{
      open_tabs: Record<string, unknown>[]
      active_tab_key: string
      recent_docs: Record<string, unknown>[]
      updated_at: string | null
    }>('/api/v1/workspace/state'),

  saveWorkspaceState: (payload: {
    open_tabs: Record<string, unknown>[]
    active_tab_key: string
    recent_docs: Record<string, unknown>[]
  }) =>
    request<{ ok: boolean; updated_at: string }>('/api/v1/workspace/state', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  listCheckpoints: (docType?: string) =>
    request<
      {
        id: number
        doc_type: string
        resource_key: string
        subject: string
        stage: string
        title: string
        base_revision: number
        checkpoint_version: number
        version_enforced?: boolean
        payload: Record<string, unknown>
        updated_at: string | null
      }[]
    >('/api/v1/workspace/checkpoints' + (docType ? '?doc_type=' + encodeURIComponent(docType) : '')),

  getCheckpoint: (docType: 'template_draft' | 'review_draft' | 'paper_edit', resourceKey: string) =>
    request<{
      exists: boolean
      is_deleted: boolean
      id?: number
      doc_type: string
      resource_key: string
      subject?: string
      stage?: string
      title?: string
      base_revision?: number
      checkpoint_version: number
      version_enforced: boolean
      payload: Record<string, unknown> | null
      updated_at: string | null
    }>(`/api/v1/workspace/checkpoints/${docType}/${encodeURIComponent(resourceKey)}`),

  saveCheckpoint: (
    docType: 'template_draft' | 'review_draft' | 'paper_edit',
    resourceKey: string,
    payload: {
      subject: string
      stage: string
      title: string
      base_revision?: number
      expected_checkpoint_version?: number
      operation_id?: string
      save_conflict_copy?: boolean
      payload: Record<string, unknown>
    },
  ) =>
    request<{
      ok: boolean
      id: number
      doc_type: string
      resource_key: string
      checkpoint_version: number
      version_enforced: boolean
      updated_at: string
    }>(
      `/api/v1/workspace/checkpoints/${docType}/${encodeURIComponent(resourceKey)}`,
      {
        method: 'PUT',
        body: JSON.stringify(payload),
      },
    ),

  deleteCheckpoint: (
    docType: 'template_draft' | 'review_draft' | 'paper_edit',
    resourceKey: string,
    opts?: { expected_checkpoint_version?: number; operation_id?: string },
  ) => {
    const qs = new URLSearchParams()
    if (opts?.expected_checkpoint_version != null) {
      qs.set('expected_checkpoint_version', String(opts.expected_checkpoint_version))
    }
    if (opts?.operation_id) qs.set('operation_id', opts.operation_id)
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return request<{ ok: boolean; checkpoint_version?: number; is_deleted?: boolean }>(
      `/api/v1/workspace/checkpoints/${docType}/${encodeURIComponent(resourceKey)}${suffix}`,
      { method: 'DELETE' },
    )
  },

  listCheckpointConflicts: (docType?: string, resourceKey?: string) => {
    const qs = new URLSearchParams()
    if (docType) qs.set('doc_type', docType)
    if (resourceKey) qs.set('resource_key', resourceKey)
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return request<
      {
        id: number
        doc_type: string
        resource_key: string
        subject: string
        stage: string
        title: string
        base_checkpoint_version: number
        server_checkpoint_version: number
        base_revision: number
        operation_id: string
        payload: Record<string, unknown>
        created_at: string | null
      }[]
    >(`/api/v1/workspace/checkpoint-conflicts${suffix}`)
  },

  deleteCheckpointConflict: (conflictId: number) =>
    request<{ ok: boolean }>(`/api/v1/workspace/checkpoint-conflicts/${conflictId}`, { method: 'DELETE' }),

  listTasks: (subject?: string) =>
    request<
      {
        id: number
        task_type: 'batch_grading' | 'class_export' | 'backup'
        subject: string
        title: string
        operation_id: string
        provider_id: string
        model_name: string
        status: 'queued' | 'running' | 'partial' | 'succeeded' | 'failed' | 'cancelled' | 'needs_check'
        total_count: number
        done_count: number
        failed_count: number
        items: {
          key: string
          label: string
          student_id?: number | null
          submission_id?: number | null
          status: 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled' | 'needs_check'
          error: string
          attempts: number
        }[]
        error_summary: string
        created_at: string | null
        updated_at: string | null
      }[]
    >('/api/v1/tasks' + (subject ? '?subject=' + encodeURIComponent(subject) : '')),

  createTask: (payload: {
    task_type: 'batch_grading' | 'class_export' | 'backup'
    subject?: string
    title: string
    operation_id?: string
    provider_id?: string
    model_name?: string
    items: {
      key: string
      label: string
      student_id?: number | null
      submission_id?: number | null
      status?: 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled' | 'needs_check'
      error?: string
      attempts?: number
    }[]
  }) =>
    request<{ id: number; operation_id: string; status: string }>('/api/v1/tasks', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  updateTask: (
    taskId: number,
    payload: {
      status?: 'queued' | 'running' | 'partial' | 'succeeded' | 'failed' | 'cancelled' | 'needs_check'
      items?: {
        key: string
        label: string
        student_id?: number | null
        submission_id?: number | null
        status: 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled' | 'needs_check'
        error: string
        attempts: number
      }[]
      error_summary?: string
    },
  ) =>
    request<{ id: number; status: string }>(`/api/v1/tasks/${taskId}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  retryFailedTask: (taskId: number) =>
    request<{
      ok: boolean
      retried_keys: string[]
      task?: {
        id: number
        task_type: 'batch_grading' | 'class_export' | 'backup'
        subject: string
        title: string
        operation_id: string
        provider_id: string
        model_name: string
        status: 'queued' | 'running' | 'partial' | 'succeeded' | 'failed' | 'cancelled' | 'needs_check'
        total_count: number
        done_count: number
        failed_count: number
        items: {
          key: string
          label: string
          student_id?: number | null
          submission_id?: number | null
          status: 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled' | 'needs_check'
          error: string
          attempts: number
        }[]
        error_summary: string
        created_at: string | null
        updated_at: string | null
      }
    }>(`/api/v1/tasks/${taskId}/retry-failed`, {
      method: 'POST',
    }),

  cancelTask: (taskId: number) =>
    request<{ ok: boolean }>(`/api/v1/tasks/${taskId}/cancel`, { method: 'POST' }),

  getStorageInfo: () =>
    request<{
      build: BuildInfoData
      data_location_label: string
      db_bytes: number
      upload_count: number
      upload_bytes: number
      free_disk_bytes: number
      total_disk_bytes: number
      backup_count: number
      latest_backup: {
        backup_id: string
        kind: string
        created_at: string
        product_version: string
        schema_version: number | null
        db_bytes: number
        upload_count: number
        upload_bytes: number
        verified: boolean
        excludes_secrets: boolean
      } | null
      backups: {
        backup_id: string
        kind: string
        created_at: string
        product_version: string
        schema_version: number | null
        db_bytes: number
        upload_count: number
        upload_bytes: number
        verified: boolean
        excludes_secrets: boolean
      }[]
      scope_notice: string
    }>('/api/v1/system/storage-info'),

  createBackup: () =>
    request<{
      ok: boolean
      backup: {
        backup_id: string
        created_at: string
        db_bytes: number
        upload_count: number
      }
    }>('/api/v1/system/backups', { method: 'POST' }),

  verifyBackup: (backupId: string) =>
    request<{
      backup_id: string
      ok: boolean
      db_integrity_ok: boolean
      checked_upload_files: number
      schema_version: number | null
      issues: string[]
      verified_in_isolation: boolean
    }>(`/api/v1/system/backups/${encodeURIComponent(backupId)}/verify`, { method: 'POST' }),

  getDiagnostics: () =>
    request<{
      generated_at: string
      redacted: boolean
      excludes: string[]
      build: BuildInfoData
      runtime: Record<string, string>
      table_counts: Record<string, number>
      recent_action_categories: { action: string; at: string | null }[]
    }>('/api/v1/system/diagnostics'),

  getAgentBridgeConfig: () =>
    request<{
      ai_execution_mode: 'agent_first' | 'agent_only' | 'api_first'
      preferred_agent: string
      preferred_agent_name: string
      vision_agent: string
      vision_agent_effective: string
      vision_agent_name: string
      reasoning_agent: string
      reasoning_agent_effective: string
      reasoning_agent_name: string
      prompt_versions?: Record<string, string>
      global_routing_active: boolean
      routing_matrix: {
        id: string
        label: string
        module: string
        job_type: string
        route: 'agent' | 'api_fallback' | 'unconfigured'
        target_label: string
        target_agent: string
      }[]
      local_clis: Record<string, boolean>
      agent_catalog: {
        id: string
        name: string
        protocol: string
        protocols: string[]
        supports_vision: boolean
        supports_side_pane: boolean
        recommended_for: string
      }[]
      tokens: {
        id: number
        agent_kind: string
        agent_name: string
        label: string
        token_prefix: string
        subjects: SubjectType[]
        can_write: boolean
        revoked: boolean
        online: boolean
        last_seen_at: string | null
        created_at: string | null
      }[]
      configured_agent_kinds?: string[]
      online_agent_kinds?: string[]
      connected_agent_kinds: string[]
      pending_jobs_count: number
      mcp_tool_count?: number
      inbound_tools_ready?: boolean
      setup_snippets: Record<string, { title: string; format: string; snippet: string }>
      endpoints: {
        mcp_http: string
        openapi_plugin: string
        tools_schema: string
      }
    }>('/api/v1/agent-bridge/config'),

  updateAgentBridgeConfig: (payload: {
    ai_execution_mode: 'agent_first' | 'agent_only' | 'api_first'
    preferred_agent: string
    vision_agent?: string
    reasoning_agent?: string
  }) =>
    request<{
      ai_execution_mode: 'agent_first' | 'agent_only' | 'api_first'
      preferred_agent: string
      preferred_agent_name: string
      vision_agent: string
      vision_agent_effective: string
      vision_agent_name: string
      reasoning_agent: string
      reasoning_agent_effective: string
      reasoning_agent_name: string
    }>('/api/v1/agent-bridge/config', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  issueAgentToken: (payload: {
    agent_kind: string
    label?: string
    subjects?: SubjectType[]
    can_write?: boolean
  }) =>
    request<{
      id: number
      agent_kind: string
      agent_name: string
      label: string
      token_prefix: string
      subjects: SubjectType[]
      can_write: boolean
      revoked: boolean
      online: boolean
      last_seen_at: string | null
      created_at: string | null
      token: string
      notice: string
    }>('/api/v1/agent-bridge/tokens', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  revokeAgentToken: (tokenId: number) =>
    request<{ id: number; revoked: boolean }>(`/api/v1/agent-bridge/tokens/${tokenId}`, {
      method: 'DELETE',
    }),

  listAgentJobs: (status: 'pending' | 'claimed' | 'completed' | 'rejected' | 'cancelled' | 'all' = 'all', limit = 30, resource?: {kind: 'draft' | 'paper'; id: number}) =>
    request<
      {
        id: number
        tenant_id: number
        subject: string
        job_type: 'ai_variant' | 'grade_submission' | 'review_hints' | 'innovate_question' | 'step_check' | 'distill_card'
        target_agent: string
        target_agent_name: string
        status: 'pending' | 'claimed' | 'completed' | 'rejected' | 'cancelled'
        claimed_by_agent: string | null
        retry_count?: number
        resource_kind: string
        resource_id: number | null
        slot_index: number | null
        expected_revision: number | null
        payload: Record<string, unknown>
        result: Record<string, unknown> | null
        validation_error: string
        prompt: string
        created_at: string | null
        updated_at: string | null
        completed_at: string | null
      }[]
    >('/api/v1/agent-bridge/jobs?status=' + status + '&limit=' + limit +
      (resource ? '&resource_kind=' + resource.kind + '&resource_id=' + resource.id : '')),

  getAgentJob: (jobId: number) =>
    request<{
      id: number
      tenant_id: number
      subject: string
      job_type: 'ai_variant' | 'grade_submission' | 'review_hints' | 'innovate_question' | 'step_check' | 'distill_card'
      target_agent: string
      target_agent_name: string
      status: 'pending' | 'claimed' | 'completed' | 'rejected' | 'cancelled'
      claimed_by_agent: string | null
      retry_count?: number
      resource_kind: string
      resource_id: number | null
      slot_index: number | null
      expected_revision: number | null
      payload: Record<string, unknown>
      result: Record<string, unknown> | null
      validation_error: string
      prompt: string
      created_at: string | null
      updated_at: string | null
      completed_at: string | null
    }>(`/api/v1/agent-bridge/jobs/${jobId}`),

  createAgentJob: (payload: {
    job_type: 'ai_variant' | 'grade_submission' | 'review_hints' | 'innovate_question' | 'step_check' | 'distill_card'
    target_agent?: string
    subject?: SubjectType
    resource_kind?: 'draft' | 'paper' | 'submission' | 'node' | ''
    resource_id?: number
    slot_index?: number
    expected_revision?: number
    extra_instructions?: string
  }) =>
    request<{
      id: number
      tenant_id: number
      subject: string
      job_type: 'ai_variant' | 'grade_submission' | 'review_hints' | 'innovate_question' | 'step_check' | 'distill_card'
      target_agent: string
      target_agent_name: string
      status: 'pending' | 'claimed' | 'completed' | 'cancelled'
      claimed_by_agent: string | null
      resource_kind: string
      resource_id: number | null
      slot_index: number | null
      expected_revision: number | null
      payload: Record<string, unknown>
      result: Record<string, unknown> | null
      validation_error: string
      prompt: string
      created_at: string | null
      updated_at: string | null
      completed_at: string | null
    }>('/api/v1/agent-bridge/jobs', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  cancelAgentJob: (jobId: number) =>
    request<{ id: number; status: string }>(`/api/v1/agent-bridge/jobs/${jobId}/cancel`, {
      method: 'POST',
    }),

  retryAgentJob: (jobId: number) =>
    request<{ id: number; status: string }>(`/api/v1/agent-bridge/jobs/${jobId}/retry`, {
      method: 'POST',
    }),

  approveAgentJob: (jobId: number, expectedRevision?: number) =>
    request<{ job: Record<string, unknown>; paper: import('../features/exam-studio/models').Paper }>(
      `/api/v1/agent-bridge/jobs/${jobId}/approve`,
      {
        method: 'POST',
        body: JSON.stringify(expectedRevision != null ? { expected_revision: expectedRevision } : {}),
      },
    ),

  approvePaperItemReview: (paperPath: string, itemRef: string, expectedRevision?: number) => {
    const qs = expectedRevision != null ? `?expected_revision=${expectedRevision}` : ''
    return request<import('../features/exam-studio/models').Paper>(
      `/api/v1${paperPath}/items/${encodeURIComponent(itemRef)}/approve-review${qs}`,
      { method: 'POST' },
    )
  },

  getSystemLogs: (params?: {
    level?: 'DEBUG' | 'INFO' | 'WARNING' | 'ERROR'
    category?: string
    q?: string
    limit?: number
  }) => {
    const qs = new URLSearchParams()
    if (params?.level) qs.set('level', params.level)
    if (params?.category && params.category !== 'all') qs.set('category', params.category)
    if (params?.q?.trim()) qs.set('q', params.q.trim())
    if (params?.limit) qs.set('limit', String(params.limit))
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return request<{
      items: {
        id: number
        ts: string
        level: 'DEBUG' | 'INFO' | 'WARNING' | 'ERROR' | 'CRITICAL'
        category: string
        event: string
        message: string
        tenant_id: number | null
        request_id: string | null
        status_code: number | null
        duration_ms: number | null
        path: string | null
        detail: string | null
      }[]
      returned: number
      error_count: number
      warning_count: number
      last_error: {
        id: number
        ts: string
        category: string
        event: string
        message: string
        path: string | null
      } | null
      categories: string[]
      log_file: string
      can_clear: boolean
    }>(`/api/v1/system/logs${suffix}`)
  },

  clearSystemLogs: () =>
    request<{ ok: boolean; removed: number }>('/api/v1/system/logs', {
      method: 'DELETE',
    }),

  runSystemSelfCheck: (includeBankCheck = true) =>
    request<{
      ok: boolean
      checked_at: string
      version: string
      duration_ms: number
      tenant_id: number
      checks: {
        id: string
        label: string
        status: 'pass' | 'warn' | 'fail'
        detail: string
        metrics: Record<string, unknown>
        duration_ms: number
      }[]
      summary: {
        passed: number
        warned: number
        failed: number
        total: number
      }
    }>('/api/v1/system/self-check', {
      method: 'POST',
      body: JSON.stringify({ include_bank_check: includeBankCheck }),
    }),

  checkSystemUpdate: (force = false) =>
    request<{
      ok: boolean
      error: string
      current_version: string
      current_build_id: string
      latest_version: string
      latest_tag: string
      has_update: boolean
      release_name: string
      release_notes: string
      published_at: string | null
      release_url: string
      platform: string
      runtime_mode: 'desktop' | 'web'
      can_auto_install: boolean
      asset_name: string | null
      asset_size: number
      asset_sha256_available: boolean
      cached_bytes?: number
      staged_update: {
        build_id: string
        version: string
        created_at: string
        is_rollback: boolean
      } | null
      rollback_available: boolean
      previous_build: string
      checked_at: string
    }>(`/api/v1/system/update/check${force ? '?force=true' : ''}`),

  rollbackSystemUpdate: () =>
    request<{
      ok: boolean
      target_build: string
      target_version: string
      requires_relaunch: boolean
      message: string
    }>('/api/v1/system/update/rollback', {
      method: 'POST',
    }),

  getManagedWorkerStatus: () =>
    request<{
      supported: boolean
      can_control: boolean
      worker_script_found: boolean
      detected_clis: { codex: boolean; gemini: boolean; claude: boolean }
      running: boolean
      ready: boolean
      state: 'stopped' | 'starting' | 'online' | 'error'
      pid: number | null
      runner: string
      agent_kind: string
      token_id: number | null
      interval: number
      max_retries: number
      started_at: string | null
      stopped_at: string | null
      first_heartbeat_at: string | null
      last_heartbeat_at: string | null
      startup_error: string | null
      exit_code: number | null
      processed_count: number
      failed_count: number
      last_activity_at: string | null
      matches_vision_route?: boolean
      matches_reasoning_route?: boolean
      vision_agent_effective?: string
      vision_agent_name?: string
      reasoning_agent_effective?: string
      reasoning_agent_name?: string
      route_mismatch_hint?: string | null
      logs: { ts: string; line: string }[]
    }>('/api/v1/agent-bridge/worker/status'),

  startManagedWorker: (payload: {
    runner: 'codex' | 'gemini' | 'claude' | 'exec'
    exec_cmd?: string
    subjects?: SubjectType[]
    interval?: number
    max_retries?: number
  }) =>
    request<{
      supported: boolean
      can_control: boolean
      worker_script_found: boolean
      detected_clis: { codex: boolean; gemini: boolean; claude: boolean }
      running: boolean
      ready: boolean
      state: 'stopped' | 'starting' | 'online' | 'error'
      pid: number | null
      runner: string
      agent_kind: string
      token_id: number | null
      interval: number
      max_retries: number
      started_at: string | null
      stopped_at: string | null
      first_heartbeat_at: string | null
      last_heartbeat_at: string | null
      startup_error: string | null
      exit_code: number | null
      processed_count: number
      failed_count: number
      last_activity_at: string | null
      matches_vision_route?: boolean
      matches_reasoning_route?: boolean
      vision_agent_effective?: string
      vision_agent_name?: string
      reasoning_agent_effective?: string
      reasoning_agent_name?: string
      route_mismatch_hint?: string | null
      logs: { ts: string; line: string }[]
    }>('/api/v1/agent-bridge/worker/start', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  stopManagedWorker: () =>
    request<{
      supported: boolean
      can_control: boolean
      worker_script_found: boolean
      detected_clis: { codex: boolean; gemini: boolean; claude: boolean }
      running: boolean
      ready: boolean
      state: 'stopped' | 'starting' | 'online' | 'error'
      pid: number | null
      runner: string
      agent_kind: string
      token_id: number | null
      interval: number
      max_retries: number
      started_at: string | null
      stopped_at: string | null
      first_heartbeat_at: string | null
      last_heartbeat_at: string | null
      startup_error: string | null
      exit_code: number | null
      processed_count: number
      failed_count: number
      last_activity_at: string | null
      matches_vision_route?: boolean
      matches_reasoning_route?: boolean
      vision_agent_effective?: string
      vision_agent_name?: string
      reasoning_agent_effective?: string
      reasoning_agent_name?: string
      route_mismatch_hint?: string | null
      logs: { ts: string; line: string }[]
    }>('/api/v1/agent-bridge/worker/stop', {
      method: 'POST',
    }),
}
