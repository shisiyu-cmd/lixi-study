import {
  AlertTriangle,
  Beaker,
  BookMarked,
  BookOpen,
  ChevronRight,
  Compass,
  GitBranch,
  Layers,
  Lightbulb,
  Scale,
} from 'lucide-react'
import { VectorFigure } from '../../components/FigureBox'
import { ConceptQuiz } from './ConceptQuiz'
import { MathText } from '../../components/MathText'
import { Button, Pressable } from '../../components/ui'
import type { SelectedModel } from './useKnowledgeLibrary'

export function KnowledgeCardPanel({
  setQ,
  setModuleFilter,
  setOnlyTiered,
  setRightTab,
  setSelectedId,
  experiments,
  variant,
  activeNode,
  activeCard,
  openDistillForActive,
  sm,
}: Pick<
  SelectedModel,
  | 'setQ'
  | 'setModuleFilter'
  | 'setOnlyTiered'
  | 'setRightTab'
  | 'setSelectedId'
  | 'experiments'
  | 'variant'
  | 'activeNode'
  | 'activeCard'
  | 'openDistillForActive'
  | 'sm'
>) {
  return (
    <div className="p-5 sm:p-6 space-y-5">
      {activeCard?.textbook_tree_path && (
        <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-slate-500 bg-slate-50 border border-slate-200/70 rounded-xl px-3 py-2">
          <BookMarked className="w-3.5 h-3.5 text-teal-700 shrink-0" />
          {activeCard.textbook_tree_path.split('/').map((seg, i, arr) => (
            <span key={i} className="inline-flex items-center gap-1.5">
              <span className={i === arr.length - 1 ? 'font-semibold text-teal-800' : ''}>{seg}</span>
              {i < arr.length - 1 && <ChevronRight className="w-3 h-3 text-slate-300" />}
            </span>
          ))}
        </div>
      )}

      {/* Core Memory Anchor */}
      <div className="px-4 py-3 rounded-xl bg-teal-50/70 border border-teal-200/70 text-[13.5px] text-teal-950 leading-relaxed">
        <span className="font-bold text-teal-800 mr-2">核心速记：</span>
        <MathText text={activeNode.rule} />
      </div>

      {/* Clickable Prerequisites Chain */}
      {activeNode.prereq_items && activeNode.prereq_items.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="text-slate-500 font-medium inline-flex items-center gap-1">
            <GitBranch className="w-3.5 h-3.5 text-teal-700" />
            前置先修知识点（点击直达）：
          </span>
          {activeNode.prereq_items.map((pr) => (
            <Pressable
              key={pr.id}
              type="button"
              onClick={() => {
                setModuleFilter('')
                setOnlyTiered(false)
                setQ('')
                setSelectedId(pr.id)
              }}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-slate-100 hover:bg-teal-50 hover:text-teal-800 hover:border-teal-300 border border-transparent text-slate-700 font-medium transition-colors"
            >
              <span className="font-mono text-[10px] text-slate-400">{pr.code}</span>
              {pr.name}
            </Pressable>
          ))}
        </div>
      )}

      {/* Inline Parametric Diagram Preview */}
      {activeNode.figure_svg && (
        <VectorFigure svg={activeNode.figure_svg} caption={activeNode.figure_caption} badge="配套示意图" />
      )}

      {/* Editorial 2-Column Content (clean dividers, no boxed clutter) */}
      {activeCard ? (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-x-6 gap-y-5 pt-2 border-t border-slate-100">
            <section className="space-y-2 overflow-x-auto overflow-y-hidden py-0.5">
              <h4 className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-slate-800">
                <BookOpen className="w-3.5 h-3.5 text-teal-700" />
                核心概念与必备公式
              </h4>
              <ul className="grid gap-3 text-[15px] text-slate-800 leading-8 border-l-[3px] border-teal-600 pl-4">
                {activeCard.core_concepts.map((c, i) => (
                  <li key={i}>
                    <MathText text={c} />
                  </li>
                ))}
              </ul>
            </section>

            <section className="space-y-2 overflow-x-auto overflow-y-hidden py-0.5">
              <h4 className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-slate-800">
                <Compass className="w-3.5 h-3.5 text-teal-700" />
                中高考高频解题模型
              </h4>
              <ul className="space-y-2 text-[13.5px] text-slate-700 leading-relaxed list-disc pl-4">
                {activeCard.problem_models.map((m, i) => (
                  <li key={i}>
                    <MathText text={m} />
                  </li>
                ))}
              </ul>
            </section>

            <section className="space-y-2 pt-4 border-t border-slate-100 overflow-x-auto overflow-y-hidden py-0.5">
              <h4 className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-slate-700">
                <Layers className="w-3.5 h-3.5 text-slate-500" />
                适用前提与边界条件
              </h4>
              <ul className="space-y-1.5 text-xs text-slate-600 leading-relaxed list-disc pl-4">
                {activeCard.applicable_conditions.map((c, i) => (
                  <li key={i}>
                    <MathText text={c} />
                  </li>
                ))}
              </ul>
            </section>

            <section className="md:col-span-2 space-y-2 pt-4 border-t border-slate-100 overflow-x-auto overflow-y-hidden py-0.5">
              <h4 className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-rose-700">
                <AlertTriangle className="w-3.5 h-3.5 text-rose-600" />
                中高考高频易错陷阱
              </h4>
              <ul className="pitfall-list">
                {activeCard.common_pitfalls.map((p, i) => (
                  <li key={i}>
                    <MathText text={p} />
                  </li>
                ))}
              </ul>
            </section>
          </div>

          {activeCard.concept_check && (
            <ConceptQuiz key={activeNode.id} check={activeCard.concept_check} />
          )}

          <div className="flex flex-wrap items-center gap-2 pt-3 border-t border-slate-100">
            <span className="text-[11px] text-slate-400 mr-1">延伸学习：</span>
            <Button variant="glass" size="sm"
              type="button"
              onClick={() => setRightTab('examples')}
            >
              <Lightbulb className="w-3.5 h-3.5" /> 经典例题 {activeCard.worked_examples?.length || 0} 道
            </Button>
            <Button variant="glass" size="sm"
              type="button"
              onClick={() => setRightTab('confusion')}
            >
              <Scale className="w-3.5 h-3.5" /> 易混辨析表 {activeCard.confusion_table?.length || 0} 组
            </Button>
            <Button variant="glass" size="sm"
              type="button"
              onClick={() => setRightTab('experiments')}
            >
              <Beaker className="w-3.5 h-3.5" /> 实验专题库
            </Button>
          </div>
        </>
      ) : (
        <div className="p-8 rounded-xl border border-dashed border-slate-200 text-center space-y-2">
          <p className="text-sm text-slate-600">该知识点尚未写入人教版精讲卡片</p>
          <Button variant="primary" size="sm" type="button" onClick={openDistillForActive}>
            立即蒸馏此章节
          </Button>
        </div>
      )}
    </div>
  )
}
