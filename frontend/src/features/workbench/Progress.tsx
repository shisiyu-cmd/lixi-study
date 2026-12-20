import { ChevronRight, FileSpreadsheet, RefreshCw } from 'lucide-react'
import { useState } from 'react'
import {
  Button,
  Card,
  ConfirmDialog,
  EmptyState,
  Hint,
  Input,
  Notice,
  Select,
  Skeleton,
  type ConfirmState,
} from '../../components/ui'
import { action, download } from '../../lib/api'
import { STAGE_LABELS, type StageType, type SubjectType } from '../../types'

import { ExamStats } from '../exam-studio/ExamStats'
import { useData } from '../shared/useData'
import { Entry } from './Entry'
type Assignment = {
  id: number
  title: string
  date: string
  due: string | null
  mode: string
  stage: StageType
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
export function Progress({
  onCreate,
  subject,
  initialId,
  review,
  changed,
}: {
  subject: SubjectType
  onCreate: () => void
  initialId?: number
  review: (id: number) => void
  changed: () => void
}) {
  const [id, select] = useState(initialId),
    [rev, bump] = useState(0),
    [msg, note] = useState(''),
    [busy, wait] = useState(false),
    [entry, open] = useState<number>(),
    [confirmDlg, setConfirmDlg] = useState<ConfirmState>(null)
  const { data, error } = useData<Assignment[]>('/assignments/progress?subject=' + subject, rev)
  const exam = data?.find((e) => e.id === id) || data?.[0]
  function done(message: string) {
    open(undefined)
    note(message)
    bump((v) => v + 1)
    changed()
  }
  function upload(file: File) {
    if (!exam) return
    setConfirmDlg({
      title: '导入整班答案表',
      message: '确认导入《' + exam.title + '》的作答？空白行会跳过，部分留空的题目按未作答处理。',
      onConfirm: async () => {
        const form = new FormData()
        form.set('file', file)
        wait(true)
        try {
          const r = await action<{ count: number; reviews: number }>(
            '/assignments/' + exam.id + '/sheet',
            form,
          )
          done('已录入 ' + r.count + ' 份，待复核 ' + r.reviews + ' 份。')
        } catch (e) {
          note((e as Error).message)
        } finally {
          wait(false)
        }
      },
    })
  }
  const submitted = exam?.students.filter((s) => s.submission).length || 0
  const pending = exam?.students.filter((s) => s.status === 'review_needed').length || 0
  return (
    <Card>
      <ConfirmDialog state={confirmDlg} onClose={() => setConfirmDlg(null)} />
      <div className="flex flex-wrap items-center gap-2.5 justify-between">
        <h2>派发记录{data && ' · ' + data.length}</h2>
        <Button
          variant="secondary"
          disabled={busy}
          onClick={() => {
            bump(rev + 1)
            note('')
          }}
        >
          <RefreshCw size={15} />
          刷新
        </Button>
      </div>
      <Notice message={msg} />
      {error && <p role="alert">{error}</p>}
      {!data && !error && <Skeleton />}
      {data?.length === 0 && (
        <EmptyState
          title="该学科暂无作业"
          description="在试卷工坊或智能出卷派发后，可在这里查看进度。"
          action={
            <Button variant="primary" onClick={onCreate}>
              去出卷
            </Button>
          }
        />
      )}
      {exam && (
        <>
          <Select
            aria-label="选择作业"
            disabled={busy}
            value={exam.id}
            onChange={(e) => {
              select(Number(e.target.value))
              open(undefined)
              note('')
            }}
          >
            {data?.map((e) => (
              <option value={e.id} key={e.id}>
                #{e.id}　{e.title} · {STAGE_LABELS[e.stage]} · {e.date}
              </option>
            ))}
          </Select>
          <div className="flex flex-wrap items-center gap-2.5 justify-between">
            <h2>{exam.title}</h2>
            <Hint>
              {exam.count} 题 · {exam.total} 分　{exam.due ? '截止 ' + exam.due : '不限时'}
            </Hint>
          </div>
          <div className="rounded-lg bg-slate-50 text-sm text-slate-700 p-3.5 space-y-2">
            <div className="flex flex-wrap items-center gap-2.5 justify-between">
              <b>
                已交 {submitted} / {exam.students.length}
              </b>
              <span>
                待复核 {pending}　已确认 {submitted - pending}
              </span>
            </div>
            <div className="h-1.5 bg-teal-900/10 rounded-full">
              <div
                className="h-full rounded-full bg-teal-700"
                style={{ width: (100 * submitted) / exam.students.length + '%' }}
              />
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <Button
              variant="secondary"
              onClick={() =>
                download('/papers/' + exam.students[0].id + '/pdf/zip', exam.title + '.zip').catch((e) =>
                  note(e.message),
                )
              }
            >
              整套 PDF
            </Button>
            {['class', 'custom', 'single'].includes(exam.mode) && submitted < exam.students.length && (
              <>
                <Button
                  variant="secondary"
                  onClick={() =>
                    download('/assignments/' + exam.id + '/sheet', exam.title + '-答案录入.xlsx').catch((e) =>
                      note(e.message),
                    )
                  }
                >
                  <FileSpreadsheet size={16} />
                  下载答案表
                </Button>
                <label className="cursor-pointer text-teal-800 underline underline-offset-4">
                  导入 Excel
                  <Input
                    type="file"
                    className="sr-only left-0 top-0"
                    accept=".xlsx"
                    disabled={busy}
                    onChange={(e) => {
                      const f = e.target.files?.[0]
                      if (f) upload(f)
                      e.target.value = ''
                    }}
                  />
                </label>
              </>
            )}
          </div>
          {['class', 'custom'].includes(exam.mode) && <ExamStats id={exam.id} key={exam.id} />}
          {exam.students.map((s) => (
            <div key={s.id} className="border-t border-slate-100 pt-4 space-y-3">
              <div className="flex flex-wrap items-center gap-2.5 justify-between">
                <div className="inline-flex flex-wrap items-baseline gap-2">
                  <b>{s.name}</b>
                  <Hint>
                    {s.sid} · 卷号 {s.id}
                  </Hint>
                </div>
                <div className="flex flex-wrap items-center gap-2.5">
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() =>
                      download('/papers/' + s.id + '/pdf/word', s.name + '-' + exam.title + '.docx').catch(
                        (e) => note(e.message),
                      )
                    }
                  >
                    试卷 Word
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() =>
                      download('/papers/' + s.id + '/pdf/answers', s.name + '-解析.docx').catch((e) =>
                        note(e.message),
                      )
                    }
                  >
                    解析 Word
                  </Button>
                  {s.submission ? (
                    <Button variant="secondary" onClick={() => review(s.submission!)}>
                      {s.status === 'confirmed' ? s.score + ' 分 · 查看' : '待复核'}
                      <ChevronRight size={15} />
                    </Button>
                  ) : (
                    <Button variant="primary" onClick={() => open(entry === s.id ? undefined : s.id)}>
                      {entry === s.id ? '收起' : '代录答案'}
                    </Button>
                  )}
                </div>
              </div>
              {entry === s.id && !s.submission && <Entry id={s.id} done={done} />}
            </div>
          ))}
        </>
      )}
    </Card>
  )
}
