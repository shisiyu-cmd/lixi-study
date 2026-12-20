import {
  BarChart3,
  BookOpen,
  Camera,
  Link2,
  Loader2,
  LogOut,
  Monitor,
  Sparkles,
  UserCheck,
} from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { StudentDiagnosisView } from '../components/StudentDiagnosisView'
import { StudentPanoramaModal } from '../components/StudentPanoramaModal'
import {
  Button,
  Card,
  Input,
  Notice,
  Pressable,
  Select,
  Skeleton,
  SegmentedControl,
  useSwipe,
} from '../components/ui'
import { AccountCenter } from '../features/account/AccountCenter'
import { RosterTools } from '../features/classroom/RosterTools'
import { ExamStudioPage } from '../features/exam-studio/ExamStudioPage'
import { MistakeBook } from '../features/review/MistakeBook'
import { Subjects } from '../features/shared/Subjects'
import { api, authorized } from '../lib/api'
import { STAGE_LABELS, type Student, type SubjectType, type UserProfile } from '../types'

interface Props {
  user: UserProfile
  onLogout: () => void
  canSwitchToTeacher: boolean
  onSwitchToTeacher?: () => void
}

type ParentTab = 'report' | 'upload' | 'children' | 'practice'

export function ParentApp({ user, onLogout, canSwitchToTeacher, onSwitchToTeacher }: Props) {
  const [revision, refresh] = useState(0)
  const [tab, selectTab] = useState<ParentTab>('report')
  const [backward, reverse] = useState(false)
  function setTab(next: ParentTab) {
    reverse(tabs.indexOf(next) < tabs.indexOf(tab))
    selectTab(next)
    window.scrollTo(0, 0)
  }
  const [students, setStudents] = useState<Student[]>([])
  const [activeStudentId, setActiveStudentId] = useState<number | null>(null)
  const [subject, setSubject] = useState<SubjectType>('physics')

  // Bind student form
  const [bindCode, setBindCode] = useState('')
  const [relation, setRelation] = useState('母亲')
  const [bindMsg, setBindMsg] = useState<string | null>(null)
  const [bindErr, setBindErr] = useState<string | null>(null)

  // Parent mobile photo upload form
  const [uploadTitle, setUploadTitle] = useState('')
  const [uploadSubject, setUploadSubject] = useState<SubjectType>('physics')
  const [files, setFiles] = useState<File[]>([])
  const [demoMode, setDemoMode] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [uploadNotice, setUploadNotice] = useState<string | null>(null)
  const [uploadError, setUploadError] = useState<string | null>(null)
  const [streamStage, setStreamStage] = useState<{ progress: number; message: string } | null>(null)
  const [reportKey, setReportKey] = useState(0)
  const [showPanorama, setShowPanorama] = useState(false)
  const [joinCode, setJoinCode] = useState('')
  const [joinStuName, setJoinStuName] = useState('')
  const [joinMsg, setJoinMsg] = useState<string | null>(null)

  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const tabs: ParentTab[] = ['report', 'upload', 'practice', 'children']
  const swipe = useSwipe((delta) => {
    const next = tabs[tabs.indexOf(tab) + delta]
    if (
      next &&
      !uploading &&
      !showPanorama &&
      !document.querySelector('dialog[open]') &&
      !(tab === 'upload' && (files.length || uploadTitle)) &&
      !(tab === 'children' && (joinCode || joinStuName || bindCode)) &&
      !document.querySelector(
        'main textarea:not(:placeholder-shown),main input[placeholder]:not(:placeholder-shown)',
      )
    ) {
      setTab(next)
      window.scrollTo(0, 0)
    }
  })
  const loadChildren = useCallback(async () => {
    const list = await api.listParentStudents()
    setStudents(list)
    if (list.length > 0 && !activeStudentId) {
      setActiveStudentId(list[0].id)
    } else if (list.length === 0) {
      setTab('children')
    }
  }, [activeStudentId])

  useEffect(() => {
    loadChildren()
      .catch((e) => setLoadError(e.message))
      .finally(() => setLoading(false))
  }, [loadChildren])

  const handleBind = async (e: React.FormEvent) => {
    e.preventDefault()
    setBindMsg(null)
    setBindErr(null)
    try {
      const stu = await api.bindStudent(bindCode.trim(), relation)
      setBindCode('')
      setBindMsg(`已成功绑定 ${stu.name}（${STAGE_LABELS[stu.stage]}·${stu.grade_label}）`)
      await loadChildren()
      setActiveStudentId(stu.id)
    } catch (err) {
      setBindErr(err instanceof Error ? err.message : '绑定失败')
    }
  }

  const handleParentUpload = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!activeStudentId) {
      setUploadError('请先在“孩子管理”中绑定学生')
      return
    }
    if (!uploadTitle.trim()) {
      setUploadError('请填写测验/试卷名称')
      return
    }
    if (!demoMode && files.length === 0) {
      setUploadError(import.meta.env.DEV ? '请拍照选择试卷图片，或勾选“快速演示上传”' : '请选择试卷图片或 PDF')
      return
    }

    setUploading(true)
    setUploadError(null)
    setUploadNotice(null)
    setStreamStage({ progress: 10, message: '正在连接流式识别通道...' })
    try {
      const fd = new FormData()
      fd.append('student_id', String(activeStudentId))
      fd.append('subject', uploadSubject)
      fd.append('title', uploadTitle.trim())
      fd.append('total_score', '100')
      fd.append('demo_mode', String(demoMode))
      for (const f of files) {
        fd.append('files', f)
      }
      const resp = await authorized('/api/v1/submissions/upload-stream', { method: 'POST', body: fd })
      if (!resp.ok) {
        const d = await resp.json().catch(() => ({}))
        throw new Error(typeof d.detail === 'string' ? d.detail : '上传解析失败')
      }
      const reader = resp.body?.getReader()
      const dec = new TextDecoder()
      let buf = ''
      let doneMsg = ''
      if (reader) {
        while (true) {
          const { value, done } = await reader.read()
          if (done) break
          buf += dec.decode(value, { stream: true })
          const parts = buf.split('\n\n')
          buf = parts.pop() || ''
          for (const part of parts) {
            const line = part.trim()
            if (!line.startsWith('data:')) continue
            const ev = JSON.parse(line.slice(5).trim())
            if (ev.stage === 'error') throw new Error(ev.message || '识别失败')
            if (ev.progress !== undefined)
              setStreamStage({ progress: ev.progress, message: ev.message || '' })
            if (ev.stage === 'done') {
              doneMsg = `已识别 ${ev.question_count} 道题，初步得分 ${ev.score}。等待老师复核后更新学情。`
            }
          }
        }
      }
      if (!doneMsg) throw new Error('上传连接中断，请先核对试卷记录。')
      setUploadTitle('')
      setFiles([])
      setSubject(uploadSubject)
      setReportKey((k) => k + 1)
      setUploadNotice(doneMsg)
      setTab('report')
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : '上传解析失败')
    } finally {
      setUploading(false)
      setStreamStage(null)
    }
  }

  const activeStudent = students.find((s) => s.id === activeStudentId) || null

  return (
    <div className="min-h-screen bg-[#EEF2F6] flex justify-center">
      {/* Mobile-First H5 Container */}
      <div className="w-full max-w-[520px] min-h-screen bg-[var(--bg-canvas)] flex flex-col shadow-sm border-x border-slate-200/80 pb-[calc(94px+env(safe-area-inset-bottom))]">
        {/* Top Mobile Bar */}
        <header className="sticky top-0 z-20 ui-glass-bar pt-[max(12px,env(safe-area-inset-top))] border-b border-slate-200 px-4 py-3 flex items-center justify-between">
          <div>
            <div className="text-sm font-bold text-slate-900">理析学情 · 家长端</div>
            <div className="text-[11px] text-slate-500">
              {activeStudent
                ? `当前孩子：${activeStudent.name}（${activeStudent.grade_label}）`
                : `你好，${user.full_name}`}
            </div>
          </div>
          <div className="flex items-center gap-1.5">
            {activeStudent && (
              <Button type="button" variant="glass" size="sm" onClick={() => setShowPanorama(true)}>
                四科全景
              </Button>
            )}
            {canSwitchToTeacher && onSwitchToTeacher && (
              <Button variant="glass" size="sm" onClick={onSwitchToTeacher}>
                <Monitor className="w-3.5 h-3.5" />
                回老师端
              </Button>
            )}
            <Pressable
              onClick={onLogout}
              className="p-2 rounded-full text-slate-400 hover:text-slate-700 hover:bg-white/70"
              title="退出登录"
            >
              <LogOut className="w-4 h-4" />
            </Pressable>
          </div>
        </header>

        {/* Child Switcher Pills if multiple bound */}
        {students.length > 1 && (
          <div className="px-4 pt-3 flex gap-2 overflow-x-auto">
            {students.map((s) => (
              <Button
                key={s.id}
                size="sm"
                variant={s.id === activeStudentId ? 'primary' : 'glass'}
                onClick={() => setActiveStudentId(s.id)}
                className="shrink-0"
              >
                {s.name} · {s.grade_label}
              </Button>
            ))}
          </div>
        )}

        <main
          key={tab}
          {...swipe}
          data-back={backward}
          className="tab-page motion-enter p-4 min-w-0 flex-1 space-y-4"
        >
          <Notice message={uploadNotice} tone="success" />
          {loadError && <p role="alert">{loadError}</p>}
          {loading ? (
            <Card>
              <Skeleton rows={6} />
            </Card>
          ) : (
            <>
              {tab === 'practice' && activeStudent && (
                <div className="space-y-4" key={activeStudent.id + subject}>
                  <Subjects value={subject} change={setSubject} />
                  <MistakeBook
                    st={activeStudent}
                    role="parent"
                    subject={subject}
                    openTasks={() => refresh((v) => v + 1)}
                  />
                  <ExamStudioPage
                    key={revision}
                    students={[activeStudent]}
                    role="parent"
                    subject={subject}
                    onlyTasks={activeStudent.status !== 'active'}
                  />
                </div>
              )}
              {tab === 'practice' && !activeStudent && (
                <Button variant="secondary" onClick={() => setTab('children')}>
                  先绑定孩子
                </Button>
              )}
              {tab === 'children' && (
                <div className="space-y-4 mb-4">
                  <AccountCenter />
                  {students.length > 0 && <RosterTools students={students} reload={loadChildren} family />}
                </div>
              )}
              {/* TAB 1: Student Diagnosis Report */}
              {tab === 'report' && activeStudentId && (
                <StudentDiagnosisView
                  key={`${activeStudentId}-${reportKey}`}
                  studentId={activeStudentId}
                  subject={subject}
                  onSubjectChange={setSubject}
                  compactMobile
                  portalRole="parent"
                  onQuickRemedy={() => setTab('practice')}
                  onUploadClick={() => {
                    setUploadSubject(subject)
                    setTab('upload')
                  }}
                />
              )}

              {tab === 'report' && !activeStudentId && (
                <Card className="block p-6 text-center space-y-3">
                  <div className="text-sm font-semibold text-slate-900">尚未绑定孩子档案</div>
                  <p className="text-xs text-slate-500">
                    请向孩子的家教或学校老师索取 6 位绑定码（演示体验码：
                    <code className="font-mono font-bold">DEMO01</code> 或{' '}
                    <code className="font-mono font-bold">DEMO04</code>）
                  </p>
                  <Button variant="primary" size="sm" onClick={() => setTab('children')}>
                    立即输入绑定码
                  </Button>
                </Card>
              )}

              {/* TAB 2: Mobile Photo Upload */}
              {tab === 'upload' && (
                <form
                  onSubmit={handleParentUpload}
                  className="bg-white border border-slate-200 rounded-xl p-4 space-y-4"
                >
                  <ol className="flex justify-between gap-1 text-xs text-slate-700 bg-slate-50 rounded-lg p-3">
                    {['选学科', '传试卷', '等老师复核'].map((t, i) => (
                      <li key={t} className="flex items-center gap-1">
                        <span className="grid size-5 place-items-center bg-teal-100 text-teal-900 rounded-full">
                          {i + 1}
                        </span>
                        {t}
                      </li>
                    ))}
                  </ol>
                  <div>
                    <h2 className="text-base font-semibold text-slate-900">拍下孩子试卷，自动同步给老师</h2>
                    <p className="text-xs text-slate-500 mt-0.5">
                      照片会发送给已配置的视觉服务。请先遮盖姓名和学号，识别结果由老师复核。
                    </p>
                  </div>

                  <div>
                    <label className="block text-xs font-medium text-slate-600 mb-1.5">选择学科</label>
                    <div>
                      <Subjects value={uploadSubject} change={setUploadSubject} />
                    </div>
                  </div>

                  <div>
                    <label className="block text-xs font-medium text-slate-600 mb-1">试卷 / 作业名称</label>
                    <Input
                      type="text"
                      value={uploadTitle}
                      onChange={(e) => setUploadTitle(e.target.value)}
                      placeholder="例如：本周物理单元小测"
                      className="w-full text-sm"
                    />
                  </div>

                  <label className="block border-2 border-dashed border-slate-300 rounded-xl p-6 text-center cursor-pointer bg-slate-50/70 hover:border-slate-400">
                    <Camera className="w-7 h-7 text-slate-500 mx-auto mb-2" />
                    <div className="text-sm font-medium text-slate-800">
                      {files.length > 0 ? `已选 ${files.length} 张照片` : '点击拍照或从相册选试卷照片'}
                    </div>
                    <div className="text-xs text-slate-400 mt-1">支持多页连选或 PDF，建议光线均匀平拍</div>
                    <Input
                      type="file"
                      multiple
                      accept="image/*,.pdf"
                      capture="environment"
                      className="hidden"
                      onChange={(e) => setFiles(Array.from(e.target.files || []))}
                    />
                  </label>

                  {import.meta.env.DEV && (
                    <label className="flex items-center gap-2 text-xs text-slate-600">
                      <Input
                        type="checkbox"
                        checked={demoMode}
                        onChange={(e) => setDemoMode(e.target.checked)}
                      />
                      开发环境无照片时，勾选「快速演示上传」体验同步流程
                    </label>
                  )}

                  {uploadError && (
                    <div className="text-xs text-red-700 bg-red-50 border border-red-200 rounded-lg px-3 py-2">
                      {uploadError}
                    </div>
                  )}

                  <Button
                    variant="primary"
                    size="lg"
                    type="submit"
                    disabled={uploading}
                    className="w-full flex"
                  >
                    {uploading ? (
                      <>
                        <Loader2 className="w-4 h-4 animate-spin" />
                        {streamStage
                          ? `${streamStage.progress}% · ${streamStage.message}`
                          : '正在实时解析...'}
                      </>
                    ) : (
                      <>
                        <Sparkles className="w-4 h-4" />
                        上传解析并生成薄弱报告
                      </>
                    )}
                  </Button>
                  {streamStage && (
                    <div className="space-y-1.5 pt-1">
                      <div className="h-2 w-full bg-slate-100 rounded-full overflow-hidden">
                        <div
                          className="h-full bg-teal-600 transition-all duration-300"
                          style={{ width: `${streamStage.progress}%` }}
                        />
                      </div>
                      <div className="text-[11px] text-teal-800">{streamStage.message}</div>
                    </div>
                  )}
                </form>
              )}

              {/* TAB 3: Bind & Manage Children */}
              {tab === 'children' && (
                <div className="space-y-4">
                  <form
                    onSubmit={handleBind}
                    className="bg-white border border-slate-200 rounded-xl p-4 space-y-3"
                  >
                    <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                      <Link2 className="w-4 h-4 text-slate-600" />
                      凭老师给的 6 位绑定码关联孩子
                    </div>
                    <p className="text-xs text-slate-500">
                      绑定后，家长随时查看各科薄弱点报告，在家拍卷也能自动汇总到老师端。（演示体验可用绑定码{' '}
                      <code className="font-mono font-bold text-slate-800">DEMO01</code> 或{' '}
                      <code className="font-mono font-bold text-slate-800">DEMO04</code>）
                    </p>
                    <div className="grid grid-cols-3 gap-2">
                      <Input
                        type="text"
                        required
                        value={bindCode}
                        onChange={(e) => setBindCode(e.target.value.toUpperCase())}
                        placeholder="输入 6 位码"
                        className="col-span-2 text-sm font-mono uppercase"
                      />
                      <Select
                        value={relation}
                        onChange={(e) => setRelation(e.target.value)}
                        className="text-sm"
                      >
                        <option value="母亲">母亲</option>
                        <option value="父亲">父亲</option>
                        <option value="家长">家长</option>
                      </Select>
                    </div>
                    {bindMsg && <div className="text-xs text-emerald-700">{bindMsg}</div>}
                    {bindErr && <div className="text-xs text-red-600">{bindErr}</div>}
                    <Button variant="primary" size="sm" type="submit" className="w-full">
                      确认绑定孩子
                    </Button>
                  </form>

                  <form
                    onSubmit={async (e) => {
                      e.preventDefault()
                      setJoinMsg(null)
                      try {
                        const res = await api.requestJoinClassroom({
                          join_code: joinCode.trim(),
                          student_name: joinStuName.trim(),
                        })
                        setJoinCode('')
                        setJoinStuName('')
                        setJoinMsg(`已提交入班申请（${res.classroom_name}），等待老师端一键审批。`)
                      } catch (err) {
                        setJoinMsg(err instanceof Error ? err.message : '申请失败')
                      }
                    }}
                    className="bg-white border border-slate-200 rounded-xl p-4 space-y-2.5"
                  >
                    <div className="text-sm font-semibold text-slate-900">凭班级码自助申请入班</div>
                    <p className="text-xs text-slate-500">
                      若老师尚未建档，输入老师分享的班级码即可提交入班审批。
                    </p>
                    <div className="grid grid-cols-2 gap-2">
                      <Input
                        required
                        value={joinCode}
                        onChange={(e) => setJoinCode(e.target.value.toUpperCase())}
                        placeholder="班级码如 C1-XXXX"
                        className="text-xs font-mono uppercase"
                      />
                      <Input
                        required
                        value={joinStuName}
                        onChange={(e) => setJoinStuName(e.target.value)}
                        placeholder="孩子姓名"
                        className="text-xs"
                      />
                    </div>
                    {joinMsg && <div className="text-xs text-teal-700">{joinMsg}</div>}
                    <Pressable
                      type="submit"
                      className="w-full py-2 rounded-lg border border-teal-200 bg-teal-50 text-teal-900 text-xs font-semibold hover:bg-teal-100"
                    >
                      提交入班申请
                    </Pressable>
                  </form>

                  <Card className="block p-4 space-y-2.5">
                    <div className="text-xs font-semibold text-slate-500">已绑定孩子 ({students.length})</div>
                    {students.length === 0 ? (
                      <div className="text-xs text-slate-400 py-3 text-center">暂无已绑定孩子</div>
                    ) : (
                      students.map((s) => (
                        <div
                          key={s.id}
                          onClick={() => {
                            setActiveStudentId(s.id)
                            setTab('report')
                          }}
                          className="p-3 rounded-lg border border-slate-200 flex items-center justify-between hover:bg-slate-50 cursor-pointer"
                        >
                          <div>
                            <div className="text-sm font-semibold text-slate-900">{s.name}</div>
                            <div className="text-xs text-slate-500">
                              {STAGE_LABELS[s.stage]} · {s.grade_label} · {s.classroom_name || '1对1档案'}
                            </div>
                          </div>
                          <span className="text-xs font-medium text-blue-600">看报告 →</span>
                        </div>
                      ))
                    )}
                  </Card>
                </div>
              )}
            </>
          )}
        </main>

        <nav className="parent-dock no-print" aria-label="家长端">
          <SegmentedControl<ParentTab>
            className="parent-navigation ui-glass-bar"
            label="家长导航"
            value={tab}
            change={setTab}
            options={[
              {
                value: 'report',
                label: (
                  <>
                    <BarChart3 />
                    学情报告
                  </>
                ),
              },
              {
                value: 'upload',
                label: (
                  <>
                    <Camera />
                    拍卷上传
                  </>
                ),
              },
              {
                value: 'practice',
                label: (
                  <>
                    <BookOpen />
                    错题与巩固
                  </>
                ),
              },
              {
                value: 'children',
                label: (
                  <>
                    <UserCheck />
                    孩子管理
                  </>
                ),
              },
            ]}
          />
        </nav>
        <StudentPanoramaModal
          studentId={showPanorama && activeStudentId ? activeStudentId : null}
          onClose={() => setShowPanorama(false)}
          onSelectSubject={(_sid, subj) => {
            setSubject(subj)
            setTab('report')
          }}
        />
      </div>
    </div>
  )
}
