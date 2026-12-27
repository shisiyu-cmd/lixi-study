import { action } from '../lib/api'
import type { QuestionRecord, SubmissionDetail } from '../types'
import { MathText } from './MathText'
import { Button, Hint, Input, Textarea } from './ui'

export const kinds = {
  number: '数值',
  choice: '单选',
  text: '短答',
  polynomial: '一元多项式',
  formula: '多变量符号公式',
  interval: '有限区间',
  reaction: '化学方程式',
  manual: '解答题',
  multi_blank: '多空填空',
  open_constraint: '开放性函数/表达式',
}
export type Kind = keyof typeof kinds
export const hints: Record<Kind, string> = {
  number: '输入数值或分数',
  choice: '选择一个选项',
  text: '输入答案',
  polynomial: '使用 x，如 (x+1)^2',
  formula: '支持多变量与函数，如 v0*t + 1/2*a*t^2 或 sin(pi/6)',
  interval: '如 (1,3] 或 1<x<=3',
  reaction: '如 2H2 + O2 -> 2H2O',
  manual: '填写解题过程，或在下方附上手写原卷',
  multi_blank: '按空依次填写',
  open_constraint: '写出任意一个满足全部条件的表达式（如 x+1、x^3+x+1）',
}
type SubRow = {
  label?: string
  prompt: string
  points?: number
  blank_count?: number
  kind?: string
  answer?: string
  unit?: string
}
type Row = {
  kind?: Kind
  stem: string
  choices: string[]
  unit?: string
  points?: number
  question_kind?: string
  sub_questions?: SubRow[]
  partial_credit?: boolean
}
export function ResponseField({
  item,
  i,
  value,
  change,
  disabled = false,
}: {
  item: Row
  i: number
  value: string
  change: (v: string) => void
  disabled?: boolean
}) {
  const subs = item.sub_questions || []
  const isMulti = item.question_kind === 'multi_choice'
  const isMultiBlank =
    item.kind === 'multi_blank' || item.question_kind === 'experiment' || item.question_kind === 'multi_blank'
  const isMultiPart = item.question_kind === 'essay_multi_part' && subs.length > 0
  const field = {
    value: isMultiBlank ? '' : value,
    'aria-label': '第' + (i + 1) + '题答案',
    placeholder: hints[item.kind || 'number'],
  }
  const blankParts = isMultiBlank
    ? subs.map((_, k) => String(value || '').split('||')[k]?.trim() || '')
    : []
  function setBlank(k: number, v: string) {
    const next = subs.map((_, idx) => (idx === k ? v : blankParts[idx] || ''))
    change(next.join(' || '))
  }
  return (
    <>
      <div className="flex justify-between gap-2">
        <div className="whitespace-pre-wrap break-words min-w-0">
          {i + 1}. <MathText text={item.stem} />{' '}
          {item.kind === 'number' && item.unit && '（单位 ' + item.unit + '）'}
          {isMulti && <span className="ml-1 text-xs text-teal-700 font-medium">（多项选择）</span>}
          {isMultiBlank && <span className="ml-1 text-xs text-teal-700 font-medium">（共 {subs.length} 空）</span>}
        </div>
        {item.points && <Hint className="shrink-0">{item.points} 分</Hint>}
      </div>
      {isMultiBlank ? (
        <div className="space-y-2.5 pl-1">
          {subs.map((sub, k) => (
            <div key={k} className="space-y-1">
              <div className="text-sm text-slate-700 break-words">
                <span className="font-semibold mr-1">{sub.label || `(${k + 1})`}</span>
                <MathText text={sub.prompt} />
                {sub.points ? <span className="ml-1 text-xs text-slate-400">（{sub.points} 分）</span> : null}
              </div>
              <Input
                aria-label={`第${i + 1}题第${k + 1}空`}
                value={blankParts[k] || ''}
                disabled={disabled}
                maxLength={240}
                placeholder={sub.kind === 'number' ? `输入数值${sub.unit ? '（' + sub.unit + '）' : ''}` : '输入答案'}
                onChange={(e) => setBlank(k, e.target.value)}
              />
            </div>
          ))}
        </div>
      ) : item.choices.length > 0 ? (
        <div className="flex flex-wrap items-center gap-2.5">
          {item.choices.map((v, j) => {
            const letter = 'ABCD'[j]
            const selected = isMulti
              ? value.toUpperCase().includes(letter)
              : value === letter
            return (
              <Button
                variant={selected ? 'primary' : 'secondary'}
                key={j}
                disabled={disabled}
                aria-pressed={selected}
                onClick={() => {
                  if (isMulti) {
                    const cur = value.toUpperCase().replace(/[^A-D]/g, '').split('')
                    const next = cur.includes(letter)
                      ? cur.filter((c) => c !== letter)
                      : [...cur, letter].sort()
                    change(next.join(''))
                  } else {
                    change(selected ? '' : letter)
                  }
                }}
              >
                {letter}. <MathText text={v} />
              </Button>
            )
          })}
        </div>
      ) : (
        <>
          {isMultiPart && (
            <div className="space-y-1.5 pl-1 text-sm text-slate-700">
              {subs.map((sub, k) => (
                <div key={k} className="break-words">
                  <span className="font-semibold mr-1">{sub.label || `(${k + 1})`}</span>
                  <MathText text={sub.prompt} />
                  {sub.points ? <span className="ml-1 text-xs text-slate-400">（{sub.points} 分）</span> : null}
                </div>
              ))}
            </div>
          )}
          {!disabled &&
            (item.kind === 'manual' ? (
              <Textarea
                {...field}
                className="w-full"
                rows={4}
                maxLength={3000}
                onChange={(e) => change(e.target.value)}
              />
            ) : (
              <Input {...field} className="w-full" maxLength={240} onChange={(e) => change(e.target.value)} />
            ))}
        </>
      )}
    </>
  )
}

export function Attach({ pick }: { pick: (v: File[]) => void }) {
  return (
    <label>
      附原卷（可选）
      <Input
        type="file"
        accept="image/jpeg,image/png,image/webp,.pdf"
        multiple
        onChange={(e) => pick(Array.from(e.target.files || []))}
      />
      <Hint>共 6 页以内，最多 30 MB。留给老师核对，客观题仍需填写答案。</Hint>
    </label>
  )
}

export function submitEntry(
  id: number,
  answers: string[],
  files: File[],
  meta?: {
    hints_used?: boolean[]
    expected_revision?: number
    manifest_version?: string
    slot_ids?: string[]
  },
) {
  const fd = new FormData()
  fd.set(
    'answers',
    JSON.stringify({
      answers,
      ...(meta?.hints_used?.length ? { hints_used: meta.hints_used } : {}),
      ...(meta?.expected_revision != null ? { expected_revision: meta.expected_revision } : {}),
      ...(meta?.manifest_version ? { manifest_version: meta.manifest_version } : {}),
      ...(meta?.slot_ids?.length ? { slot_ids: meta.slot_ids } : {}),
    }),
  )
  files.forEach((f) => fd.append('files', f))
  return action<SubmissionDetail>('/papers/' + id + '/entry', fd)
}

type Rubric = NonNullable<QuestionRecord['rubric']>
export function marks(q: QuestionRecord, s: SubmissionDetail, allowPending = false) {
  if (s.parser_provider !== 'rubric' || !q.rubric?.length) return undefined
  if (!allowPending && q.rubric.some((r) => r.status === 'pending'))
    throw new Error('请评定第 ' + q.question_no + ' 题的每个采分点')
  return q.rubric.map(({ status, evidence }) => ({ status, evidence }))
}
export function RubricEditor({
  q,
  change,
}: {
  q: QuestionRecord
  change: (patch: Partial<QuestionRecord>) => void
}) {
  function update(i: number, patch: Partial<Rubric[number]>) {
    const rubric = q.rubric!.map((r, k) => (k === i ? { ...r, ...patch } : r))
    change({ rubric, obtained_score: rubric.reduce((s, r) => s + r.score, 0) })
  }
  return (
    <div className="space-y-3 rounded-lg border border-slate-200 bg-white p-3">
      <b>
        按步骤评分 · {q.obtained_score} / {q.max_score} 分
      </b>
      {q.rubric?.map((r, i) => (
        <div className="grid gap-2" key={i}>
          <span>
            {i + 1}. {r.name}　{r.points} 分
          </span>
          <div className="flex flex-wrap items-center gap-2.5">
            {[
              ['hit', '全分'],
              ['partial', '半分'],
              ['miss', '未得分'],
            ].map(([v, label], j) => (
              <Button
                variant={v === r.status ? 'primary' : 'secondary'}
                key={v}
                type="button"
                aria-pressed={v === r.status}
                onClick={() => update(i, { status: v, score: r.points * (1 - j / 2) })}
              >
                {label}
              </Button>
            ))}
          </div>
          <Input
            aria-label={'第' + (i + 1) + '步评语'}
            placeholder="写下得分依据或改进建议（选填）"
            value={r.evidence}
            maxLength={200}
            onChange={(e) => update(i, { evidence: e.target.value })}
          />
        </div>
      ))}
    </div>
  )
}
