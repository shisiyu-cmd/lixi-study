import { Beaker, Loader2 } from 'lucide-react'
import { SUBJECT_META } from '../../types'
import { VectorFigure } from '../../components/FigureBox'
import { MathText } from '../../components/MathText'
import type { SelectedModel } from './useKnowledgeLibrary'

export function ExperimentsPanel({
  stage,
  experiments,
  expLoading,
  expErr,
  setActiveExpId,
  activeNode,
  activeExperiment,
  sm,
}: Pick<
  SelectedModel,
  | 'stage'
  | 'experiments'
  | 'expLoading'
  | 'expErr'
  | 'setActiveExpId'
  | 'activeNode'
  | 'activeExperiment'
  | 'sm'
>) {
  return (
    <div className="p-5 sm:p-6 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-100">
        <div>
          <div className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
            <Beaker className="w-4 h-4 text-sky-600" />
            人教版教材必做实验专题库
          </div>
          <p className="text-xs text-slate-500 mt-0.5">
            实验原理 · 参数化装置 SVG · 操作步骤 · 数据处理公式 · 误差分析口诀
          </p>
        </div>
        <span className="text-[11px] px-2 py-0.5 rounded-full bg-sky-50 text-sky-800 border border-sky-200 font-semibold">
          {stage === 'senior' ? '高中' : '初中'}
          {sm.label} · {experiments.length} 个实验
        </span>
      </div>

      {expErr && (
        <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-lg p-3">{expErr}</div>
      )}

      {expLoading && !experiments.length ? (
        <div className="py-10 text-center text-xs text-slate-400 inline-flex items-center justify-center gap-2 w-full">
          <Loader2 className="w-4 h-4 animate-spin" /> 正在加载实验专题库…
        </div>
      ) : !activeExperiment ? (
        <div className="py-10 text-center text-xs text-slate-400">当前学科暂未收录教材必做实验。</div>
      ) : (
        <>
          <div className="flex flex-wrap gap-1.5">
            {experiments.map((exp) => {
              const isCurrent = activeExperiment.id === exp.id
              const isNodeMatched = exp.node_code === activeNode.code
              return (
                <button
                  key={exp.id}
                  type="button"
                  onClick={() => setActiveExpId(exp.id)}
                  className={`text-left px-2.5 py-1.5 rounded-lg border text-[11px] font-medium transition-colors max-w-full ${
                    isCurrent
                      ? 'bg-sky-700 text-white border-sky-700'
                      : 'bg-white text-slate-600 border-slate-200 hover:bg-sky-50 hover:border-sky-200'
                  }`}
                >
                  <span className="font-mono text-[10px] opacity-80 mr-1">{exp.node_code}</span>
                  {exp.title.replace(' · 教材必做实验', '')}
                  {isNodeMatched && (
                    <span
                      className={`ml-1.5 text-[10px] px-1 py-0 rounded ${
                        isCurrent ? 'bg-white/20 text-white' : 'bg-teal-50 text-teal-700'
                      }`}
                    >
                      当前知识点
                    </span>
                  )}
                </button>
              )
            })}
          </div>

          <div className="rounded-2xl border border-slate-200 overflow-hidden">
            <div className="px-4 py-3 bg-sky-50/60 border-b border-sky-100 flex flex-wrap items-center justify-between gap-2">
              <div>
                <div className="text-sm font-bold text-slate-900">{activeExperiment.title}</div>
                <div className="text-[11px] text-slate-500 mt-0.5">
                  {activeExperiment.node_code} · {SUBJECT_META[activeExperiment.subject].label} ·{' '}
                  {activeExperiment.stage === 'senior' ? '高中' : '初中'}
                  {activeExperiment.node_code === activeNode.code && (
                    <span className="ml-2 text-teal-700 font-semibold">当前知识点对应必做实验</span>
                  )}
                </div>
              </div>
            </div>

            <div className="p-4 space-y-4">
              {activeExperiment.figure_svg && (
                <VectorFigure
                  svg={activeExperiment.figure_svg}
                  caption={activeExperiment.figure_caption || '参数化实验装置图'}
                  badge="参数化实验装置 SVG"
                />
              )}

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                <section className="rounded-xl border border-teal-200/70 bg-teal-50/40 p-3.5 space-y-1.5 overflow-x-auto">
                  <div className="text-[11px] font-bold text-teal-800">实验原理</div>
                  <div className="text-slate-700 leading-relaxed">
                    <MathText text={activeExperiment.principle} />
                  </div>
                </section>

                <section className="rounded-xl border border-slate-200 bg-white p-3.5 space-y-1.5">
                  <div className="text-[11px] font-bold text-slate-700">实验器材</div>
                  <div className="flex flex-wrap gap-1.5">
                    {(activeExperiment.apparatus || []).map((tool, i) => (
                      <span
                        key={i}
                        className="px-2 py-0.5 rounded-md bg-slate-100 text-slate-700 text-[11px]"
                      >
                        {tool}
                      </span>
                    ))}
                  </div>
                </section>

                <section className="rounded-xl border border-slate-200 bg-white p-3.5 space-y-2 md:row-span-2">
                  <div className="text-[11px] font-bold text-slate-700">实验步骤</div>
                  <ol className="space-y-2 text-slate-700 leading-relaxed list-decimal pl-4">
                    {(activeExperiment.steps || []).map((step, i) => (
                      <li key={i}>
                        <MathText text={step} />
                      </li>
                    ))}
                  </ol>
                </section>

                <section className="rounded-xl border border-sky-200/70 bg-sky-50/40 p-3.5 space-y-1.5 overflow-x-auto">
                  <div className="text-[11px] font-bold text-sky-800">数据处理公式</div>
                  <div className="text-slate-700 leading-relaxed">
                    <MathText text={activeExperiment.data_formula} />
                  </div>
                </section>
              </div>

              <section className="rounded-xl border border-sky-200/80 bg-sky-50/60 p-3.5 text-xs leading-relaxed text-sky-950">
                <div className="text-[11px] font-bold text-sky-800 mb-1">误差分析口诀与注意事项</div>
                <MathText text={activeExperiment.error_tips} />
              </section>
            </div>
          </div>
        </>
      )}
    </div>
  )
}
