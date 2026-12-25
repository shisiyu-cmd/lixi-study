import { Bot, Check, Copy, Loader2, ShieldCheck, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { VectorFigure } from '../../components/FigureBox'
import { MathText } from '../../components/MathText'
import { Button, Input, Pressable, TierBadge } from '../../components/ui'
import type { LibraryModel } from './useKnowledgeLibrary'

export function VariantPanel({
  variantTier,
  setVariantTier,
  variantChoice,
  setVariantChoice,
  variantBusy,
  variant,
  variantErr,
  pendingVariantJob,
  generateAIVariant,
  sm,
}: Pick<
  LibraryModel,
  | 'variantTier'
  | 'setVariantTier'
  | 'variantChoice'
  | 'setVariantChoice'
  | 'variantBusy'
  | 'variant'
  | 'variantErr'
  | 'pendingVariantJob'
  | 'generateAIVariant'
  | 'sm'
>) {
  const [copiedJob, setCopiedJob] = useState(false)
  return (
    <div className="p-5 sm:p-6 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-slate-100">
        <div>
          <div className="text-sm font-bold text-slate-900">单点科学验算变式命题工坊</div>
          <p className="text-xs text-slate-500 mt-0.5">
            基于当前人教版精讲卡实时生成原创变式题，经多学科科学沙箱（SymPy / 化学守恒 /
            物理边界）验算无误后输出
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg bg-slate-100 p-0.5 text-xs">
            {(
              [
                ['basic', '基础'],
                ['medium', '中档'],
                ['hard', '压轴'],
              ] as const
            ).map(([t, lbl]) => (
              <Pressable
                key={t}
                type="button"
                onClick={() => setVariantTier(t)}
                className={`px-2.5 py-1 rounded-md font-semibold ${
                  variantTier === t ? 'bg-white text-teal-800 shadow-xs' : 'text-slate-600'
                }`}
              >
                {lbl}
              </Pressable>
            ))}
          </div>
          <label className="inline-flex items-center gap-1.5 text-xs text-slate-600 px-2">
            <Input
              type="checkbox"
              checked={variantChoice}
              onChange={(e) => setVariantChoice(e.target.checked)}
              className="accent-teal-700"
            />
            单选题
          </label>
          <Button
            variant="primary"
            size="sm"
            type="button"
            disabled={variantBusy}
            onClick={generateAIVariant}
          >
            {variantBusy ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Sparkles className="w-3.5 h-3.5" />
            )}
            {variantBusy ? '命题与沙箱验算中...' : '试出一道验算变式'}
          </Button>
        </div>
      </div>

      {pendingVariantJob && (
        <div role="status" className="rounded-xl border border-teal-200 bg-teal-50/85 p-3 flex flex-wrap items-center justify-between gap-2 text-xs text-teal-950">
          <div className="flex items-center gap-2">
            <Bot className="w-4 h-4 text-teal-700 shrink-0" />
            <span>
              已派发给全局 Agent「{pendingVariantJob.target_agent_name}」生成情境变式（任务 #{pendingVariantJob.id}），通过本地验算后将自动替换下方预览。
            </span>
          </div>
          <Button
            variant="glass"
            size="sm"
            type="button"
            onClick={() => {
              void navigator.clipboard?.writeText(pendingVariantJob.prompt).then(() => {
                setCopiedJob(true)
                window.setTimeout(() => setCopiedJob(false), 1600)
              })
            }}
          >
            {copiedJob ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
            {copiedJob ? '已复制指令' : '复制任务指令'}
          </Button>
        </div>
      )}

      {variantErr && (
        <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-lg p-3">
          {variantErr}
        </div>
      )}

      {!variant && !variantBusy && (
        <div className="py-10 text-center text-xs text-slate-400">
          点击右上角「试出一道验算变式」即可现场检验本知识点的命题与程序验算质量。
        </div>
      )}

      {variant && (
        <div className="exam-paper-sheet p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-2.5 border-b border-slate-100 font-sans">
            <div className="flex items-center gap-2">
              <TierBadge tier={variant.tier} />
              <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-full border border-emerald-200">
                <ShieldCheck className="w-3.5 h-3.5" />
                科学沙箱已验算通过
              </span>
            </div>
            <span className="text-[11px] text-slate-400 font-mono">{variant.provider}</span>
          </div>

          <div className="text-[15px] leading-relaxed text-slate-900">
            <MathText text={variant.stem} />
          </div>

          {variant.figure_svg && <VectorFigure svg={variant.figure_svg} caption={variant.figure_caption} />}

          {variant.choices && variant.choices.length > 0 && (
            <div className="grid grid-cols-2 gap-2.5 pl-3 text-sm">
              {variant.choices.map((opt, idx) => (
                <div key={idx} className="py-1">
                  <span className="font-bold mr-1.5">{'ABCD'[idx]}.</span>
                  <MathText text={opt} />
                </div>
              ))}
            </div>
          )}

          <div className="pt-3 border-t border-slate-100 space-y-2 text-xs font-sans">
            <div>
              <span className="font-bold text-emerald-700">标准答案：</span>
              <span className="font-mono font-bold text-slate-900">
                {variant.key} {variant.unit}
              </span>
              {variant.verify_expr && (
                <span className="ml-3 text-slate-400 font-mono">验算式：{variant.verify_expr}</span>
              )}
            </div>
            {variant.solution && (
              <div className="text-slate-700 leading-relaxed">
                <span className="font-bold text-slate-800">参考解析：</span>
                <MathText text={variant.solution} />
              </div>
            )}
            {variant.rubric && variant.rubric.length > 0 && (
              <div className="flex flex-wrap gap-1.5 pt-1">
                {variant.rubric.map((step, i) => (
                  <span key={i} className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 text-[11px]">
                    采分点 {i + 1}：<MathText text={step.name} />（{step.points} 分）
                  </span>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
