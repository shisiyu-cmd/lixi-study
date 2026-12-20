import { StudentOverviewTable } from '../features/classroom/StudentOverviewTable'
import {
  Activity,
  AlertTriangle,
  BookOpen,
  Menu,
  ClipboardList,
  Cpu,
  FilePenLine,
  FileScan,
  GitBranch,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Smartphone,
  Users,
} from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { AISettingsView } from '../components/AISettingsView'
import { ErrorDistributionChart } from '../components/Charts'
import { KnowledgeLibrary } from '../components/KnowledgeLibrary'
import { ClassWeakPointWall } from '../components/KnowledgePointWall'
import { StudentDiagnosisView } from '../components/StudentDiagnosisView'
import { StudentPanoramaModal } from '../components/StudentPanoramaModal'
import { StudentsManager } from '../components/StudentsManager'
import {
  Button,
  Card,
  EmptyState,
  LoadIssue,
  MetricTile,
  Modal,
  Pressable,
  Select,
  Skeleton,
} from '../components/ui'
import { AccountCenter } from '../features/account/AccountCenter'
import { Matrix } from '../features/classroom/Matrix'
import { RosterTools } from '../features/classroom/RosterTools'
import { ExamStudioPage } from '../features/exam-studio/ExamStudioPage'
import { UploadHub } from '../features/grading/UploadHub'
import { MistakeBook } from '../features/review/MistakeBook'
import { Subjects } from '../features/shared/Subjects'
import { Builder } from '../features/workbench/Builder'
import { Progress } from '../features/workbench/Progress'
import { api, getStoredTenantId, setStoredTenantId } from '../lib/api'
import {
  SUBJECT_META,
  type Classroom,
  type StageType,
  type Student,
  type SubjectType,
  type TeacherDashboard,
  type UserProfile,
} from '../types'

interface Props {
  user: UserProfile
  onLogout: () => void
  onSwitchToParentPreview: () => void
}

type NavTab = 'builder' | 'progress' | 'dashboard' | 'exams' | 'students' | 'kg' | 'ai' | 'papers'

export function TeacherApp({ user, onLogout, onSwitchToParentPreview }: Props) {
  const spaces = user.tenants.filter((t) => t.role === 'owner' || t.role === 'teacher')
  const space = spaces.find((t) => t.id === getStoredTenantId()) || spaces[0]
  const admin = space.role === 'owner'
  const options = space.subjects
  const [examId, chooseExam] = useState<number>(),
    [reviewId, chooseReview] = useState<number>()
  const [menuOpen, showMenu] = useState(false)
  const [studioEntry, setStudioEntry] = useState(0)
  const modified = useRef(false)
  const [pendingNav, setPendingNav] = useState<NavTab | null>(null)
  const [panoramaStudentId, setPanoramaStudentId] = useState<number | null>(null)
  function applyNavigate(next: NavTab) {
    if (next === 'papers') setStudioEntry((v) => v + 1)
    else {
      setFocusNodeId(undefined)
      setFocusStage(undefined)
    }
    if (next !== 'builder') modified.current = false
    chooseExam(undefined)
    chooseReview(undefined)
    setSelectedStudentId(null)
    setTab(next)
    window.scrollTo(0, 0)
  }
  function navigate(next: NavTab) {
    if (tab === 'builder' && next !== 'builder' && modified.current) {
      setPendingNav(next)
      return
    }
    applyNavigate(next)
  }
  const [tab, setTab] = useState<NavTab>('dashboard')
  const [subject, setSubject] = useState<SubjectType>(options.includes('physics') ? 'physics' : options[0])
  const [stageFilter, setStageFilter] = useState<StageType | ''>('')
  const [classroomFilter, setClassroomFilter] = useState<number | ''>('')

  const [classrooms, setClassrooms] = useState<Classroom[]>([])
  const [students, setStudents] = useState<Student[]>([])
  const [dashboard, setDashboard] = useState<TeacherDashboard | null>(null)
  const [selectedStudentId, setSelectedStudentId] = useState<number | null>(null)
  const [loadingDash, setLoadingDash] = useState(false)

  const [focusNodeId, setFocusNodeId] = useState<number | undefined>()
  const [focusStage, setFocusStage] = useState<StageType | undefined>()
  const pending = useRef(0)
  const reviewRef = useRef<HTMLDivElement>(null)
  const [baseError, setBaseError] = useState('')
  const [problem, alertUser] = useState('')
  const loadBaseData = useCallback(async () => {
    setBaseError('')
    const [classes, people] = await Promise.allSettled([api.listClassrooms(), api.listStudents()])
    setClassrooms(classes.status === 'fulfilled' ? classes.value : [])
    setStudents(people.status === 'fulfilled' ? people.value : [])
    const errors = [classes, people].flatMap((r) =>
      r.status === 'rejected' ? [r.reason?.message || '资料加载失败'] : [],
    )
    if (errors.length) setBaseError(errors.join(' · '))
  }, [])

  const loadDashboard = useCallback(async () => {
    const ticket = ++pending.current
    setLoadingDash(true)
    alertUser('')
    setDashboard(null)
    try {
      const data = await api.getTeacherDashboard({
        subject,
        stage: stageFilter || undefined,
        classroom_id: classroomFilter ? Number(classroomFilter) : undefined,
      })
      if (ticket === pending.current) setDashboard(data)
    } catch (e) {
      if (ticket === pending.current) alertUser((e as Error).message)
    } finally {
      if (ticket === pending.current) setLoadingDash(false)
    }
  }, [subject, stageFilter, classroomFilter])

  useEffect(() => {
    loadBaseData()
  }, [loadBaseData])

  useEffect(() => {
    loadDashboard()
  }, [loadDashboard])

  const openStudentReport = (studentId: number, subj: SubjectType) => {
    setSubject(subj)
    setSelectedStudentId(studentId)
    setTab('dashboard')
  }

  useEffect(() => {
    window.scrollTo(0, 0)
  }, [tab, selectedStudentId])
  const navGroups: { label: string; items: { id: NavTab; label: string; icon: typeof LayoutDashboard }[] }[] =
    [
      {
        label: '学情与诊断',
        items: [
          { id: 'dashboard', label: '学情总览', icon: LayoutDashboard },
          { id: 'exams', label: '拍卷与复核', icon: FileScan },
        ],
      },
      {
        label: '命题与出卷',
        items: [
          { id: 'papers', label: '智能出卷', icon: ClipboardList },
          { id: 'builder', label: '试卷工坊', icon: FilePenLine },
          { id: 'progress', label: '作业跟踪', icon: ListChecks },
        ],
      },
      {
        label: '教研与空间',
        items: [
          { id: 'kg', label: '教材知识库', icon: GitBranch },
          { id: 'students', label: '学生与班级', icon: Users },
          { id: 'ai', label: '账号与设置', icon: Cpu },
        ],
      },
    ]
  const navItems = navGroups.flatMap((g) => g.items)

  const sm = SUBJECT_META[subject]

  return (
    <div className="min-h-screen flex bg-[var(--bg-canvas)]">
      {/* Sidebar */}
      <aside className="no-print w-60 shrink-0 sticky top-0 h-dvh bg-slate-50 border-r border-slate-200/90 hidden md:flex flex-col justify-between">
        <div className="overflow-y-auto">
          <div className="px-5 py-4 border-b border-slate-100">
            <div className="flex items-center gap-2.5 text-slate-900">
              <div className="w-8 h-8 rounded-lg bg-teal-700 text-white flex items-center justify-center shrink-0 shadow-xs">
                <BookOpen className="w-4 h-4" />
              </div>
              <div className="min-w-0">
                <div className="text-[15px] font-bold tracking-tight leading-tight">理析学情</div>
                <div className="text-[11px] text-slate-500 truncate mt-0.5">
                  {dashboard?.tenant_name || user.tenants[0]?.name || '教学工作空间'}
                </div>
              </div>
            </div>
          </div>

          <nav className="p-3 space-y-4">
            {navGroups.map((group) => (
              <div key={group.label} className="space-y-0.5">
                <div className="px-2.5 pb-1 text-[11px] font-semibold tracking-wider text-slate-400">
                  {group.label}
                </div>
                {group.items.map((item) => {
                  const Icon = item.icon
                  const active = tab === item.id
                  return (
                    <Pressable
                      key={item.id}
                      aria-current={active ? 'page' : undefined}
                      onClick={() => {
                        setSelectedStudentId(null)
                        navigate(item.id)
                      }}
                      className={`w-full flex items-center gap-2.5 px-3.5 py-2 rounded-full text-[13px] transition-all border ${
                        active
                          ? 'teacher-active bg-teal-50 border-teal-100 text-teal-900 font-semibold'
                          : 'border-transparent text-slate-600 hover:bg-white/75 hover:text-slate-900 font-medium'
                      }`}
                    >
                      <Icon className={`w-4 h-4 shrink-0 ${active ? 'text-teal-700' : 'text-slate-400'}`} />
                      <span className="truncate">{item.label}</span>
                      {item.id === 'exams' && (dashboard?.pending_review_submissions || 0) > 0 && (
                        <span className="ml-auto text-[11px] px-1.5 py-0.5 rounded-full bg-sky-100 text-sky-800 font-bold tabular-nums">
                          {dashboard?.pending_review_submissions}
                        </span>
                      )}
                    </Pressable>
                  )
                })}
              </div>
            ))}
          </nav>
        </div>

        <div className="p-3 border-t border-slate-100 space-y-2 bg-slate-50/50">
          <Button variant="glass" size="sm" onClick={onSwitchToParentPreview} className="w-full">
            <Smartphone className="w-3.5 h-3.5" />
            切换至家长端视角
          </Button>
          <div className="flex items-center gap-2 px-2 py-1">
            <span className="grid size-8 shrink-0 place-items-center rounded-full bg-teal-100 text-sm text-teal-900 font-bold">
              {user.full_name?.trim()[0] || '师'}
            </span>
            <div className="min-w-0">
              <div className="text-xs font-semibold text-slate-800 truncate">{user.full_name}</div>
              <div className="text-[11px] text-slate-400 truncate">{user.phone_or_email}</div>
            </div>
            <Pressable
              onClick={onLogout}
              title="退出登录"
              className="ml-auto p-2 rounded-full text-slate-500 hover:text-rose-600 hover:bg-rose-50"
            >
              <LogOut className="w-4 h-4" />
            </Pressable>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 min-w-0 flex flex-col">
        {/* Top Bar */}
        <header className="no-print sticky top-0 z-30 ui-glass-bar border-b border-slate-200/90 px-4 sm:px-6 min-h-14 py-2 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5 min-w-0 flex-wrap">
            {spaces.length > 1 && (
              <Select
                className="text-xs font-medium text-slate-700 shrink-0"
                aria-label="教学空间"
                value={space.id}
                onChange={(e) => {
                  setStoredTenantId(+e.target.value)
                  location.reload()
                }}
              >
                {spaces.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name}
                  </option>
                ))}
              </Select>
            )}
            <Button
              variant="glass"
              size="sm"
              aria-label="工作台页面"
              aria-haspopup="dialog"
              className="md:hidden"
              onClick={() => showMenu(true)}
            >
              <Menu size={17} />
              {selectedStudentId ? '学生诊断' : navItems.find((n) => n.id === tab)?.label}
            </Button>
            <h1 className="hidden md:block text-base font-semibold tracking-tight">
              {selectedStudentId ? '学生学情诊断' : navItems.find((n) => n.id === tab)?.label}
            </h1>
            <Modal open={menuOpen} title="教师工作台" onClose={() => showMenu(false)}>
              <nav aria-label="工作台页面" className="grid gap-1">
                {navItems.map(({ id, label, icon: Icon }) => (
                  <Button
                    type="button"
                    key={id}
                    className="justify-start min-h-11"
                    variant={id === tab ? 'primary' : 'ghost'}
                    onClick={() => {
                      showMenu(false)
                      navigate(id)
                    }}
                  >
                    <Icon size={18} />
                    {label}
                  </Button>
                ))}
                <Button
                  onClick={() => {
                    showMenu(false)
                    onSwitchToParentPreview()
                  }}
                >
                  <Smartphone size={16} />
                  切换至家长端视角
                </Button>
              </nav>
            </Modal>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <Button variant="glass" type="button" className="hidden md:inline-flex" onClick={() => navigate('papers')}>
              {tab === 'papers' ? '出卷设置' : '智能出卷'}
            </Button>{' '}
            <Button
              variant="primary"
              size="sm"
              onClick={() => {
                setSelectedStudentId(null)
                navigate('exams')
              }}
            >
              拍卷批改
            </Button>
            <Button variant="secondary" size="sm" onClick={onLogout} title="退出登录" className="md:hidden">
              <LogOut className="w-3.5 h-3.5" />
              退出
            </Button>
          </div>
        </header>

        <main key={tab} className="motion-enter p-4 sm:p-6 max-w-[1380px] w-full mx-auto space-y-5">
          {baseError && (
            <LoadIssue
              message={baseError}
              partial={!!(students.length || classrooms.length)}
              retry={loadBaseData}
            />
          )}
          {problem && <LoadIssue message={problem} retry={loadDashboard} />}
          {tab === 'dashboard' && selectedStudentId !== null && (
            <StudentDiagnosisView
              options={students.find((s) => s.id === selectedStudentId)?.subjects}
              studentId={selectedStudentId}
              subject={subject}
              onSubjectChange={setSubject}
              onBack={() => setSelectedStudentId(null)}
              onReview={
                students.some((s) => s.id === selectedStudentId)
                  ? () => {
                      reviewRef.current?.focus()
                      reviewRef.current?.scrollIntoView({ block: 'start' })
                    }
                  : undefined
              }
              onUploadClick={() => {
                setSelectedStudentId(null)
                navigate('exams')
              }}
              onPracticeNode={(nodeId, subj, stg) => {
                setSelectedStudentId(null)
                setSubject(subj)
                setFocusNodeId(nodeId)
                setFocusStage(stg)
                navigate('papers')
              }}
            />
          )}

          {tab === 'dashboard' && selectedStudentId && students.find((s) => s.id === selectedStudentId) && (
            <div className="scroll-mt-24" ref={reviewRef} tabIndex={-1}>
              <MistakeBook
                key={subject + selectedStudentId}
                role="teacher"
                st={students.find((s) => s.id === selectedStudentId)!}
                subject={subject}
              />
            </div>
          )}
          {tab === 'dashboard' && selectedStudentId === null && (
            <>
              {/* KPI Strip */}

              <div className="flex items-center justify-between gap-3 flex-wrap">
                <Subjects value={subject} options={options} change={setSubject} />
                <div className="grid grid-cols-2 sm:flex gap-2 max-w-full">
                  <Select
                    aria-label="选择学段"
                    value={stageFilter}
                    onChange={(e) => setStageFilter(e.target.value as StageType | '')}
                    className="text-xs text-slate-700 shrink-0"
                  >
                    <option value="">初中 + 高中</option>
                    <option value="junior">仅初中</option>
                    <option value="senior">仅高中</option>
                  </Select>

                  <Select
                    aria-label="选择班级"
                    value={classroomFilter}
                    onChange={(e) => setClassroomFilter(e.target.value ? Number(e.target.value) : '')}
                    className="text-xs text-slate-700 max-w-44 shrink-0"
                  >
                    <option value="">全部班级 / 辅导组</option>
                    {classrooms.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </Select>
                </div>
              </div>
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                {loadingDash ? (
                  Array.from({ length: 4 }, (_, i) => (
                    <Card key={i}>
                      <Skeleton rows={2} />
                    </Card>
                  ))
                ) : (
                  <>
                    <MetricTile
                      icon={Users}
                      label="在读学生"
                      value={dashboard?.total_students ?? '—'}
                      unit="人"
                    />
                    <MetricTile
                      icon={ClipboardList}
                      label={sm.label + '试卷'}
                      value={dashboard?.total_submissions ?? '—'}
                      unit="份"
                    />
                    <MetricTile
                      icon={FileScan}
                      label="待老师复核"
                      value={dashboard?.pending_review_submissions ?? '—'}
                      unit="份"
                      warn={!!dashboard?.pending_review_submissions}
                    />
                    <MetricTile
                      icon={Activity}
                      label={sm.label + '平均掌握度'}
                      value={dashboard ? dashboard.avg_mastery.toFixed(1) : '—'}
                      unit="%"
                    />
                  </>
                )}
              </div>
              {/* Class/Cohort Common Weak Points + Error Distribution */}
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
                <Card className="block lg:col-span-7 p-5">
                  <div className="flex items-center justify-between mb-3">
                    <div className="flex flex-wrap items-center gap-2 text-sm font-semibold text-slate-900">
                      <AlertTriangle className="w-4 h-4 text-red-600" />
                      {sm.label}共性薄弱点
                      <span className="text-xs font-normal text-slate-400">
                        点击方框查看薄弱学生与备课要点
                      </span>
                    </div>
                  </div>

                  {loadingDash ? (
                    <Skeleton variant="table" rows={5} />
                  ) : !dashboard || dashboard.class_weak_points.length === 0 ? (
                    <EmptyState
                      title={'暂无' + sm.label + '薄弱点记录'}
                      description="上传试卷并复核后，这里会展示班级的共性问题。"
                      action={
                        <Button variant="primary" onClick={() => navigate('exams')}>
                          拍卷批改
                        </Button>
                      }
                    />
                  ) : (
                    <ClassWeakPointWall
                      dashboard={dashboard}
                      students={students}
                      subject={subject}
                      stageFilter={stageFilter}
                      onOpenStudent={(sid) => setSelectedStudentId(sid)}
                      onPracticeNode={(nodeId, stg) => {
                        setFocusNodeId(nodeId)
                        setFocusStage(stg)
                        navigate('papers')
                      }}
                    />
                  )}
                </Card>

                <Card className="block min-w-0 overflow-hidden lg:col-span-5 p-5">
                  <div className="text-sm font-semibold text-slate-900 mb-2">{sm.label}高频错因分布</div>
                  <ErrorDistributionChart distribution={dashboard?.error_type_distribution || {}} />

                  {dashboard && (
                    <section className="mt-3 pt-4 border-t border-slate-100">
                      <h3 className="text-sm mb-2">重点关注学生</h3>
                      {dashboard.student_rows
                        .filter(
                          (r) =>
                            r.pending_review_count > 0 ||
                            (r.overall_mastery != null && r.overall_mastery < 75),
                        )
                        .sort(
                          (a, b) =>
                            b.pending_review_count - a.pending_review_count ||
                            (a.overall_mastery ?? 100) - (b.overall_mastery ?? 100),
                        )
                        .slice(0, 3)
                        .map((r) => (
                          <Pressable
                            key={r.student_id}
                            className="flex items-center gap-3 justify-between text-left w-full px-3 py-2.5 hover:bg-slate-50/90 rounded-full transition-colors"
                            onClick={() => setSelectedStudentId(r.student_id)}
                          >
                            <span className="font-medium">{r.student_name}</span>
                            <span className="text-xs ml-auto text-right text-slate-600">
                              {r.pending_review_count
                                ? r.pending_review_count + ' 份待校对'
                                : r.top_weak_point || '巩固薄弱点'}
                            </span>
                            <span className="text-teal-800">→</span>
                          </Pressable>
                        ))}
                      {!dashboard.student_rows.some(
                        (r) =>
                          r.pending_review_count > 0 || (r.overall_mastery != null && r.overall_mastery < 75),
                      ) && <p className="text-xs text-slate-600">暂无待校对或掌握度低于 75% 的学生。</p>}
                    </section>
                  )}
                </Card>
              </div>

              {dashboard && <Matrix dashboard={dashboard} open={setSelectedStudentId} />}
              {/* Aggregated Student Table */}
              <StudentOverviewTable dashboard={dashboard} subjectLabel={sm.label}
                setSelectedStudentId={setSelectedStudentId} setPanoramaStudentId={setPanoramaStudentId} />
            </>
          )}

          {tab === 'builder' && (
            <Builder
              subject={subject}
              change={setSubject}
              options={options}
              students={students}
              classes={classrooms}
              dirty={(v) => (modified.current = v)}
              published={(id) => {
                chooseExam(id)
                setTab('progress')
                window.scrollTo(0, 0)
              }}
            />
          )}
          {tab === 'progress' && (
            <>
              <Subjects value={subject} change={setSubject} options={options} />
              <Progress
                onCreate={() => navigate('papers')}
                key={subject}
                subject={subject}
                initialId={examId}
                changed={() => {
                  loadDashboard()
                  loadBaseData()
                }}
                review={(id) => {
                  chooseReview(id)
                  setTab('exams')
                }}
              />
            </>
          )}
          {tab === 'papers' && (
            <>
              <Subjects value={subject} change={setSubject} options={options} />
              <ExamStudioPage
                key={subject + students.length + '-' + (focusNodeId || 0) + '-' + (focusStage || '')}
                entry={studioEntry}
                onAddStudent={admin ? () => navigate('students') : undefined}
                subject={subject}
                students={students.filter((s) => s.subjects.includes(subject))}
                classes={classrooms}
                focus={focusNodeId}
                focusStage={focusStage}
                role="teacher"
              />
            </>
          )}
          {tab === 'exams' && (
            <UploadHub
              key={reviewId}
              initialId={reviewId}
              students={students}
              defaultSubject={subject}
              onDataChanged={() => {
                loadDashboard()
                loadBaseData()
              }}
              onOpenStudentReport={openStudentReport}
            />
          )}

          {tab === 'students' && admin && (
            <RosterTools
              students={students}
              classes={classrooms}
              reload={() => {
                loadBaseData()
                loadDashboard()
              }}
            />
          )}
          {tab === 'students' && (
            <StudentsManager
              admin={admin}
              classrooms={classrooms}
              students={students}
              onRefresh={() => {
                loadBaseData()
                loadDashboard()
              }}
              onOpenStudentReport={openStudentReport}
            />
          )}

          {tab === 'kg' && (
            <KnowledgeLibrary
              onPracticeNode={(nodeId, subj, stg) => {
                setSubject(subj)
                setFocusNodeId(nodeId)
                setFocusStage(stg)
                navigate('papers')
              }}
            />
          )}
          {tab === 'ai' && (
            <>
              <AccountCenter admin={admin} logout={onLogout} />
              <Button variant="secondary" onClick={onSwitchToParentPreview}>
                切换至家长端
              </Button>
              {admin && <AISettingsView />}
            </>
          )}
        </main>
      </div>

      <StudentPanoramaModal
        studentId={panoramaStudentId}
        onClose={() => setPanoramaStudentId(null)}
        onSelectSubject={(sid, subj) => openStudentReport(sid, subj)}
      />

      <Modal
        open={!!pendingNav}
        onClose={() => setPendingNav(null)}
        title="放弃未保存的试卷修改？"
        width="max-w-md"
      >
        <p className="text-sm text-slate-600 mb-4">
          当前试卷工坊有尚未保存的内容，切换页面后将丢失这些修改。
        </p>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" type="button" onClick={() => setPendingNav(null)}>
            留在此页
          </Button>
          <Button
            variant="danger"
            type="button"
            onClick={() => {
              const target = pendingNav
              setPendingNav(null)
              if (target) applyNavigate(target)
            }}
          >
            放弃并切换
          </Button>
        </div>
      </Modal>
    </div>
  )
}
