import { CheckCircle2, Eraser } from 'lucide-react'
import { useState } from 'react'
import { CropFigure, VectorFigure } from '../../components/FigureBox'
import { MathText } from '../../components/MathText'
import {
  Button,
  Card,
  EmptyState,
  Hint,
  Modal,
  Pressable,
  SegmentedControl,
  Skeleton,
  Textarea,
} from '../../components/ui'
import { action, api } from '../../lib/api'
import {
  type QuestionRecord,
  type Student,
  type SubjectType,
  type SubmissionDetail,
  type SubmissionListItem,
} from '../../types'

import type { KP, Paper, Role } from '../exam-studio/models'
import { Evidence, PageImage } from '../grading/Evidence'
import { useData } from '../shared/useData'
import { DailyPlan } from './DailyPlan'
import { RetryBox } from './RetryBox'
type Mistake = QuestionRecord & {
  retry: boolean
  exam: string
  submission: number
  due: string | null
  ready: boolean
  step: number
  retrievability?: number | null
  stability_days?: number | null
  forgetting_risk?: 'critical' | 'warning' | 'stable' | null
  assessment?: 'normal' | 'suspect' | 'resolved' | string
  reason_code?: string | null
  reason_detail?: string | null
}
export function MistakeBook({
  st,
  subject,
  role,
  train,
  openTasks,
}: {
  st: Student
  subject: SubjectType
  role: Role
  openTasks?: (paper: Paper) => void
  train?: (id: number) => void
}) {
  const [version, refresh] = useState(0),
    [opened, open] = useState<SubmissionDetail>(),
    [error, fail] = useState(''),
    [today, only] = useState(false)
  const path = '?subject=' + subject
  const list = useData<Mistake[]>('/students/' + st.id + '/mistakes' + path, version, true)
  const subs = useData<SubmissionListItem[]>('/submissions' + path + '&student_id=' + st.id, version)
  const bank = useData<KP[]>('/catalog' + path + '&stage=' + st.stage)
  const [detail, expand] = useState<number>()
  const [cleanRedoId, setCleanRedoId] = useState<number | null>(null)
  const [view, setView] = useState(false)
  const [appealTarget, setAppealTarget] = useState<QuestionRecord | null>(null)
  const [appealReason, setAppealReason] = useState('')
  const [appealing, setAppealing] = useState(false)
  async function read(id: number) {
    try {
      open(await api.getSubmissionDetail(id))
      setView(true)
      window.scrollTo({ top: 0, behavior: 'smooth' })
    } catch (e) {
      fail((e as Error).message)
    }
  }
  async function submitAppeal(e: React.FormEvent) {
    e.preventDefault()
    if (!appealTarget || !appealReason.trim() || !opened) return
    setAppealing(true)
    try {
      await action('/questions/' + appealTarget.id + '/appeal', { reason: appealReason.trim() })
      setAppealTarget(null)
      setAppealReason('')
      await read(opened.id)
    } catch (e) {
      fail((e as Error).message)
    } finally {
      setAppealing(false)
    }
  }
  const err = error || list.error || subs.error
  return (
    <div className="space-y-4">
      <DailyPlan st={st} subject={subject} role={role} version={version} openTasks={openTasks} />
      <SegmentedControl
        label="复盘方式"
        value={view ? 1 : 0}
        change={(v) => setView(v === 1)}
        options={[
          { value: 0, label: '教材错题本' },
          { value: 1, label: '逐卷复盘' },
        ]}
      />
      {err && <p role="alert">{err}</p>}
      {view ? (
        <Card>
          {opened ? (
            <>
              <div className="flex flex-wrap items-center gap-2.5 justify-between">
                <h2>
                  {opened.exam_title} ·{' '}
                  {opened.status === 'review_needed' ||
                  (opened.questions.length > 0 &&
                    opened.questions.every(
                      (q) => q.feedback_state === 'pending_key_review' || q.feedback_state === 'pending_review',
                    ))
                    ? '待核对'
                    : opened.questions.some(
                          (q) => q.feedback_state === 'pending_key_review' || q.feedback_state === 'pending_review',
                        )
                      ? '部分题目待核对'
                      : opened.total_obtained + '/' + opened.total_max}
                </h2>
                <Button variant="ghost" size="sm" onClick={() => open(undefined)}>
                  返回原卷列表
                </Button>
              </div>
              {opened.raw_images.map((_, i) => (
                <PageImage id={opened.id} key={i} index={i} />
              ))}
              {opened.questions.map((q) => {
                const fbState =
                  q.feedback_state || (q.rubric?.some((r) => r.status === 'pending') ? 'pending_review' : 'confirmed')
                const isPendingKey = fbState === 'pending_key_review'
                const isPending = isPendingKey || fbState === 'pending_review'
                const displayText =
                  q.display_analysis !== undefined && q.display_analysis !== null
                    ? q.display_analysis
                    : isPending
                      ? ''
                      : q.ai_analysis || ''
                return (
                  <div key={q.id} className="space-y-2 border-t border-slate-100 pt-4">
                    <b>
                      第 {q.question_no} 题　
                      {isPendingKey
                        ? '参考答案核对中'
                        : isPending
                          ? '待复核'
                          : fbState === 'corrected'
                            ? `教师已更正 · ${q.obtained_score} / ${q.max_score} 分`
                            : q.obtained_score + ' / ' + q.max_score + ' 分'}
                    </b>
                    <p className="break-words">
                      <MathText text={q.stem_latex} />
                    </p>
                    <Evidence q={q} id={opened.id} />
                    <div className="text-xs text-slate-500">
                      作答　
                      {q.display_parts && q.display_parts.length > 0 ? (
                        <div className="mt-1 space-y-0.5 pl-2 border-l-2 border-slate-200 text-slate-700">
                          {q.display_parts.map((pt) => (
                            <div key={pt.index} className="break-words">
                              <span className="font-semibold">{pt.label}：</span>
                              <MathText text={pt.student_answer || '未作答'} />
                            </div>
                          ))}
                        </div>
                      ) : (
                        <MathText text={q.student_answer_summary || '未作答'} />
                      )}
                    </div>
                    {displayText && (
                      <div className="rounded-lg bg-slate-50 text-sm text-slate-700 p-3.5 break-words">
                        <MathText text={displayText} />
                      </div>
                    )}
                    {role === 'student' &&
                      (q.appeal ? (
                        <Hint>已申请复核 · {q.appeal}</Hint>
                      ) : (
                        <Button
                          variant="ghost"
                          size="sm"
                          type="button"
                          onClick={() => {
                            setAppealTarget(q)
                            setAppealReason('')
                          }}
                        >
                          对本题得分有疑问
                        </Button>
                      ))}
                  </div>
                )
              })}
            </>
          ) : (
            <>
              <h2>我的试卷</h2>
              {subs.data?.map((s) => (
                <Pressable
                  key={s.id}
                  onClick={() => read(s.id)}
                  className="border-t border-slate-100 pt-4 flex flex-wrap items-center gap-2.5 justify-between text-left"
                >
                  <span>
                    {s.exam_title} <Hint>{s.exam_date}</Hint>
                  </span>
                  <b>
                    {s.status === 'confirmed' && s.total_obtained + '/' + s.total_max}　
                    {teacherLabel(s.status)}
                  </b>
                </Pressable>
              ))}
              {!subs.data && !subs.error && <Skeleton />}
              {subs.data?.length === 0 && (
                <EmptyState title="暂无试卷" description="提交第一份作业后，可在这里回看原卷与评分。" />
              )}
            </>
          )}
        </Card>
      ) : (
        <Card>
          {(() => {
            const allRows = list.data || []
            const suspectRows = role === 'teacher' ? allRows.filter((q) => q.assessment === 'suspect') : []
            const normalRows = allRows.filter((q) => q.assessment !== 'suspect')
            return (
              <>
                {suspectRows.length > 0 && (
                  <div className="mb-4 rounded-xl border border-amber-300 bg-amber-50/85 p-3.5 space-y-2.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <strong className="text-sm text-amber-950">
                        历史判分待核 · {suspectRows.length} 题（已隔离，不计入正式错题与薄弱点）
                      </strong>
                    </div>
                    {suspectRows.map((sq) => (
                      <div key={sq.id} className="rounded-lg bg-white/90 border border-amber-200 p-3 space-y-1.5 text-xs">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold text-slate-900">
                            {sq.exam} · 第 {sq.question_no} 题
                          </span>
                          <Button variant="secondary" size="sm" onClick={() => read(sq.submission)}>
                            查看原卷详情
                          </Button>
                        </div>
                        {sq.reason_detail && <p className="text-amber-900">{sq.reason_detail}</p>}
                        <div className="text-slate-700 break-words">
                          <MathText text={sq.stem_latex} />
                        </div>
                      </div>
                    ))}
                  </div>
                )}
                <div className="flex flex-wrap items-center gap-2.5 justify-between">
                  <h2>今日复习 · {normalRows.filter((q) => q.ready).length} 题</h2>
                  <Button variant="ghost" size="sm" onClick={() => only(!today)}>
                    {today ? '查看全部' : '只看今天'}
                  </Button>
                </div>

                {!list.data && !list.error && <Skeleton />}
                {list.data && !normalRows.some((q) => !today || q.ready) && (
                  <EmptyState
                    title={today ? '今天的复习已完成' : '暂时没有错题'}
                    description={today ? '可以回看往期记录，或继续练习。' : '确认成绩后，失分的题目会在这里归档。'}
                    action={today ? <Button onClick={() => only(false)}>查看全部</Button> : undefined}
                  />
                )}
                {Array.from(groupMistakes(normalRows, bank.data || [], today)).map(([chapter, items]) => (
            <details key={chapter} open className="border-t border-slate-100 pt-3">
              <summary className="text-slate-800">
                {chapter}　<Hint>{items.length} 题</Hint>
              </summary>
              {items.map(({ q, kp }) => {
                return (
                  <div className="border-t border-slate-100 pt-4 space-y-3" key={q.id}>
                    <div className="flex flex-wrap items-center gap-2.5 justify-between">
                      <strong>{kp?.name || q.knowledge_node_names.join(' · ') || '待标注'}</strong>
                      <div className="flex items-center gap-2">
                        {q.retrievability != null && (
                          <span
                            className={`text-[11px] font-semibold px-2 py-0.5 rounded-md border ${
                              q.forgetting_risk === 'critical'
                                ? 'bg-rose-50 text-rose-700 border-rose-200'
                                : q.forgetting_risk === 'warning'
                                  ? 'bg-sky-50 text-sky-800 border-sky-200'
                                  : 'bg-emerald-50 text-emerald-700 border-emerald-200'
                            }`}
                          >
                            FSRS 记忆保留 {q.retrievability}% · 稳定度 {q.stability_days}天
                          </span>
                        )}
                        <Hint>{q.ready ? '今日到期' : q.due ? '下次 ' + q.due : '已复习 4 次'}</Hint>
                      </div>
                    </div>
                    <Hint>
                      {q.exam} · 第 {q.question_no} 题
                    </Hint>
                    <div className={cleanRedoId === q.id ? 'grid gap-4 lg:grid-cols-2' : 'space-y-3'}>
                      {cleanRedoId === q.id && (
                        <div className="rounded-lg border border-teal-200 bg-teal-50/40 p-3 space-y-2">
                          <div className="text-xs font-medium text-teal-900 flex items-center gap-1.5">
                            <Eraser className="w-3.5 h-3.5" />
                            原题对照 · 试着独立演算
                          </div>
                          {q.crop ? (
                            <CropFigure initialClean submissionId={q.submission} questionId={q.id} />
                          ) : q.figure_svg ? (
                            <VectorFigure svg={q.figure_svg} caption={q.figure_caption} />
                          ) : (
                            <div className="text-xs text-slate-600 bg-white rounded p-2.5 border border-slate-200">
                              <MathText text={q.stem_latex} />
                            </div>
                          )}
                        </div>
                      )}
                      <div className="space-y-3 min-w-0">
                        <p>
                          <MathText text={q.stem_latex} />
                        </p>
                        {q.retry && role === 'student' && (
                          <RetryBox id={q.id} changed={() => refresh((v) => v + 1)} />
                        )}
                        {detail === q.id && (
                          <div className="rounded-lg bg-slate-50 text-sm text-slate-700 p-3.5 space-y-1.5 break-words">
                            <MathText text={q.student_answer_summary} />
                            {(q.display_analysis || q.ai_analysis) && (
                              <div>
                                <MathText text={q.display_analysis || q.ai_analysis || ''} />
                              </div>
                            )}
                            {kp && <p>{kp.rule}</p>}
                          </div>
                        )}
                      </div>
                    </div>
                    <div className="flex flex-wrap items-center gap-2.5">
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => expand(detail === q.id ? undefined : q.id)}
                      >
                        {detail === q.id ? '隐藏解析' : '对照解析'}
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => setCleanRedoId(cleanRedoId === q.id ? null : q.id)}
                      >
                        <Eraser size={13} />
                        {cleanRedoId === q.id ? '收起空白原题' : '去手写重做'}
                      </Button>
                      <Button variant="ghost" size="sm" onClick={() => read(q.submission)}>
                        看原卷
                      </Button>
                      {train && kp && st.status === 'active' && (
                        <Button variant="secondary" onClick={() => train(kp.id)}>
                          练同类题
                        </Button>
                      )}
                      {role === 'student' && !q.retry && q.ready && (
                        <div className="inline-flex flex-wrap items-center gap-1.5" role="group" aria-label="FSRS 复习掌握度反馈">
                          {(
                            [
                              ['again', '没记住', 'ghost'],
                              ['hard', '有点难', 'ghost'],
                              ['good', '已掌握', 'secondary'],
                              ['easy', '很熟练', 'ghost'],
                            ] as const
                          ).map(([rating, label, variant]) => (
                            <Button
                              key={rating}
                              size="sm"
                              variant={variant}
                              onClick={() =>
                                action('/questions/' + q.id + '/practice', { rating })
                                  .then(() => refresh(version + 1))
                                  .catch((e) => fail(e.message))
                              }
                            >
                              {rating === 'good' && <CheckCircle2 size={14} />}
                              {label}
                            </Button>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                )
              })}
            </details>
          ))}
              </>
            )
          })()}
        </Card>
      )}
      <Modal
        open={Boolean(appealTarget)}
        title={appealTarget ? `申请复核第 ${appealTarget.question_no} 题得分` : '申请复核'}
        description="说明你认为应得分的步骤或判分疑问，任课老师会在复核队列中优先处理。"
        onClose={() => setAppealTarget(null)}
      >
        <form onSubmit={submitAppeal} className="space-y-3">
          <Textarea
            rows={4}
            required
            placeholder="例如：第 2 步已经列出动能定理方程且代入正确，仅最后单位换算笔误，希望老师复核步骤分。"
            value={appealReason}
            onChange={(e) => setAppealReason(e.target.value)}
            className="w-full text-sm"
          />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" type="button" onClick={() => setAppealTarget(null)}>
              取消
            </Button>
            <Button variant="primary" type="submit" disabled={appealing || !appealReason.trim()}>
              {appealing ? '提交中…' : '提交复核申请'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  )
}

function teacherLabel(status: string) {
  return status === 'confirmed' ? '已批改' : '待复核'
}

function groupMistakes(rows: Mistake[], bank: KP[], today: boolean) {
  const groups = new Map<string, { q: Mistake; kp?: KP }[]>()
  for (const q of rows) {
    if (today && !q.ready) continue
    const kp = bank.find((n) => q.knowledge_node_ids.includes(n.id))
    const chapter = kp ? (kp.book_title || '第 ' + kp.book + ' 册') + ' · ' + kp.chapter : '待归类'
    if (!groups.has(chapter)) groups.set(chapter, [])
    groups.get(chapter)!.push({ q, kp })
  }
  return groups
}
