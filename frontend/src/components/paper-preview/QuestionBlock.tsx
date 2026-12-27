import type { PaperItem } from '../../features/exam-studio/models'
import { figureWidthPx, type Layout } from '../../features/exam-studio/paperSpecs'
import { VectorFigure } from '../FigureBox'
import { MathText } from '../MathText'
import { TierBadge } from '../ui'

export type SectionInfo = {
  title: string
  start: number
  count: number
  per: number | null
  points: number
  note: string
}

export function QuestionBlock({
  item,
  idx,
  secInfo,
  isStudentSheet,
  layout,
  density = 0,
}: {
  item: PaperItem
  idx: number
  secInfo?: SectionInfo
  isStudentSheet: boolean
  layout: Layout
  density?: 0 | 1 | 2 | 3
}) {
  const sec = secInfo?.title
  const narrow = layout === 'a4_double'
  const a3 = layout === 'a3_double'
  const isLongChoice = (item.choices || []).some((c) => String(c).length > (narrow ? 7 : 14))
  const figWidth = item.figure_svg ? figureWidthPx(item, layout, density) : 0
  const stemCls = a3
    ? [
        'text-[13.5px] leading-[1.48] text-slate-900',
        'text-[12.6px] leading-[1.4] text-slate-900',
        'text-[11.8px] leading-[1.34] text-slate-900',
        'text-[11px] leading-[1.28] text-slate-900',
      ][density]
    : 'text-[14.5px] leading-relaxed text-slate-900'
  const subCls = a3
    ? [
        'pl-4 space-y-0.5 text-[13px] leading-[1.42] text-slate-800',
        'pl-4 space-y-0.5 text-[12.2px] leading-[1.36] text-slate-800',
        'pl-4 space-y-0.5 text-[11.5px] leading-[1.3] text-slate-800',
        'pl-3.5 space-y-0 text-[10.8px] leading-[1.24] text-slate-800',
      ][density]
    : 'pl-5 space-y-1 text-[14px] text-slate-800'
  const choiceCls = a3
    ? [
        'pl-4 grid gap-x-5 gap-y-1 text-[13px]',
        'pl-4 grid gap-x-4 gap-y-0.5 text-[12.2px]',
        'pl-4 grid gap-x-4 gap-y-0.5 text-[11.5px]',
        'pl-3.5 grid gap-x-3 gap-y-0 text-[10.8px]',
      ][density]
    : 'pl-5 grid gap-x-6 gap-y-1.5 text-[14px]'
  const secHeadCls = a3 && density >= 1 ? 'pt-1.5 pb-0.5 border-b border-slate-200' : 'pt-2.5 pb-1 border-b border-slate-200'
  const secTitleCls = a3 && density >= 2 ? 'text-[13px] font-bold text-slate-950' : a3 ? 'text-[14px] font-bold text-slate-950' : 'text-[15px] font-bold text-slate-950'
  return (
    <div className="stage-question">
      {secInfo && sec && (
        <div className={secHeadCls}>
          <span className={secTitleCls}>{sec}</span>
          <span className={`ml-2 ${a3 && density >= 2 ? 'text-[11px]' : 'text-xs'} text-slate-600 font-sans`}>
            本题共 {secInfo.count} 小题
            {secInfo.per !== null && <>，每小题 {secInfo.per} 分</>}，共 {secInfo.points} 分。{secInfo.note}
          </span>
        </div>
      )}

      <div className={a3 && density >= 2 ? 'space-y-1' : a3 ? 'space-y-1.5' : 'space-y-2'}>
        <div className={stemCls}>
          <span className="font-bold mr-1">{idx + 1}.</span>
          {!isStudentSheet && item.is_innovation && (
            <span className="no-print inline-flex items-center mr-1.5 px-1.5 py-0.5 rounded bg-sky-100 text-sky-900 border border-sky-200 font-sans text-[11px] font-semibold align-middle">
              {item.innovation_label || '创新题'}
            </span>
          )}
          {item.points ? <span className="text-slate-700 mr-1">（{item.points} 分）</span> : null}
          <MathText text={item.stem} />
          {item.external_id && item.source_note && (
            <span className="mt-1 block break-all text-[11px] text-slate-500">{item.source_note}</span>
          )}
          {!isStudentSheet && item.question_kind === 'multi_choice' && (
            <span className="ml-1.5 text-xs font-sans font-semibold text-teal-700">（多项选择）</span>
          )}
          {!isStudentSheet && item.question_kind === 'experiment' && (
            <span className="ml-1.5 text-xs font-sans font-semibold text-teal-700">（实验探究）</span>
          )}
          {!isStudentSheet && (
            <span className="no-print inline-flex items-center gap-1.5 ml-2 align-middle font-sans">
              <TierBadge tier={item.tier || 'basic'} />
              <span className="text-[11px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-500">
                {item.name}
              </span>
              {item.provider?.startsWith('teacher-bank:') && (
                <span className="text-[10.5px] font-semibold px-1.5 py-0.5 rounded bg-teal-50 text-teal-800 border border-teal-200">
                  校本题库
                </span>
              )}
              {(item.needs_teacher_review || (item.provider?.startsWith('open-bank:') && !item.verified)) && (
                <span
                  title="来自 10.7 万本地开源题包（已自带解析），导出或派发前建议核对答案"
                  className="text-[10.5px] font-semibold px-1.5 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200"
                >
                  本地题包 · 待核对
                </span>
              )}
            </span>
          )}
        </div>

        {item.figure_svg &&
          (isStudentSheet ? (
            <div className="mx-auto py-0.5 text-center" style={{ width: figWidth, maxWidth: '100%' }}>
              <div
                className="w-full [&_svg]:block [&_svg]:w-full [&_svg]:h-auto"
                dangerouslySetInnerHTML={{ __html: item.figure_svg }}
              />
              {item.figure_caption && (
                <div className="text-[10.5px] text-slate-500 mt-0.5 font-sans">{item.figure_caption}</div>
              )}
            </div>
          ) : (
            <div className="mx-auto py-0.5 font-sans flex justify-center">
              <VectorFigure svg={item.figure_svg} caption={item.figure_caption} maxWidthPx={figWidth} />
            </div>
          ))}

        {item.sub_questions && item.sub_questions.length > 0 && (
          <div className={subCls}>
            {item.sub_questions.map((sub, k) => (
              <div key={k} className="flex gap-1.5 items-start">
                <span className="font-semibold shrink-0">{sub.label || `(${k + 1})`}</span>
                <span className="break-words min-w-0 flex-1">
                  <MathText text={sub.prompt} />
                  {!isStudentSheet && sub.answer && (
                    <span className="ml-1.5 font-mono text-xs text-emerald-700">
                      【<MathText text={String(sub.answer)} />
                      {sub.unit ? ' ' + sub.unit : ''}】
                    </span>
                  )}
                </span>
                {sub.points ? (
                  <span className="text-xs text-slate-500 shrink-0">（{sub.points} 分）</span>
                ) : null}
              </div>
            ))}
          </div>
        )}

        {item.choices && item.choices.length > 0 && (
          <div
            className={`${choiceCls} ${
              isLongChoice ? (narrow ? 'grid-cols-1' : 'grid-cols-2') : narrow ? 'grid-cols-2' : 'grid-cols-4'
            }`}
          >
            {item.choices.map((opt, j) => (
              <div key={j} className={a3 && density >= 2 ? 'py-0' : 'py-0.5'}>
                <span className="font-semibold mr-1">{'ABCD'[j]}.</span>
                <MathText text={opt} />
              </div>
            ))}
          </div>
        )}

        {isStudentSheet && !item.choices?.length && item.kind === 'manual' && (
          a3 && density >= 3 ? (
            <div className="pl-4 text-[11px] text-slate-400 font-sans">解：</div>
          ) : (
            <div
              className={`ml-4 border border-slate-300/90 rounded text-xs text-slate-400 font-sans ${
                a3
                  ? [
                      'mt-1 px-2.5 py-1.5 min-h-[46px]',
                      'mt-1 px-2 py-1 min-h-[28px]',
                      'mt-0.5 px-2 py-0.5 min-h-[18px]',
                      'mt-0.5 px-2 py-0.5 min-h-[14px]',
                    ][density]
                  : 'mt-2 p-3 min-h-[84px]'
              }`}
            >
              解：
            </div>
          )
        )}

        {isStudentSheet && !item.choices?.length && item.kind === 'multi_blank' && (
          <div className="pl-5 text-xs text-slate-500 font-sans">
            答：
            {(item.sub_questions || []).map((_, k) => `(${k + 1}) __________`).join('　')}
          </div>
        )}

        {isStudentSheet && !item.choices?.length && item.kind !== 'manual' && item.kind !== 'multi_blank' && (
          <div className="pl-5 text-xs text-slate-500 font-sans">
            答：________________________________________
          </div>
        )}

        {!isStudentSheet && (
          <div className="ml-4 rounded-lg bg-emerald-50/50 border border-emerald-200/70 p-3 space-y-1.5 text-xs font-sans">
            <div className="text-slate-800 leading-relaxed">
              <strong className="text-emerald-800 mr-1">【参考答案与解析】</strong>
              {item.key && (
                <span className="font-mono font-bold text-emerald-900 mr-2">
                  <MathText text={String(item.key)} /> {item.unit || ''}
                </span>
              )}
              {!isStudentSheet && item.question_kind === 'multi_choice' && (
                <span className="text-emerald-700 mr-2">（多选，少选且无错选按比例得部分分）</span>
              )}
              <MathText text={item.solution || ''} />
            </div>
            {item.rubric && item.rubric.length > 0 && (
              <div className="flex flex-wrap gap-1.5 pt-1 border-t border-emerald-200/60">
                {item.rubric.map((st, sIdx) => (
                  <span
                    key={sIdx}
                    className="px-2 py-0.5 rounded bg-white border border-emerald-200/80 text-slate-700 text-[11px]"
                  >
                    采分点 {sIdx + 1}：<MathText text={st.name} />（{st.points} 分）
                  </span>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
