import { useState } from 'react'
import { Button, Card, Hint } from '../../components/ui'
import { action } from '../../lib/api'
import { type Student, type SubjectType } from '../../types'

import type { KP, Paper, Role } from '../exam-studio/models'
import { useData } from '../shared/useData'
type FocusPoint = KP & {
  state: string
  mastery: number | null
  evidence: {
    exam: string
    number: string
    lost: number
    missed: string[]
    error: string | null
    tip: string
  }[]
}
type Plan = { route: FocusPoint[]; weak: FocusPoint[]; passed: FocusPoint[]; due: number }
export function DailyPlan({
  st,
  subject,
  role,
  version,
  openTasks,
}: {
  st: Student
  subject: SubjectType
  role: Role
  version: number
  openTasks?: (paper: Paper) => void
}) {
  const { data, error } = useData<Plan>('/students/' + st.id + '/plan?subject=' + subject, version)
  const [msg, set] = useState(''),
    [busy, wait] = useState(false)
  if (error) return <p role="alert">{error}</p>
  if (!data) return null
  const goal = data.route[data.route.length - 1]
  const evidence = goal?.evidence[0]
  if (!goal && !data.passed.length) return null
  async function train() {
    wait(true)
    try {
      const paper = await action<Paper>('/students/' + st.id + '/remedy', { subject, target: goal!.id })
      set(
        '已安排《' +
          paper.title +
          '》，共 ' +
          paper.items.length +
          ' 题。' +
          (role === 'teacher' ? '请在作业跟踪中查看。' : '学生可从「作业与任务」打开。'),
      )
      openTasks?.(paper)
    } catch (e) {
      set((e as Error).message)
    } finally {
      wait(false)
    }
  }
  return (
    <Card>
      <div className="flex flex-wrap items-center gap-2.5 justify-between">
        <h2>{goal ? '今日计划 · 20 分钟' : '阶段进展'}</h2>
        <Hint>
          到期 {data.due} 题　近期连对 {data.passed.length} 项
        </Hint>
      </div>
      {goal && (
        <>
          <div className="rounded-lg bg-slate-50 text-sm text-slate-700 p-3.5">
            <div className="flex flex-wrap items-center gap-2.5 justify-between">
              <strong>{goal.name}</strong>
              <span>
                {goal.state} · 掌握度 {goal.mastery ?? '—'}%
              </span>
            </div>
            {evidence && (
              <p>
                《{evidence.exam}》第 {evidence.number} 题失 {evidence.lost} 分 ·{' '}
                {evidence.missed.length
                  ? '需要补上「' + evidence.missed.join('、') + '」'
                  : evidence.error || '回看解题过程'}
              </p>
            )}
          </div>
          <div className="grid sm:grid-cols-3 gap-4">
            <div>
              <Hint>05 分钟 · {data.route.length > 1 ? '先补基础' : '回顾要点'}</Hint>
              <p>{data.route[0].rule || data.route[0].name}</p>
            </div>
            <div>
              <Hint>10 分钟 · 独立练习</Hint>
              <p>
                {goal.chapter} · {goal.name}，尝试连续答对两道变式。
              </p>
            </div>
            <div>
              <Hint>05 分钟 · 对照订正</Hint>
              <p>重做原题，对照解析写出失分原因和关键步骤。</p>
            </div>
          </div>
          {goal.rule && st.status === 'active' && (
            <div className="flex flex-wrap items-center gap-2.5">
              <Button variant="primary" disabled={busy} onClick={train}>
                {role === 'student' ? '开始今日练习' : '安排巩固练习'}
              </Button>
              <Hint>未交卷时会沿用同一份练习。</Hint>
            </div>
          )}
          {msg && <p role="status">{msg}</p>}
        </>
      )}
      {data.weak.length > 1 && (
        <details>
          <summary>其余待巩固知识点 · {data.weak.length - 1}</summary>
          {data.weak.slice(1).map((k) => (
            <p key={k.id}>
              {k.name} · {k.state} · {k.mastery}%
            </p>
          ))}
        </details>
      )}
      {!!data.passed.length && (
        <p className="achievement text-teal-700">{data.passed.map((k) => k.name + '（' + k.state + '）').join('、')}</p>
      )}
    </Card>
  )
}
