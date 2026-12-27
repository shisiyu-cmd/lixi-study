import { useRef, useState } from 'react'
import { Button, Select } from '../../components/ui'
import { action } from '../../lib/api'
import type { Classroom, Student } from '../../types'
import type { Paper } from './models'

type Props = { paper: Paper; students: Student[]; classes: Classroom[]; disabled: boolean }

export function DraftDispatch({ paper, students, classes, disabled }: Props) {
  const [target, select] = useState('')
  const [sending, setSending] = useState(false)
  const [receipt, setReceipt] = useState('')
  const [error, setError] = useState('')
  const requests = useRef(new Map<string, string>())
  const choices = [
    ...students.filter(s => s.stage === paper.stage && s.status === 'active')
      .map(s => ({ key: 'student/' + s.id, label: s.name + ' · ' + s.sid })),
    ...classes.filter(c => c.stage === paper.stage && c.student_count > 0)
      .map(c => ({ key: 'classroom/' + c.id, label: '整班 · ' + c.name + ' · ' + c.grade_label })),
  ]
  const recipient = choices.find(c => c.key === target)
  const pending = paper.items.filter(q => q.needs_teacher_review ||
    (!q.teacher_approved && /^(agent|ai-verified|ai-innovation):/.test(q.provider ?? ''))).length

  async function send() {
    if (!recipient || sending || disabled || pending || !paper.revision) return
    const [scope, id] = target.split('/')
    setSending(true)
    setError('')
    try {
      const requestKey = requests.current.get(target) ?? crypto.randomUUID()
      requests.current.set(target, requestKey)
      const res = await action<{ id: number; count: number }>('/paper-drafts/' + paper.id + '/dispatch', {
        expected_revision: paper.revision, scope, target: Number(id), request_key: requestKey,
      })
      setReceipt('已派发给 ' + recipient.label + '，共 ' + res.count + ' 份。可在作业跟踪中查看 #' + res.id)
    } catch (e) {
      setError(e instanceof Error ? e.message : '暂时无法派发，请重试')
    } finally {
      setSending(false)
    }
  }

  return (
    <section aria-label="派发已保存的试卷" className="rounded-xl border border-teal-200 bg-teal-50/60 px-4 py-3 space-y-2">
      <div className="flex flex-wrap items-center gap-3">
        <div className="grow text-sm font-medium text-teal-950">
          第 {paper.revision} 版 · {paper.total} 分
          <p className="text-xs font-normal mt-1 text-teal-800">
            {pending ? '还有 ' + pending + ' 题待核准' : '保留题目、顺序和分值。派发后修改草稿不影响学生卷。'}
          </p>
        </div>
        <div className="min-w-0 w-full sm:w-52">
          <Select aria-label="派发对象" value={target} disabled={sending || !choices.length}
            onChange={e => { select(e.target.value); setReceipt(''); setError('') }}>
            <option value="">{choices.length ? '选择学生或班级' : '本学段暂无在读学生'}</option>
            {choices.map(c => <option key={c.key} value={c.key}>{c.label}</option>)}
          </Select>
        </div>
        <Button disabled={disabled || !!pending || !recipient || !!receipt || !paper.revision}
          loading={sending} onClick={() => void send()}>派发当前版本</Button>
      </div>
      {receipt && <p role="status" className="text-xs text-teal-900">{receipt}</p>}
      {error && <p role="alert" className="text-xs text-red-800">{error}</p>}
    </section>
  )
}
