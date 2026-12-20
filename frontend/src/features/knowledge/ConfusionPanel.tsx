import { AlertTriangle, Scale } from 'lucide-react'
import { MathText } from '../../components/MathText'
import { DataTable } from '../../components/ui'
import type { SelectedModel } from './useKnowledgeLibrary'

export function ConfusionPanel({
  data,
  activeNode,
  activeCard,
  sm,
}: Pick<SelectedModel, 'data' | 'activeNode' | 'activeCard' | 'sm'>) {
  return (
    <div className="p-5 sm:p-6 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-100">
        <div>
          <div className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
            <Scale className="w-4 h-4 text-rose-600" />
            易混概念辨析表 · {activeNode.name}
          </div>
          <p className="text-xs text-slate-500 mt-0.5">
            概念 A（易错做法）vs 概念 B（规范理解）：核心差异 + 题干识别信号
          </p>
        </div>
        <span className="text-[11px] px-2 py-0.5 rounded-full bg-rose-50 text-rose-800 border border-rose-200 font-semibold">
          共 {activeCard?.confusion_table?.length || 0} 组
        </span>
      </div>

      {!activeCard?.confusion_table?.length ? (
        <div className="py-10 text-center text-xs text-slate-400">当前知识点暂无易混辨析表。</div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-200">
          <DataTable responsive className="w-full table-fixed border-collapse text-xs">
            <thead>
              <tr className="bg-slate-50 text-slate-600">
                <th className="text-left font-bold px-3 py-2.5 border-b border-slate-200 w-[22%]">
                  概念 A · 易错做法
                </th>
                <th className="text-left font-bold px-3 py-2.5 border-b border-slate-200 w-[22%]">
                  概念 B · 规范理解
                </th>
                <th className="text-left font-bold px-3 py-2.5 border-b border-slate-200 w-[30%]">
                  核心区别
                </th>
                <th className="text-left font-bold px-3 py-2.5 border-b border-slate-200 w-[26%]">
                  题干信号
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 align-top">
              {activeCard.confusion_table.map((row, i) => (
                <tr key={i} className="hover:bg-slate-50/60">
                  <td data-label="易错做法" className="px-3 py-3 text-rose-900 leading-relaxed">
                    <MathText text={row.concept_a} />
                  </td>
                  <td data-label="规范理解" className="px-3 py-3 text-emerald-900 leading-relaxed">
                    <MathText text={row.concept_b} />
                  </td>
                  <td data-label="核心区别" className="px-3 py-3 text-slate-700 leading-relaxed">
                    <MathText text={row.difference} />
                  </td>
                  <td data-label="题干信号" className="px-3 py-3 text-slate-700 leading-relaxed">
                    <MathText text={row.exam_cue} />
                  </td>
                </tr>
              ))}
            </tbody>
          </DataTable>
        </div>
      )}

      {activeCard?.common_pitfalls?.length ? (
        <div className="rounded-xl bg-rose-50/50 border border-rose-200/80 p-3.5 space-y-1.5">
          <div className="text-xs font-bold text-rose-800 flex items-center gap-1.5">
            <AlertTriangle className="w-3.5 h-3.5" /> 高频失分陷阱速查
          </div>
          <ul className="space-y-1.5 text-xs text-rose-950/90 leading-relaxed list-disc pl-4">
            {activeCard.common_pitfalls.map((p, i) => (
              <li key={i}>
                <MathText text={p} />
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  )
}
