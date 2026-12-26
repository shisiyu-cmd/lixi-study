import {
  BarChart3,
  Bot,
  Camera,
  Check,
  ChevronRight,
  ClipboardList,
  Copy,
  Inbox,
  LogOut,
  Monitor,
  RefreshCw,
  Search,
  Smartphone,
  Sparkles,
  Upload,
  UserCheck,
  X,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { StudentDiagnosisView } from '../../components/StudentDiagnosisView'
import { StudentPanoramaModal } from '../../components/StudentPanoramaModal'
import {
  Button,
  Card,
  EmptyState,
  Input,
  Modal,
  Pressable,
  SegmentedControl,
  Select,
  Skeleton,
  useSwipe,
  useToast,
} from '../../components/ui'
import { action, api, request, setStoredTenantId } from '../../lib/api'
import {
  SUBJECT_META,
  type Classroom,
  type Student,
  type SubjectType,
  type SubmissionListItem,
  type TeacherDashboard,
  type UserProfile,
} from '../../types'
import type { PaperItem } from '../exam-studio/models'
import { MistakeBook } from '../review/MistakeBook'
import { Subjects } from '../shared/Subjects'
import { MobileLightReview } from './MobileLightReview'

type MobileTab = 'overview' | 'capture' | 'tasks' | 'inbox'

type AssignmentRow = {
  id: number
  title: string
  date: string
  due: string | null
  mode: string
  stage: string
  total: number
  count: number
  students: {
    id: number
    name: string
    sid: string
    score: number | null
    submission: number | null
    status: string
  }[]
}

type AgentJobLite = {
  id: number
  job_type: string
  target_agent_name: string
  status: string
  slot_index: number | null
  resource_kind: string
  resource_id: number | null
  result: Record<string, unknown> | null
}

interface Props {
  user: UserProfile
  spaces: UserProfile['tenants']
  space: UserProfile['tenants'][number]
  subject: SubjectType
  options: SubjectType[]
  setSubject: (s: SubjectType) => void
  students: Student[]
  classrooms: Classroom[]
  dashboard: TeacherDashboard | null
  loadingDash: boolean
  onRefreshAll: () => void
  onSwitchToParentPreview: () => void
  onSwitchToFullDesktop: () => void
  onLogout: () => void
}

const TABS: MobileTab[] = ['overview', 'capture', 'tasks', 'inbox']

export function TeacherMobileShell({
  user,
  spaces,
  space,
  subject,
  options,
  setSubject,
  students,
  classrooms,
  dashboard,
  loadingDash,
  onRefreshAll,
  onSwitchToParentPreview,
  onSwitchToFullDesktop,
  onLogout,
}: Props) {
  const toast = useToast()
  const [tab, selectTab] = useState<MobileTab>('overview')
  const [backward, setBackward] = useState(false)
  const [moreOpen, setMoreOpen] = useState(false)

  // Overview tab state
  const [query, setQuery] = useState('')
  const [selectedStudentId, setSelectedStudentId] = useState<number | null>(null)
  const [panoramaStudentId, setPanoramaStudentId] = useState<number | null>(null)
  const [dispatchingWeak, setDispatchingWeak] = useState(false)

  // Capture tab state
  const [captureStudentId, setCaptureStudentId] = useState<number>(() => students[0]?.id || 0)
  const [captureSubject, setCaptureSubject] = useState<SubjectType>(subject)
  const [captureTitle, setCaptureTitle] = useState('')
  const [captureTotal, setCaptureTotal] = useState('100')
  const [captureFiles, setCaptureFiles] = useState<File[]>([])
  const [uploading, setUploading] = useState(false)

  // Assignments tab state
  const [assignments, setAssignments] = useState<AssignmentRow[]>([])
  const [loadingTasks, setLoadingTasks] = useState(false)
  const [expandedExamId, setExpandedExamId] = useState<number | null>(null)

  // Inbox + submissions state
  const [submissions, setSubmissions] = useState<SubmissionListItem[]>([])
  const [agentJobs, setAgentJobs] = useState<AgentJobLite[]>([])
  const [loadingInbox, setLoadingInbox] = useState(false)
  const [reviewingSubId, setReviewingSubId] = useState<number | null>(null)
  const [approvingJobId, setApprovingJobId] = useState<number | null>(null)
  const [copiedCode, setCopiedCode] = useState('')

  useEffect(() => {
    if (!captureStudentId && students.length > 0) setCaptureStudentId(students[0].id)
  }, [students, captureStudentId])

  useEffect(() => {
    setCaptureSubject(subject)
  }, [subject])

  const setTab = (next: MobileTab) => {
    setBackward(TABS.indexOf(next) < TABS.indexOf(tab))
    selectTab(next)
    setReviewingSubId(null)
    window.scrollTo(0, 0)
  }

  const swipe = useSwipe((delta) => {
    if (moreOpen || reviewingSubId || panoramaStudentId || uploading || captureFiles.length > 0) return
    const next = TABS[TABS.indexOf(tab) + delta]
    if (next) setTab(next)
  })

  const loadInboxAndSubs = useCallback(async () => {
    setLoadingInbox(true)
    try {
      const [subList, jobList] = await Promise.all([
        api.listSubmissions().catch(() => [] as SubmissionListItem[]),
        api.listAgentJobs('all', 30).catch(() => []),
      ])
      setSubmissions(subList)
      setAgentJobs(jobList as AgentJobLite[])
    } finally {
      setLoadingInbox(false)
    }
  }, [])

  const loadAssignments = useCallback(async () => {
    setLoadingTasks(true)
    try {
      const rows = await request<AssignmentRow[]>(`/api/v1/assignments/progress?subject=${subject}`)
      setAssignments(Array.isArray(rows) ? rows : [])
    } catch {
      setAssignments([])
    } finally {
      setLoadingTasks(false)
    }
  }, [subject])

  useEffect(() => {
    void loadInboxAndSubs()
  }, [loadInboxAndSubs])

  useEffect(() => {
    if (tab === 'tasks') void loadAssignments()
    if (tab === 'inbox' || tab === 'capture') void loadInboxAndSubs()
  }, [tab, subject, loadAssignments, loadInboxAndSubs])

  const pendingApprovalJobs = useMemo(
    () =>
      agentJobs.filter((j) => {
        if (j.status !== 'completed' || j.job_type !== 'ai_variant') return false
        const res = j.result as Record<string, unknown> | null | undefined
        return Boolean(res && res.applied_directly === false && res.candidate_item)
      }),
    [agentJobs],
  )

  const pendingSubmissions = useMemo(
    () => submissions.filter((s) => s.status === 'review_needed' || s.status === 'pending_agent'),
    [submissions],
  )

  const inboxCount = pendingApprovalJobs.length + pendingSubmissions.length

  const filteredStudents = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return students
    return students.filter(
      (s) =>
        s.name.toLowerCase().includes(q) ||
        s.sid.toLowerCase().includes(q) ||
        (s.classroom_name || '').toLowerCase().includes(q),
    )
  }, [students, query])

  const masteryByStudentId = useMemo(() => {
    const map = new Map<number, { avg: number | null; pending: number; weak: string | null }>()
    for (const row of dashboard?.student_rows || []) {
      map.set(row.student_id, {
        avg: row.overall_mastery ?? null,
        pending: row.pending_review_count || 0,
        weak: row.top_weak_point || null,
      })
    }
    return map
  }, [dashboard])

  const activeStudent = students.find((s) => s.id === selectedStudentId) || null

  async function quickDispatchWeakPractice(st: Student) {
    setDispatchingWeak(true)
    try {
      const diag = await api.getStudentDiagnosis(st.id, subject)
      const weakIds = (diag.weak_points || [])
        .filter((w) => (w.effective_mastery ?? w.mastery_score) < 75)
        .slice(0, 3)
        .map((w) => w.knowledge_node_id)
      const targetIds = weakIds.length
        ? weakIds
        : (diag.weak_points || []).slice(0, 3).map((w) => w.knowledge_node_id)
      if (!targetIds.length) {
        toast(`${st.name} 当前在${SUBJECT_META[subject].label}暂无可派发的薄弱考点，请先拍卷积累学情。`, 'info')
        return
      }
      await action('/papers', {
        mode: 'single',
        student_id: st.id,
        subject,
        weak_practice: true,
        practice_purpose: 'auto',
        count: Math.min(6, Math.max(3, targetIds.length * 2)),
        target: 70,
        node_ids: targetIds,
        use_open_bank: false,
      })
      toast(`已为 ${st.name} 一键派发最薄弱 ${targetIds.length} 点巩固小测，学生端立即可做。`, 'success')
      onRefreshAll()
    } catch (e) {
      toast(e instanceof Error ? e.message : '派发薄弱点小测失败', 'error')
    } finally {
      setDispatchingWeak(false)
    }
  }

  async function handleMobileUpload() {
    if (!captureStudentId) {
      toast('请先选择学生', 'error')
      return
    }
    if (!captureFiles.length) {
      toast('请先拍照或选择试卷图片', 'error')
      return
    }
    setUploading(true)
    try {
      const today = new Date()
      const defaultTitle = `${today.getMonth() + 1}月${today.getDate()}日 ${SUBJECT_META[captureSubject].label}随手拍`
      const fd = new FormData()
      fd.append('student_id', String(captureStudentId))
      fd.append('subject', captureSubject)
      fd.append('title', captureTitle.trim() || defaultTitle)
      fd.append('total_score', String(Math.max(1, Number(captureTotal) || 100)))
      for (const f of captureFiles) fd.append('files', f)
      const created = await api.uploadSubmission(fd)
      setCaptureTitle('')
      setCaptureFiles([])
      await loadInboxAndSubs()
      onRefreshAll()
      if (created.status === 'pending_agent') {
        toast('照片已上传并派发给所选 Agent 识图批改，可在「待办」查看进度。', 'success')
        setTab('inbox')
      } else {
        toast('识图完成，已进入轻复核台核对分数。', 'success')
        setReviewingSubId(created.id)
        selectTab('inbox')
      }
    } catch (e) {
      toast(e instanceof Error ? e.message : '上传识别失败', 'error')
    } finally {
      setUploading(false)
    }
  }

  async function handleApproveJob(jobId: number) {
    setApprovingJobId(jobId)
    try {
      await api.approveAgentJob(jobId)
      toast(`已核准并将变式候选 #${jobId} 应用到试卷。`, 'success')
      await loadInboxAndSubs()
      onRefreshAll()
    } catch (e) {
      toast(e instanceof Error ? e.message : '核准失败，请到电脑端核对试卷版本', 'error')
    } finally {
      setApprovingJobId(null)
    }
  }

  const classMap = useMemo(() => new Map(classrooms.map((c) => [c.id, c.name])), [classrooms])

  return (
    <div className="min-h-screen bg-[#EEF2F6] flex justify-center">
      <div
        {...swipe}
        className="w-full max-w-[520px] min-h-screen bg-[var(--bg-canvas)] flex flex-col shadow-sm border-x border-slate-200/80 pb-[calc(94px+env(safe-area-inset-bottom))]"
      >
        {/* Top Sticky Companion Bar */}
        <header className="sticky top-0 z-20 ui-glass-bar pt-[max(10px,env(safe-area-inset-top))] border-b border-slate-200/80 px-4 py-2.5 flex items-center justify-between gap-2">
          <div className="min-w-0">
            <div className="flex items-center gap-1.5">
              <span className="text-sm font-bold text-slate-900 truncate">理析学情 · 移动伴侣</span>
              <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-teal-50 text-teal-800 border border-teal-200 font-semibold shrink-0">
                教师端
              </span>
            </div>
            <div className="text-[11px] text-slate-500 truncate">{space.name}</div>
          </div>
          <div className="flex items-center gap-1.5 shrink-0">
            <Button
              type="button"
              variant="glass"
              size="sm"
              aria-label="更多与桌面工作台"
              onClick={() => setMoreOpen(true)}
            >
              <Monitor className="w-3.5 h-3.5" />
              更多
            </Button>
          </div>
        </header>

        {/* Main Content Area */}
        <main key={tab + String(reviewingSubId || '')} className="motion-enter tab-page flex-1 p-3.5 space-y-3.5" data-back={backward}>
          {/* ==================== TAB 1: 学情 ==================== */}
          {tab === 'overview' && (
            <>
              {activeStudent ? (
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <Button
                      variant="primary"
                      size="sm"
                      loading={dispatchingWeak}
                      onClick={() => void quickDispatchWeakPractice(activeStudent)}
                    >
                      <Sparkles className="w-3.5 h-3.5" />
                      一键发最薄弱 3 点小测
                    </Button>
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => {
                        setCaptureStudentId(activeStudent.id)
                        setCaptureSubject(subject)
                        setTab('capture')
                      }}
                    >
                      <Camera className="w-3.5 h-3.5" />
                      给 TA 拍卷
                    </Button>
                    <Button
                      variant="glass"
                      size="sm"
                      onClick={() => setPanoramaStudentId(activeStudent.id)}
                    >
                      四科全景
                    </Button>
                  </div>

                  <StudentDiagnosisView
                    options={activeStudent.subjects}
                    studentId={activeStudent.id}
                    subject={subject}
                    onSubjectChange={setSubject}
                    onBack={() => setSelectedStudentId(null)}
                    onUploadClick={() => {
                      setCaptureStudentId(activeStudent.id)
                      setCaptureSubject(subject)
                      setTab('capture')
                    }}
                  />

                  <MistakeBook
                    key={subject + activeStudent.id}
                    role="teacher"
                    st={activeStudent}
                    subject={subject}
                  />
                </div>
              ) : (
                <>
                  <Subjects value={subject} options={options} change={setSubject} />

                  <div className="grid grid-cols-3 gap-2">
                    <Card className="p-3 text-center">
                      <div className="text-[11px] text-slate-500">在读学生</div>
                      <div className="text-lg font-bold text-slate-900 tabular-nums mt-0.5">
                        {students.length}
                      </div>
                    </Card>
                    <Card
                      className="p-3 text-center cursor-pointer hover:border-teal-300"
                      onClick={() => setTab('inbox')}
                    >
                      <div className="text-[11px] text-slate-500">待办复核</div>
                      <div
                        className={`text-lg font-bold tabular-nums mt-0.5 ${
                          inboxCount > 0 ? 'text-rose-600' : 'text-teal-700'
                        }`}
                      >
                        {inboxCount}
                      </div>
                    </Card>
                    <Card className="p-3 text-center">
                      <div className="text-[11px] text-slate-500">平均掌握</div>
                      <div className="text-lg font-bold text-teal-800 tabular-nums mt-0.5">
                        {loadingDash
                          ? '—'
                          : dashboard?.avg_mastery != null
                            ? `${Math.round(dashboard.avg_mastery)}%`
                            : '—'}
                      </div>
                    </Card>
                  </div>

                  <div className="relative">
                    <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
                    <Input
                      aria-label="搜索学生姓名或学号"
                      placeholder="搜索学生姓名、SID 或班级…"
                      value={query}
                      onChange={(e) => setQuery(e.target.value)}
                      className="pl-9 w-full text-sm"
                    />
                  </div>

                  {filteredStudents.length === 0 ? (
                    <EmptyState
                      title="暂无匹配学生"
                      description="添加学生档案、导入花名册请前往电脑端桌面工作台。"
                    />
                  ) : (
                    <div className="space-y-2">
                      {filteredStudents.map((st) => {
                        const stat = masteryByStudentId.get(st.id)
                        const clsLabel = st.classroom_name || (st.classroom_id ? classMap.get(st.classroom_id) : '')
                        return (
                          <Pressable
                            key={st.id}
                            onClick={() => setSelectedStudentId(st.id)}
                            className="w-full text-left rounded-2xl bg-white border border-slate-200/85 p-3.5 flex items-center justify-between gap-3 hover:border-teal-300 shadow-2xs"
                          >
                            <div className="min-w-0">
                              <div className="flex items-center gap-2">
                                <span className="font-semibold text-sm text-slate-900 truncate">{st.name}</span>
                                <span className="text-[11px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-600">
                                  {st.grade_label}
                                </span>
                                {(stat?.pending || 0) > 0 && (
                                  <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-sky-100 text-sky-800 font-semibold">
                                    待复核 {stat?.pending}
                                  </span>
                                )}
                              </div>
                              <div className="text-[11px] text-slate-500 mt-0.5 truncate">
                                {clsLabel || '未分班'} · SID {st.sid}
                                {stat?.weak ? ` · 弱点：${stat.weak}` : ''}
                              </div>
                            </div>
                            <div className="flex items-center gap-2 shrink-0">
                              {stat?.avg != null && (
                                <span
                                  className={`text-sm font-bold tabular-nums ${
                                    stat.avg < 60
                                      ? 'text-rose-600'
                                      : stat.avg < 75
                                        ? 'text-amber-700'
                                        : 'text-emerald-700'
                                  }`}
                                >
                                  {Math.round(stat.avg)}%
                                </span>
                              )}
                              <ChevronRight className="w-4 h-4 text-slate-400" />
                            </div>
                          </Pressable>
                        )
                      })}
                    </div>
                  )}
                </>
              )}
            </>
          )}

          {/* ==================== TAB 2: 随手拍卷 ==================== */}
          {tab === 'capture' && (
            <div className="space-y-3.5">
              <Card className="p-4 space-y-3">
                <div className="flex items-center gap-2">
                  <Camera className="w-4 h-4 text-teal-700" />
                  <h2 className="text-sm font-bold text-slate-900">现场随手拍卷上传</h2>
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="block text-[11px] text-slate-500 mb-1">选择学生</label>
                    <Select
                      aria-label="拍卷学生"
                      value={captureStudentId || ''}
                      onChange={(e) => setCaptureStudentId(Number(e.target.value))}
                      className="w-full text-xs"
                    >
                      {students.length === 0 && <option value="">暂无学生</option>}
                      {students.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.name}（{s.grade_label}）
                        </option>
                      ))}
                    </Select>
                  </div>
                  <div>
                    <label className="block text-[11px] text-slate-500 mb-1">学科</label>
                    <Select
                      aria-label="拍卷学科"
                      value={captureSubject}
                      onChange={(e) => setCaptureSubject(e.target.value as SubjectType)}
                      className="w-full text-xs"
                    >
                      {options.map((s) => (
                        <option key={s} value={s}>
                          {SUBJECT_META[s].label}
                        </option>
                      ))}
                    </Select>
                  </div>
                </div>

                <div className="grid grid-cols-3 gap-2">
                  <div className="col-span-2">
                    <label className="block text-[11px] text-slate-500 mb-1">试卷名称（可留空自动命名）</label>
                    <Input
                      aria-label="试卷名称"
                      placeholder="如：周测物理力学卷"
                      value={captureTitle}
                      onChange={(e) => setCaptureTitle(e.target.value)}
                      className="w-full text-xs"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] text-slate-500 mb-1">原卷满分</label>
                    <Input
                      aria-label="原卷满分"
                      type="number"
                      min={1}
                      max={300}
                      value={captureTotal}
                      onChange={(e) => setCaptureTotal(e.target.value)}
                      className="w-full text-xs font-mono"
                    />
                  </div>
                </div>

                <label className="flex flex-col items-center justify-center gap-1.5 rounded-2xl border-2 border-dashed border-teal-300 bg-teal-50/45 py-5 px-3 text-center cursor-pointer active:scale-[0.99] transition-transform">
                  <Upload className="w-6 h-6 text-teal-700" />
                  <span className="text-xs font-semibold text-teal-950">
                    点击拍照或从相册选取试卷照片 / PDF
                  </span>
                  <span className="text-[11px] text-slate-500">支持多页连选，单次最多 20 页</span>
                  <input
                    type="file"
                    accept="image/*,.pdf"
                    multiple
                    className="sr-only"
                    onChange={(e) => {
                      const picked = Array.from(e.target.files || [])
                      if (picked.length) setCaptureFiles((prev) => [...prev, ...picked].slice(0, 20))
                      e.target.value = ''
                    }}
                  />
                </label>

                {captureFiles.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {captureFiles.map((f, idx) => (
                      <span
                        key={f.name + idx}
                        className="inline-flex items-center gap-1 text-[11px] px-2.5 py-1 rounded-full bg-slate-100 text-slate-700"
                      >
                        <span className="max-w-36 truncate">{f.name}</span>
                        <button
                          type="button"
                          aria-label={`移除 ${f.name}`}
                          onClick={() => setCaptureFiles((prev) => prev.filter((_, i) => i !== idx))}
                        >
                          <X className="w-3 h-3 text-slate-500" />
                        </button>
                      </span>
                    ))}
                  </div>
                )}

                <Button
                  variant="primary"
                  className="w-full"
                  loading={uploading}
                  disabled={!captureStudentId || !captureFiles.length}
                  onClick={() => void handleMobileUpload()}
                >
                  <Camera className="w-4 h-4" />
                  {uploading ? '上传识别中…' : `上传并识别（${captureFiles.length} 页）`}
                </Button>

                <p className="text-[11px] text-slate-400 text-center">
                  整班批量拍卷、OMR 批量扫卡与原卷手工框选裁图请在电脑端桌面工作台使用
                </p>
              </Card>

              <div className="space-y-2">
                <div className="flex items-center justify-between px-1">
                  <span className="text-xs font-semibold text-slate-700">近期上传记录</span>
                  <button
                    type="button"
                    className="text-xs text-teal-700 inline-flex items-center gap-1"
                    onClick={() => void loadInboxAndSubs()}
                  >
                    <RefreshCw className="w-3 h-3" />
                    刷新
                  </button>
                </div>
                {submissions.slice(0, 6).map((s) => (
                  <Pressable
                    key={s.id}
                    onClick={() => {
                      setReviewingSubId(s.id)
                      selectTab('inbox')
                    }}
                    className="w-full text-left rounded-2xl bg-white border border-slate-200/85 p-3 flex items-center justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <div className="text-xs font-semibold text-slate-900 truncate">
                        {s.student_name} · {s.exam_title}
                      </div>
                      <div className="text-[11px] text-slate-500 mt-0.5 tabular-nums">
                        {s.exam_date} · {s.total_obtained.toFixed(1)} / {s.total_max.toFixed(0)} 分
                        {s.has_score_gap && (
                          <span className="ml-1.5 text-amber-700 font-medium">（原卷满分待核对）</span>
                        )}
                      </div>
                    </div>
                    <span
                      className={`shrink-0 text-[11px] px-2 py-0.5 rounded-full font-medium ${
                        s.status === 'confirmed'
                          ? 'bg-emerald-50 text-emerald-700'
                          : s.status === 'pending_agent'
                            ? 'bg-teal-50 text-teal-800'
                            : 'bg-sky-50 text-sky-700'
                      }`}
                    >
                      {s.status === 'confirmed' ? '已确认' : s.status === 'pending_agent' ? 'Agent 中' : '去复核'}
                    </span>
                  </Pressable>
                ))}
              </div>
            </div>
          )}

          {/* ==================== TAB 3: 作业进度 ==================== */}
          {tab === 'tasks' && (
            <div className="space-y-3">
              <Subjects value={subject} options={options} change={setSubject} />

              {loadingTasks ? (
                <Card>
                  <Skeleton rows={4} />
                </Card>
              ) : assignments.length === 0 ? (
                <EmptyState
                  title="当前学科暂无已派发作业"
                  description="可在「学情」页对单个学生一键派发最薄弱 3 点小测，或在电脑端进行整班智能组卷与排版。"
                />
              ) : (
                <div className="space-y-2.5">
                  {assignments.map((ex) => {
                    const totalCount = ex.students.length
                    const submittedCount = ex.students.filter((s) => s.submission).length
                    const pendingCount = ex.students.filter((s) => s.submission && s.status !== 'confirmed').length
                    const expanded = expandedExamId === ex.id
                    return (
                      <Card key={ex.id} className="p-3.5 space-y-2.5">
                        <button
                          type="button"
                          className="w-full text-left space-y-2"
                          onClick={() => setExpandedExamId(expanded ? null : ex.id)}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div className="min-w-0">
                              <div className="text-sm font-bold text-slate-900 truncate">{ex.title}</div>
                              <div className="text-[11px] text-slate-500 mt-0.5">
                                {ex.count} 题 · {ex.total} 分 · {ex.due ? `截止 ${ex.due}` : ex.date}
                              </div>
                            </div>
                            <span className="text-xs font-bold text-teal-800 tabular-nums shrink-0">
                              {submittedCount}/{totalCount} 已交
                            </span>
                          </div>
                          <div className="h-1.5 rounded-full bg-slate-100 overflow-hidden">
                            <div
                              className="h-full rounded-full bg-teal-600"
                              style={{ width: `${totalCount ? (100 * submittedCount) / totalCount : 0}%` }}
                            />
                          </div>
                          <div className="flex items-center justify-between text-[11px] text-slate-500">
                            <span>
                              未交 {totalCount - submittedCount} 人 · 待复核 {pendingCount} 人
                            </span>
                            <span className="text-teal-700 font-medium">{expanded ? '收起名单' : '查看名单'}</span>
                          </div>
                        </button>

                        {expanded && (
                          <div className="border-t border-slate-100 pt-2.5 space-y-1.5">
                            {ex.students.map((st) => (
                              <div
                                key={st.id}
                                className="flex items-center justify-between gap-2 text-xs py-1"
                              >
                                <div className="min-w-0">
                                  <span className="font-medium text-slate-800">{st.name}</span>
                                  <span className="text-[11px] text-slate-400 ml-1.5">{st.sid}</span>
                                </div>
                                {st.submission ? (
                                  <Button
                                    variant="glass"
                                    size="sm"
                                    onClick={() => {
                                      setReviewingSubId(st.submission!)
                                      selectTab('inbox')
                                    }}
                                  >
                                    {st.status === 'confirmed' ? `${st.score} 分 · 查看` : '去复核'}
                                    <ChevronRight className="w-3 h-3" />
                                  </Button>
                                ) : (
                                  <span className="text-[11px] px-2 py-0.5 rounded-full bg-amber-50 text-amber-800">
                                    未交卷
                                  </span>
                                )}
                              </div>
                            ))}
                          </div>
                        )}
                      </Card>
                    )
                  })}
                </div>
              )}

              <p className="text-[11px] text-slate-400 text-center pt-1">
                智能出卷排版、A3/A4 导出、试卷工坊与 Excel 批量录入请在电脑端使用
              </p>
            </div>
          )}

          {/* ==================== TAB 4: 待办（轻复核 & Agent 核准） ==================== */}
          {tab === 'inbox' && (
            <>
              {reviewingSubId ? (
                <MobileLightReview
                  submissionId={reviewingSubId}
                  onBack={() => setReviewingSubId(null)}
                  onChanged={() => {
                    void loadInboxAndSubs()
                    onRefreshAll()
                  }}
                />
              ) : (
                <div className="space-y-3.5">
                  <div className="flex items-center justify-between px-1">
                    <span className="text-xs font-bold text-slate-800">
                      待处理事项（{inboxCount}）
                    </span>
                    <button
                      type="button"
                      className="text-xs text-teal-700 inline-flex items-center gap-1"
                      onClick={() => void loadInboxAndSubs()}
                    >
                      <RefreshCw className={`w-3 h-3 ${loadingInbox ? 'animate-spin' : ''}`} />
                      刷新
                    </button>
                  </div>

                  {/* Pending Agent Variant Approvals */}
                  {pendingApprovalJobs.length > 0 && (
                    <div className="space-y-2">
                      <div className="text-xs font-semibold text-amber-900 flex items-center gap-1.5 px-1">
                        <Bot className="w-3.5 h-3.5 text-amber-700" />
                        待教师核准的 Agent 变式（{pendingApprovalJobs.length}）
                      </div>
                      {pendingApprovalJobs.map((j) => {
                        const res = (j.result || {}) as Record<string, unknown>
                        const cand = (res.candidate_item || {}) as PaperItem
                        const vExpr = String(res.verify_expr || '')
                        const arithOk = Boolean(res.arithmetic_verified)
                        return (
                          <Card key={j.id} className="p-3.5 space-y-2 border-amber-300 bg-amber-50/40">
                            <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                              <span className="font-mono font-bold text-teal-800">#{j.id}</span>
                              <span className="font-semibold text-slate-800">
                                {j.slot_index != null ? `第 ${j.slot_index + 1} 题变式候选` : '变式候选'}
                              </span>
                              <span className="rounded-full px-2 py-0.5 bg-amber-100 text-amber-900 font-semibold">
                                {arithOk ? '算式自洽 · 请核对建模' : '待人工审校'}
                              </span>
                              {vExpr && (
                                <span className="font-mono text-slate-600 bg-white px-1.5 py-0.5 rounded border border-slate-200">
                                  验算式：{vExpr}
                                </span>
                              )}
                            </div>
                            <p className="text-xs text-slate-800 leading-relaxed">{cand.stem}</p>
                            {cand.choices && cand.choices.length > 0 && (
                              <div className="grid grid-cols-2 gap-1 text-[11px] text-slate-700">
                                {cand.choices.map((c, ci) => (
                                  <div key={ci}>
                                    {'ABCD'[ci]}. {c}
                                  </div>
                                ))}
                              </div>
                            )}
                            <div className="text-[11px] text-slate-600">
                              答案：<b className="text-teal-800">{cand.key || '见解析'}</b>
                              {cand.solution ? ` · ${cand.solution}` : ''}
                            </div>
                            <Button
                              variant="primary"
                              size="sm"
                              className="w-full"
                              loading={approvingJobId === j.id}
                              onClick={() => void handleApproveJob(j.id)}
                            >
                              <Check className="w-3.5 h-3.5" />
                              核准并应用到试卷
                            </Button>
                          </Card>
                        )
                      })}
                    </div>
                  )}

                  {/* Pending Review Submissions */}
                  <div className="space-y-2">
                    <div className="text-xs font-semibold text-slate-700 px-1">
                      待复核答卷与申诉（{pendingSubmissions.length}）
                    </div>
                    {loadingInbox && !submissions.length ? (
                      <Card>
                        <Skeleton rows={3} />
                      </Card>
                    ) : pendingSubmissions.length === 0 ? (
                      <EmptyState
                        title="全部复核已清空"
                        description="没有待复核答卷或待处理的学生申诉。"
                      />
                    ) : (
                      pendingSubmissions.map((s) => (
                        <Pressable
                          key={s.id}
                          onClick={() => setReviewingSubId(s.id)}
                          className="w-full text-left rounded-2xl bg-white border border-slate-200/85 p-3.5 flex items-center justify-between gap-2 shadow-2xs"
                        >
                          <div className="min-w-0">
                            <div className="flex items-center gap-1.5">
                              <span className="text-sm font-semibold text-slate-900 truncate">
                                {s.student_name}
                              </span>
                              <span
                                className={`text-[10px] px-1.5 py-0.5 rounded font-medium ${SUBJECT_META[s.subject].bgSoft} ${SUBJECT_META[s.subject].text}`}
                              >
                                {SUBJECT_META[s.subject].label}
                              </span>
                            </div>
                            <div className="text-xs text-slate-700 truncate mt-0.5">{s.exam_title}</div>
                            <div className="text-[11px] text-slate-500 mt-0.5 tabular-nums">
                              {s.total_obtained.toFixed(1)} / {s.total_max.toFixed(0)} 分
                              {s.has_score_gap && (
                                <span className="ml-1.5 text-amber-800 font-medium">· 漏识别待核对</span>
                              )}
                            </div>
                          </div>
                          <ChevronRight className="w-4 h-4 text-slate-400 shrink-0" />
                        </Pressable>
                      ))
                    )}
                  </div>
                </div>
              )}
            </>
          )}
        </main>

        {/* Floating Liquid-Glass 4-Tab Bottom Dock (consistent with ParentApp) */}
        <nav aria-label="教师移动伴侣导航" className="parent-dock">
          <SegmentedControl<MobileTab>
            className="parent-navigation ui-glass-bar"
            label="教师移动导航"
            value={tab}
            change={setTab}
            options={[
              {
                value: 'overview',
                label: (
                  <>
                    <BarChart3 />
                    学情
                  </>
                ),
              },
              {
                value: 'capture',
                label: (
                  <>
                    <Camera />
                    拍卷
                  </>
                ),
              },
              {
                value: 'tasks',
                label: (
                  <>
                    <ClipboardList />
                    作业
                  </>
                ),
              },
              {
                value: 'inbox',
                label: (
                  <>
                    <span className="relative inline-flex">
                      <Inbox />
                      {inboxCount > 0 && (
                        <span className="absolute -top-1 -right-2.5 min-w-4 h-4 px-1 rounded-full bg-rose-600 text-white text-[10px] font-bold leading-4 text-center tabular-nums">
                          {inboxCount > 9 ? '9+' : inboxCount}
                        </span>
                      )}
                    </span>
                    待办
                  </>
                ),
              },
            ]}
          />
        </nav>

        {/* More / Desktop Switcher & Student Bind Codes Modal */}
        <Modal
          open={moreOpen}
          title="教师移动伴侣 · 快捷工具"
          onClose={() => setMoreOpen(false)}
        >
          <div className="space-y-4 text-xs">
            <div className="rounded-xl bg-teal-50/75 border border-teal-200/80 p-3 text-teal-950 leading-relaxed space-y-1">
              <div className="font-semibold">移动端与桌面端分工</div>
              <p>
                手机端专注<strong>随手拍卷、随时查学情、一键发薄弱点小测、作业催交与轻复核</strong>；
                智能出卷排版（A3/A4）、试卷工坊、教材蒸馏、Agent/MCP 配置与数据备份请在电脑端桌面工作台使用。
              </p>
            </div>

            {spaces.length > 1 && (
              <div className="space-y-1">
                <label className="block font-semibold text-slate-700">切换教学空间</label>
                <Select
                  aria-label="移动端切换教学空间"
                  value={space.id}
                  onChange={(e) => {
                    setStoredTenantId(+e.target.value)
                    location.reload()
                  }}
                  className="w-full text-xs"
                >
                  {spaces.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name}
                    </option>
                  ))}
                </Select>
              </div>
            )}

            {students.some((s) => s.bind_code) && (
              <div className="space-y-1.5">
                <div className="font-semibold text-slate-700 flex items-center gap-1.5">
                  <UserCheck className="w-3.5 h-3.5 text-teal-700" />
                  快捷复制家长绑定码
                </div>
                <div className="max-h-36 overflow-y-auto space-y-1 pr-0.5">
                  {students
                    .filter((s) => s.bind_code)
                    .slice(0, 12)
                    .map((s) => (
                      <div
                        key={s.id}
                        className="flex items-center justify-between gap-2 rounded-lg bg-slate-50 border border-slate-200/70 px-2.5 py-1.5"
                      >
                        <span className="text-slate-800 truncate">
                          {s.name}（{s.grade_label}）· <b className="font-mono text-teal-800">{s.bind_code}</b>
                        </span>
                        <button
                          type="button"
                          className="inline-flex items-center gap-1 text-teal-700 font-medium shrink-0"
                          onClick={() => {
                            void navigator.clipboard?.writeText(s.bind_code).then(() => {
                              setCopiedCode(s.bind_code)
                              window.setTimeout(() => setCopiedCode(''), 1500)
                            })
                          }}
                        >
                          {copiedCode === s.bind_code ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                          {copiedCode === s.bind_code ? '已复制' : '复制'}
                        </button>
                      </div>
                    ))}
                </div>
              </div>
            )}

            <div className="space-y-2 border-t border-slate-100 pt-3">
              <Button
                variant="secondary"
                className="w-full"
                onClick={() => {
                  setMoreOpen(false)
                  onSwitchToParentPreview()
                }}
              >
                <Smartphone className="w-4 h-4" />
                切换至家长端视角
              </Button>
              <Button
                variant="glass"
                className="w-full"
                onClick={() => {
                  setMoreOpen(false)
                  onSwitchToFullDesktop()
                }}
              >
                <Monitor className="w-4 h-4" />
                临时切换完整桌面工作台
              </Button>
              <Button
                variant="ghost"
                className="w-full text-rose-700"
                onClick={() => {
                  setMoreOpen(false)
                  onLogout()
                }}
              >
                <LogOut className="w-4 h-4" />
                退出登录（{user.full_name}）
              </Button>
            </div>
          </div>
        </Modal>

        <StudentPanoramaModal
          studentId={panoramaStudentId}
          onClose={() => setPanoramaStudentId(null)}
          onSelectSubject={(_sid, subj) => {
            setSubject(subj)
            setTab('overview')
          }}
        />
      </div>
    </div>
  )
}
