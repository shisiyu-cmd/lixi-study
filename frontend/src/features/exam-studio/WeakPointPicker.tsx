import { Check, RefreshCw, Target } from 'lucide-react'
import { Button } from '../../components/ui'
import type { StudentDiagnosisReport } from '../../types'
import type { useStudio } from './useStudio'

export type PracticePoint = Pick<
  StudentDiagnosisReport['weak_points'][number],
  'knowledge_node_id' | 'code' | 'name' | 'mastery_score' | 'attempt_count' | 'correct_count' | 'top_error_type'
> & { recently_correct?: boolean }

export function WeakPointPicker({ model }: { model: ReturnType<typeof useStudio> }) {
  const {
    recipient,
    weakPractice,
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
            按已确认作答的掌握度和题量综合排序。
            {data.some((p) => p.recently_correct) && '近期连对的考点仅供手选巩固。'}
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
                    <span className="font-semibold tabular-nums text-teal-800">{point.mastery_score}%</span>
                  </span>
                  <span className="mt-1 block text-[11px] leading-4 text-slate-600">
                    {point.code} · 答对 {point.correct_count}/{point.attempt_count} 题
                    {point.recently_correct && ' · 近期连对，待巩固'}
                    {point.attempt_count === 1 && ' · 仅 1 次记录'}
                    {checked && count != null && (
                      <strong className="ml-1 text-teal-800">本次 {count} 题</strong>
                    )}
                  </span>
                  {point.top_error_type && (
                    <span className="block text-[11px] text-slate-600">常见错因 · {point.top_error_type}</span>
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
