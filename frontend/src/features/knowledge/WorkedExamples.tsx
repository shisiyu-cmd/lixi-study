import { useState } from 'react'
import { Lightbulb } from 'lucide-react'
import { MathText } from '../../components/MathText'
import { Button, Collapse, TierBadge } from '../../components/ui'
import type { SelectedModel } from './useKnowledgeLibrary'

export function WorkedExamples({
  activeNode,
  activeCard,
  sm,
}: Pick<SelectedModel, 'activeNode' | 'activeCard' | 'sm'>) {
  const [expanded, update] = useState<Record<number, boolean>>({})
  return (
    <div className="p-5 sm:p-6 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-100">
        <div>
          <div className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
            <Lightbulb className="w-4 h-4 text-sky-600" />
            经典例题精讲 · {activeNode.name}
          </div>
          <p className="text-xs text-slate-500 mt-0.5">
            中档夯实例题 + 压轴变式演练：思路拆解 → 规范主解 → 快速解法 → 关键结论
          </p>
        </div>
        <span className="text-[11px] px-2 py-0.5 rounded-full bg-sky-50 text-sky-800 border border-sky-200 font-semibold">
          共 {activeCard?.worked_examples?.length || 0} 道
        </span>
      </div>

      {!activeCard?.worked_examples?.length ? (
        <div className="py-10 text-center text-xs text-slate-400">当前知识点暂无经典例题。</div>
      ) : (
        activeCard.worked_examples.map((ex, idx) => (
          <article
            key={ex.id || idx}
            className="rounded-2xl border border-slate-200 overflow-hidden bg-white"
          >
            <div className="px-4 py-3 bg-slate-50/80 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center justify-center w-6 h-6 rounded-full bg-teal-700 text-white text-[11px] font-bold">
                  {idx + 1}
                </span>
                <TierBadge tier={ex.tier} />
                <span className="text-xs font-bold text-slate-800">{ex.title || '经典例题'}</span>
              </div>
            </div>
            <div className="p-4 space-y-4">
              <div className="rounded-xl bg-slate-50/70 border border-slate-100 px-3.5 py-3 text-[13.5px] leading-relaxed text-slate-900 whitespace-pre-wrap overflow-x-auto">
                <MathText text={ex.stem} />
              </div>

              <Button
                variant="glass"
                type="button"
                aria-expanded={!!expanded[idx]}
                onClick={() => update((old) => ({ ...old, [idx]: !old[idx] }))}
              >
                {expanded[idx] ? '收起答案与精讲' : '查看答案与精讲'}
              </Button>
              <Collapse open={!!expanded[idx]}>
                <div className="grid gap-4">
                  {ex.answer && (
                    <div className="bg-emerald-50 text-emerald-900 rounded-lg p-3 text-sm">
                      参考答案　
                      <MathText text={ex.answer} />
                    </div>
                  )}
                  <div className="space-y-1.5">
                    <div className="text-[11px] font-bold text-teal-800 uppercase tracking-wide">
                      思路拆解
                    </div>
                    <ol className="space-y-1 text-xs text-slate-700 leading-relaxed list-decimal pl-5">
                      {(ex.thought_process || []).map((step, i) => (
                        <li key={i}>
                          <MathText text={step} />
                        </li>
                      ))}
                    </ol>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    <div className="rounded-xl border border-emerald-200/80 bg-emerald-50/40 p-3 space-y-1.5 overflow-x-auto">
                      <div className="text-[11px] font-bold text-emerald-800">规范主解（考场必写步骤）</div>
                      <div className="text-xs text-slate-700 leading-relaxed">
                        <MathText text={ex.solution_primary} />
                      </div>
                    </div>
                    <div className="rounded-xl border border-sky-200/80 bg-sky-50/40 p-3 space-y-1.5 overflow-x-auto">
                      <div className="text-[11px] font-bold text-sky-800">快速解法（提速与检查）</div>
                      <div className="text-xs text-slate-700 leading-relaxed">
                        <MathText text={ex.solution_fast} />
                      </div>
                    </div>
                  </div>

                  <div className="rounded-xl bg-sky-50/70 border border-sky-200/80 px-3.5 py-2.5 text-xs text-sky-950 leading-relaxed overflow-x-auto">
                    <span className="font-bold text-sky-800 mr-1.5">关键结论：</span>
                    <MathText text={ex.key_takeaway} />
                  </div>
                </div>
              </Collapse>
            </div>
          </article>
        ))
      )}
    </div>
  )
}
