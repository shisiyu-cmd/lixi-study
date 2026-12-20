import { BarChart3, BookOpen, Camera, ClipboardList, LogOut, RotateCcw, Sparkles, Upload } from 'lucide-react'
import { useEffect, useState } from 'react'
import { StudentDiagnosisView } from '../components/StudentDiagnosisView'
import { StudentPanoramaModal } from '../components/StudentPanoramaModal'
import {
  Button,
  Card,
  EmptyState,
  Input,
  Notice,
  Pressable,
  SegmentedControl,
  Select,
  Skeleton,
  useSwipe,
} from '../components/ui'
import { AccountCenter } from '../features/account/AccountCenter'
import { ExamStudioPage } from '../features/exam-studio/ExamStudioPage'
import type { Paper } from '../features/exam-studio/models'
import { MistakeBook } from '../features/review/MistakeBook'
import { Subjects } from '../features/shared/Subjects'
import { api } from '../lib/api'
import type { Student, SubjectType } from '../types'

const NAV_TABS = [
  { id: 0, label: '今日复盘', icon: RotateCcw },
  { id: 1, label: '学情诊断', icon: BarChart3 },
  { id: 2, label: '举一反三', icon: Sparkles },
  { id: 3, label: '作业任务', icon: ClipboardList },
  { id: 4, label: '拍卷同步', icon: Camera },
]

export function StudentApp({ onLogout }: { onLogout: () => void }) {
  const [students, set] = useState<Student[]>([]),
    [id, select] = useState(0),
    [subject, change] = useState<SubjectType>('physics')
  const [daily, assign] = useState<Paper>()
  const [backward, reverse] = useState(false)
  const [tab, setTab] = useState(0),
    [focus, pick] = useState<number>(),
    [error, fail] = useState(''),
    [notice, setNotice] = useState(''),
    [uploadFiles, setUploadFiles] = useState<File[]>([]),
    [uploading, setUploading] = useState(false),
    [showPanorama, setShowPanorama] = useState(false)

  const [loading, setLoading] = useState(true)
  function go(next: number) {
    reverse(next < tab)
    setTab(next)
  }
  function changeTab(next: number) {
    if (next < 0 || next >= NAV_TABS.length) return
    go(next)
    pick(undefined)
    assign(undefined)
    setNotice('')
    window.scrollTo(0, 0)
  }
  const swipe = useSwipe((delta) => {
    if (
      !uploadFiles.length &&
      !showPanorama &&
      !uploading &&
      !document.querySelector('dialog[open]') &&
      !document.querySelector(
        'main textarea:not(:placeholder-shown),main input[placeholder]:not(:placeholder-shown)',
      ) &&
      !document.querySelector('[aria-label*="题答案"]')
    )
      changeTab(tab + delta)
  })
  useEffect(() => {
    api
      .listParentStudents()
      .then((list) => {
        set(list)
        select(list[0]?.id)
      })
      .catch((e) => fail(e.message))
      .finally(() => setLoading(false))
  }, [])

  const st = students.find((s) => s.id === id)

  return (
    <main
      {...swipe}
      className="student-shell mx-auto grid max-w-[1040px] grid-cols-[minmax(0,1fr)] gap-4 px-4 pt-[max(16px,env(safe-area-inset-top))] pb-[calc(48px+env(safe-area-inset-bottom))]"
    >
      <header className="flex flex-wrap items-center gap-2.5 justify-between">
        <div className="flex gap-2 items-center font-semibold">
          <BookOpen color="#087c6b" />
          理析学情 · 学生端
        </div>
        <Button variant="secondary" onClick={onLogout}>
          <LogOut size={16} />
          退出登录
        </Button>
      </header>

      {error && (
        <div
          role="alert"
          className="bg-red-50 border border-red-200 rounded-xl px-4 py-3 text-sm text-red-700"
        >
          {error}
        </div>
      )}

      <Notice message={notice} />
      {loading && (
        <Card>
          <Skeleton rows={5} />
        </Card>
      )}
      {st && (
        <>
          <section className="student-identity bg-white border border-slate-200 rounded-2xl p-4 space-y-3 shadow-2xs">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="flex items-center gap-2 flex-wrap">
                  <h1 className="text-lg sm:text-xl font-bold text-slate-900">
                    {st.name}同学<span className="hidden md:inline">，今天攻克哪个薄弱点？</span>
                  </h1>
                  <span className="font-mono text-xs px-2 py-0.5 rounded-md bg-teal-50 text-teal-800 border border-teal-200 font-semibold">
                    SID {st.sid}
                  </span>
                  <span className="text-xs px-2 py-0.5 rounded-md bg-slate-100 text-slate-600">
                    {st.grade_label}
                  </span>
                  {st.status !== 'active' && (
                    <span className="text-xs px-2 py-0.5 rounded-md bg-sky-50 text-sky-800">已归档</span>
                  )}
                </div>
                <p className="hidden md:block text-xs text-slate-500 mt-1">
                  连续答对 2 道变式，即可点亮知识点。
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <Button type="button" variant="glass" size="sm" onClick={() => setShowPanorama(true)}>
                  四科全景
                </Button>
                {students.length > 1 && (
                  <Select
                    aria-label="选择档案"
                    value={id}
                    onChange={(e) => {
                      select(+e.target.value)
                      pick(undefined)
                      assign(undefined)
                      go(0)
                    }}
                    className="text-xs"
                  >
                    {students.map((s) => (
                      <option value={s.id} key={s.id}>
                        {s.classroom_name} · {s.id}
                      </option>
                    ))}
                  </Select>
                )}
                <Subjects
                  value={subject}
                  change={(s) => {
                    change(s)
                    pick(undefined)
                    assign(undefined)
                    setNotice('')
                  }}
                />
              </div>
            </div>

            <SegmentedControl
              className="student-navigation ui-glass-bar"
              label="学习导航"
              value={tab}
              change={changeTab}
              options={NAV_TABS.map(({ id, label, icon: Icon }) => ({
                value: id,
                label: (
                  <>
                    <Icon size={16} />
                    <span>{label}</span>
                  </>
                ),
              }))}
            />
          </section>

          <div key={id + subject + tab} className="motion-enter tab-page" data-back={backward}>
            {tab === 0 && (
              <MistakeBook
                st={st}
                subject={subject}
                role="student"
                openTasks={(paper) => {
                  assign(paper)
                  go(3)
                  window.scrollTo(0, 0)
                }}
                train={(n) => {
                  pick(n)
                  go(2)
                  window.scrollTo(0, 0)
                }}
              />
            )}
            {tab === 1 && (
              <StudentDiagnosisView
                studentId={st.id}
                subject={subject}
                portalRole="student"
                practiceLabel="立即练 3 道同类变式 →"
                onPracticeNode={(nodeId) => {
                  pick(nodeId)
                  go(2)
                  window.scrollTo(0, 0)
                }}
              />
            )}
            {tab === 2 && st.status !== 'active' && (
              <Card>
                <EmptyState
                  title="当前档案未在读，暂时无法生成自测题"
                  action={<Button onClick={() => changeTab(3)}>查看作业任务</Button>}
                />
              </Card>
            )}
            {((tab === 2 && st.status === 'active') || tab === 3) && (
              <ExamStudioPage
                role="student"
                students={[st]}
                subject={subject}
                initialPaper={tab === 3 ? daily : undefined}
                focus={focus}
                onlyTasks={tab === 3}
              />
            )}
            {tab === 4 && (
              <form
                className="bg-white border border-slate-200 rounded-2xl p-5 sm:p-6 space-y-4"
                onSubmit={async (e) => {
                  e.preventDefault()
                  setUploading(true)
                  fail('')
                  setNotice('')
                  const f = new FormData(e.currentTarget)
                  f.set('student_id', String(id))
                  f.set('subject', subject)
                  try {
                    await api.uploadSubmission(f)
                    setUploadFiles([])
                    setNotice('试卷已成功上传解析并同步给老师，可在「今日复盘」中查看原卷与去手写空白版。')
                    go(0)
                  } catch (err) {
                    fail((err as Error).message)
                  } finally {
                    setUploading(false)
                  }
                }}
              >
                <div>
                  <h2 className="text-base font-bold text-slate-900">拍卷上传与自动去手写归档</h2>
                  <p className="text-xs text-slate-500 mt-0.5">
                    上传后自动识别错题并生成「去手写空白原题」供错题重做，同时同步至老师端。
                  </p>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">试卷 / 练习名称</label>
                  <Input
                    required
                    name="title"
                    placeholder="例如：本周物理力学随堂测"
                    className="w-full text-sm"
                  />
                </div>
                <label className="block border-2 border-dashed border-slate-300 rounded-2xl p-8 text-center cursor-pointer bg-slate-50/70 hover:border-teal-500 hover:bg-teal-50/30 transition-colors">
                  <Upload className="w-8 h-8 text-teal-700 mx-auto mb-2" />
                  <div className="text-sm font-semibold text-slate-800">
                    {uploadFiles.length > 0
                      ? `已选择 ${uploadFiles.length} 个文件：${uploadFiles.map((f) => f.name).join('、')}`
                      : '点击拍照或选择试卷图片 / PDF（最多 6 页）'}
                  </div>
                  <div className="text-xs text-slate-400 mt-1">建议光线均匀平拍，遮盖敏感个人信息</div>
                  <Input
                    type="file"
                    name="files"
                    accept="image/*,.pdf"
                    required
                    multiple
                    className="hidden"
                    onChange={(e) => setUploadFiles(Array.from(e.target.files || []))}
                  />
                </label>
                <Button variant="primary" disabled={uploading} className="w-full sm:w-auto">
                  {uploading ? '正在上传解析...' : '上传并同步给老师'}
                </Button>
              </form>
            )}
          </div>
        </>
      )}
      <AccountCenter />
      {st && (
        <StudentPanoramaModal
          studentId={showPanorama ? st.id : null}
          onClose={() => setShowPanorama(false)}
          onSelectSubject={(_sid, subj) => {
            change(subj)
            go(1)
          }}
        />
      )}
    </main>
  )
}
