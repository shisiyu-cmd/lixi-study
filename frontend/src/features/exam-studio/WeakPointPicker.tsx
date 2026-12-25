import { Check, RefreshCw, Target } from 'lucide-react'
import { Button } from '../../components/ui'
import type { StudentDiagnosisReport } from '../../types'
import type { useStudio } from './useStudio'

export type PracticePoint = Pick<
  StudentDiagnosisReport['weak_points'][number],
  'knowledge_node_id' | 'code' | 'name' | 'mastery_score' | 'attempt_count' | 'correct_count' | 'top_error_type'
> & {
  recently_correct?: boolean
  distinct_families_correct?: number
  independent_correct_count?: number
  assisted_correct_count?: number
  same_family_repeat_correct?: boolean
  transfer_verified?: boolean
  retest_due?: boolean
  next_retest_date?: string | null
  last_evidence_date?: string | null
  evidence_status?: 'focus' | 'observe' | 'retest_due'
  recommended_purpose?: 'consolidation' | 'transfer' | 'error_retest'
  reason_text?: string
}

const PURPOSE_LABELS: Record<string, string> = {
  auto: '智能匹配',
  consolidation: '同法巩固',
  transfer: '迁移检测',
  error_retest: '错因复测',
}

export function WeakPointPicker({ model }: { model: ReturnType<typeof useStudio> }) {
  const {
    recipient,
    weakPractice,
    practicePurpose,
    setPracticePurpose,
    pointQuery,
    refreshPoints,
    chooseWeakPoints,
    clearNodeIds,
    selectedNodeIds,
    busy,
    planData,
    planMatches,
    practiceIssue,
  } = model
  if (!recipient) return null
  const { data, error } = pointQuery
  const selected = weakPractice ? selectedNodeIds : []
  const recommended = data?.filter((p) => !p.recently_correct).slice(0, 3).map((p) => p.knowledge_node_id) ?? []
  return (
    <section
      aria-label="薄弱点专项"
      className="min-w-0 space-y-2 rounded-xl border border-teal-200 bg-teal-50/60 p-3"
    >
      <div className="flex items-center gap-1.5">
        <Target className="size-4 shrink-0 text-teal-700" />
        <h4 className="min-w-0 flex-1 text-sm font-semibold text-teal-950">{recipient.name} · 薄弱点专项</h4>
        <button
          type="button"
          aria-label="刷新学情"
          title="刷新学情"
          disabled={busy}
          className="rounded-lg p-1.5 text-teal-800 hover:bg-teal-100"
          onClick={refreshPoints}
        >
          <RefreshCw className="size-3.5" />
        </button>
      </div>
      {error ? (
        <p className="text-xs text-rose-700" role="alert">
          {error}，请刷新学情。
        </p>
      ) : !data ? (
        <p role="status" className="text-xs text-slate-600">
          正在读取已确认的作答…
        </p>
      ) : !data.length ? (
        <p className="text-xs leading-5 text-slate-600">
          暂无掌握度低于 75% 的已确认考点。可手动指定知识点，或在复核完成后刷新。
        </p>
      ) : (
        <>
          <p className="text-xs leading-5 text-slate-600">
            仅依据已确认且无未决申诉的作答排序；两种不同问法独立答对才转入观察。
            {!weakPractice && (model.blueprint ? '选点后切换为 3 题专项练习。' : '选点后仅练所选考点。')}
          </p>
          <div className="max-h-56 space-y-1.5 overflow-y-auto">
            {data.map((point) => {
              const nid = point.knowledge_node_id
              const checked = selected.includes(nid)
              const count = planData?.slots.filter((slot) => slot.node_id === nid).length
              return (
                <button
                  key={nid}
                  type="button"
                  aria-pressed={checked}
                  disabled={busy}
                  onClick={() =>
                    chooseWeakPoints(checked ? selected.filter((id) => id !== nid) : [...selected, nid])
                  }
                  className={`block w-full rounded-lg border px-2.5 py-2 text-left transition-colors ${
                    checked
                      ? 'border-teal-600 bg-white text-teal-950'
                      : 'border-transparent bg-white/80 text-slate-800 hover:border-teal-300'
                  }`}
                >
                  <span className="flex items-center gap-1.5 text-xs">
                    <span
                      className={`grid size-4 shrink-0 place-items-center rounded border ${
                        checked ? 'border-teal-700 bg-teal-700 text-white' : 'border-slate-300'
                      }`}
                    >
                      {checked && <Check className="size-3" />}
                    </span>
                    <strong className="min-w-0 flex-1">{point.name}</strong>
                    {point.evidence_status === 'retest_due' && (
                      <span className="rounded-full bg-rose-50 border border-rose-200 px-1.5 py-0.2 text-[10px] text-rose-700">
                        到期复测
                      </span>
                    )}
                    {point.evidence_status === 'observe' && (
                      <span className="rounded-full bg-emerald-50 border border-emerald-200 px-1.5 py-0.2 text-[10px] text-emerald-700">
                        观察期
                      </span>
                    )}
                    {point.same_family_repeat_correct && !point.transfer_verified && (
                      <span className="rounded-full bg-amber-50 border border-amber-200 px-1.5 py-0.2 text-[10px] text-amber-800">
                        待迁移
                      </span>
                    )}
                    <span className="font-semibold tabular-nums text-teal-800">{point.mastery_score}%</span>
                  </span>
                  <span className="mt-1 block text-[11px] leading-4 text-slate-600">
                    {point.code} · 答对 {point.correct_count}/{point.attempt_count} 题
                    {(point.distinct_families_correct ?? 0) > 0 && ` · 独立过关 ${point.distinct_families_correct} 种问法`}
                    {point.recently_correct && ' · 已过迁移'}
                    {point.attempt_count === 1 && ' · 仅 1 次记录'}
                    {checked && count != null && (
                      <strong className="ml-1 text-teal-800">本次 {count} 题</strong>
                    )}
                  </span>
                  {point.reason_text ? (
                    <span className="mt-0.5 block text-[11px] leading-4 text-slate-500">
                      推荐依据：{point.reason_text}
                    </span>
                  ) : (
                    point.top_error_type && (
                      <span className="block text-[11px] text-slate-600">常见错因 · {point.top_error_type}</span>
                    )
                  )}
                </button>
              )
            })}
          </div>
          {recommended.length > 0 && <Button
            type="button"
            size="sm"
            variant="glass"
            disabled={busy}
            onClick={() => chooseWeakPoints(recommended)}
          >
            选最弱的 {recommended.length} 项
          </Button>}
        </>
      )}
      {weakPractice && (
        <>
          <div className="flex flex-wrap items-center gap-1 pt-0.5" role="group" aria-label="专项训练目的">
            <span className="text-[11px] font-medium text-teal-900 mr-1">训练目的：</span>
            {(['auto', 'consolidation', 'transfer', 'error_retest'] as const).map((pKey) => (
              <button
                key={pKey}
                type="button"
                disabled={busy}
                aria-pressed={practicePurpose === pKey}
                onClick={() => setPracticePurpose(pKey)}
                className={`rounded-full px-2 py-0.5 text-[11px] border transition-colors ${
                  practicePurpose === pKey
                    ? 'border-teal-700 bg-teal-700 text-white font-medium'
                    : 'border-teal-200 bg-white text-teal-900 hover:border-teal-400'
                }`}
              >
                {PURPOSE_LABELS[pKey]}
              </button>
            ))}
          </div>
          <div className="flex items-center justify-between gap-2 text-xs text-teal-900">
            <strong>已选 {selected.length} 项 · 每项至少 1 题</strong>
            <button
              type="button"
              className="shrink-0 underline underline-offset-2"
              disabled={busy}
              onClick={clearNodeIds}
            >
              退出专项
            </button>
          </div>
          {practiceIssue && (
            <p className="text-xs text-amber-900" role="status">
              {practiceIssue}
            </p>
          )}
          {planData && !planMatches && (
            <p role="alert" className="text-xs text-rose-700">
              计划未覆盖全部薄弱点，请重新规划。
            </p>
          )}
        </>
      )}
    </section>
  )
}
