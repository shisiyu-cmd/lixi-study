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
function splitMultiBlankValue(raw: string, count: number): string[] {
  const text = String(raw || '').trim()
  if (count <= 0) return []
  if (!text) return Array(count).fill('')
  if (text.startsWith('[')) {
    try {
      const arr = JSON.parse(text)
      if (Array.isArray(arr) && arr.length === count) return arr.map((x) => String(x ?? '').trim())
    } catch {
      // ignore invalid JSON
    }
  }
  const byPipe = text.split('||').map((p) => p.trim())
  if (byPipe.length === count || text.includes('||')) {
    return Array.from({ length: count }, (_, k) => byPipe[k] || '')
  }
  const bySep = text.split(/\r?\n|；|;/).map((p) => p.trim())
  if (bySep.length === count) return bySep
  if (!/[([（]/.test(text)) {
    const byComma = text.split(/[，,]/).map((p) => p.trim())
    if (byComma.length === count && byComma.every(Boolean)) return byComma
  }
  return Array.from({ length: count }, (_, k) => byPipe[k] || '')
}

export function ResponseField({
  item,
  i,
  value,
  change,
  disabled = false,
  displayParts,
}: {
  item: Row
  i: number
  value: string
  change: (v: string) => void
  disabled?: boolean
  displayParts?: { index: number; student_answer?: string | null }[]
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
    ? displayParts && displayParts.length === subs.length
      ? displayParts.map((p) => String(p.student_answer || '').trim())
      : splitMultiBlankValue(value, subs.length)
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
                placeholder={
                  sub.kind === 'number'
                    ? sub.unit
                      ? `可只填数值，也可带单位 ${sub.unit}`
                      : '输入数值或分数'
                    : '输入答案'
                }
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
              <div className="space-y-1">
                <Input
                  {...field}
                  placeholder={
                    item.kind === 'number' && item.unit
                      ? `可只填数值，也可带题目单位（${item.unit}）`
                      : field.placeholder
                  }
                  className="w-full"
                  maxLength={240}
                  onChange={(e) => change(e.target.value)}
                />
                {item.kind === 'number' && item.unit && (
                  <Hint>可只填数值，也可带题目单位（{item.unit}）</Hint>
                )}
              </div>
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

// Strict legacy fallback ONLY when backend hit lacks explicit `evidence_source`:
// never matches broad teacher prefixes like bare "单位" or "书写格式".
const LEGACY_AUTO_EVIDENCE_RE =
  /^(?:作答：|参考答案\s|标准答案\s|答案不符|数值结果与标准答案不符|未作答(?:$|[\/（(：；])|单位「|单位换算疏漏|单位换算有误|单位不匹配|书写格式或守恒条件不符|少选得|少选不得分|错选|有错选)/

export function isAutoEvidenceText(text?: string | null) {
  const s = (text || '').trim()
  return !s || LEGACY_AUTO_EVIDENCE_RE.test(s)
}

export function isAutoEvidenceStep(step: Rubric[number]) {
  if (step.evidence_source === 'teacher') return false
  if (step.evidence_source === 'auto') return true
  return isAutoEvidenceText(step.evidence)
}

export function supportsStepMarks(q: QuestionRecord, s: SubmissionDetail) {
  if (!q.rubric?.length) return false
  return s.parser_provider === 'rubric' || s.parser_provider === 'local' || (q.display_parts?.length || 0) > 0
}

export function applyScoreShortcut(
  q: QuestionRecord,
  s: SubmissionDetail,
  action: 'full' | 'zero' | number,
): { ok: true; patch: Partial<QuestionRecord> } | { ok: false; message: string } {
  const maxScore = Number(q.max_score || 0)
  const stepLocked = supportsStepMarks(q, s)
  const targetNum =
    action === 'full' ? maxScore : action === 'zero' ? 0 : Math.min(maxScore, Math.max(0, Number(action)))
  const isFull = action === 'full' || Math.abs(targetNum - maxScore) <= 0.01
  const isZero = action === 'zero' || Math.abs(targetNum) <= 0.01

  if (stepLocked && q.rubric?.length) {
    if (isFull) {
      const rubric = q.rubric.map((r) => {
        const clearAuto = isAutoEvidenceStep(r)
        return {
          ...r,
          status: 'hit' as const,
          score: Number(r.points || 0),
          evidence: clearAuto ? '' : r.evidence,
          evidence_source: clearAuto ? ('teacher' as const) : r.evidence_source,
        }
      })
      const total = Number(rubric.reduce((acc, r) => acc + Number(r.score || 0), 0).toFixed(2))
      return {
        ok: true,
        patch: { rubric, obtained_score: total, is_correct: true, teacher_verified: true },
      }
    }
    if (isZero) {
      const rubric = q.rubric.map((r) => {
        const clearAuto = isAutoEvidenceStep(r)
        return {
          ...r,
          status: 'miss' as const,
          score: 0,
          evidence: clearAuto ? '' : r.evidence,
          evidence_source: clearAuto ? ('teacher' as const) : r.evidence_source,
        }
      })
      return {
        ok: true,
        patch: { rubric, obtained_score: 0, is_correct: false, teacher_verified: true },
      }
    }
    return {
      ok: false,
      message: `第 ${q.question_no} 题为多空/采分点题，改为部分分（${targetNum}/${maxScore} 分）时请逐空评定，不能仅按数字键修改总分。`,
    }
  }

  return {
    ok: true,
    patch: {
      obtained_score: targetNum,
      is_correct: targetNum >= maxScore - 0.01,
      teacher_verified: true,
    },
  }
}

export function marks(q: QuestionRecord, s: SubmissionDetail, allowPending = false) {
  if (!supportsStepMarks(q, s) || !q.rubric?.length) return undefined
  if (
    !allowPending &&
    q.resolution_action === 'confirmed_original' &&
    q.rubric.every((r) => r.status === 'pending')
  ) {
    return undefined
  }
  if (!allowPending && q.rubric.some((r) => r.status === 'pending'))
    throw new Error('请评定第 ' + q.question_no + ' 题的每个采分点/子空')
  return q.rubric.map(({ status, evidence }) => ({ status, evidence: evidence || '' }))
}

export function buildQuestionReviewPayload(
  q: QuestionRecord,
  s: SubmissionDetail,
  opts: { confirm: boolean; overrideScore?: number },
) {
  const stepMarks = marks(q, s, !opts.confirm)
  const rawScore =
    stepMarks && q.rubric?.length
      ? Number(q.rubric.reduce((acc, r) => acc + Number(r.score || 0), 0).toFixed(2))
      : Number(opts.overrideScore ?? q.obtained_score ?? 0)
  const maxScore = Number(q.max_score || 0)
  const ok = rawScore >= maxScore - 0.01
  return {
    id: q.id,
    appeal_id: q.appeal_id ?? null,
    marks: stepMarks,
    obtained_score: rawScore,
    max_score: maxScore,
    is_correct: ok,
    error_type: ok ? null : q.error_type || null,
    ai_analysis: q.ai_analysis,
    ...(q.teacher_note !== undefined ? { teacher_note: q.teacher_note } : {}),
    ...(q.resolution_action ? { resolution_action: q.resolution_action } : {}),
    ...(q.resolution_reason ? { resolution_reason: q.resolution_reason } : {}),
    knowledge_node_ids: q.knowledge_node_ids,
    teacher_verified: opts.confirm,
  }
}

export function RubricEditor({
  q,
  change,
  label = '按步骤/逐空评分',
}: {
  q: QuestionRecord
  change: (patch: Partial<QuestionRecord>) => void
  label?: string
}) {
  const allPending = Boolean(q.rubric?.length && q.rubric.every((r) => r.status === 'pending'))
  function update(i: number, patch: Partial<Rubric[number]>) {
    const rubric = q.rubric!.map((r, k) => (k === i ? { ...r, ...patch } : r))
    const total = Number(rubric.reduce((s, r) => s + Number(r.score || 0), 0).toFixed(2))
    change({ rubric, obtained_score: total, is_correct: total >= q.max_score - 0.01 })
  }
  return (
    <div className="space-y-3 rounded-lg border border-slate-200 bg-white p-3">
      <b>
        {label} · {allPending ? '待核' : q.obtained_score} / {q.max_score} 分
      </b>
      {q.rubric?.map((r, i) => (
        <div className="grid gap-2" key={i}>
          <span className="text-sm text-slate-800 break-words">
            {i + 1}. <MathText text={r.name} />
            {r.prompt ? (
              <>
                {' · '}
                <MathText text={r.prompt} />
              </>
            ) : null}
            {'　'}
            {r.points} 分
          </span>
          <div className="flex flex-wrap items-center gap-2.5">
            {[
              ['hit', '全分'],
              ['partial', '半分'],
              ['miss', '未得分'],
            ].map(([v, btnLabel], j) => (
              <Button
                variant={v === r.status ? 'primary' : 'secondary'}
                key={v}
                type="button"
                aria-pressed={v === r.status}
                onClick={() =>
                  update(i, {
                    status: v,
                    score: Number((r.points * (1 - j / 2)).toFixed(2)),
                    ...((v !== r.status || v === 'hit') && isAutoEvidenceStep(r)
                      ? { evidence: '', evidence_source: 'teacher' }
                      : {}),
                  })
                }
              >
                {btnLabel}
              </Button>
            ))}
          </div>
          <Input
            aria-label={'第' + (i + 1) + '项评语'}
            placeholder="写下得分依据或改进建议（选填）"
            value={r.evidence}
            maxLength={200}
            onChange={(e) => update(i, { evidence: e.target.value, evidence_source: 'teacher' })}
          />
        </div>
      ))}
    </div>
  )
}
