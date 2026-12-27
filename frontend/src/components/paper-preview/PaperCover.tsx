import type { Paper } from '../../features/exam-studio/models'

export function PaperCover({
  paper,
  isStudentSheet,
  sections,
  compact = false,
}: {
  paper: Paper
  isStudentSheet: boolean
  sections: number
  compact?: boolean
}) {
  const firstItem = paper.items[0] as Record<string, unknown> | undefined
  const examTag = paper.exam_tag || (firstItem?.exam_tag as string) || '标准化测评'
  const durationMin =
    (firstItem?.duration_min as number) || (paper.total >= 120 ? 120 : paper.total >= 90 ? 75 : 45)
  const secCols = ['一', '二', '三', '四'].slice(0, Math.max(1, Math.min(4, sections)))
  return (
    <div className={compact ? 'space-y-1.5 text-center border-b border-slate-300 pb-2.5' : 'space-y-2.5 text-center border-b border-slate-300 pb-5'}>
      {isStudentSheet && (
        <div className={`text-left font-bold tracking-widest text-slate-600 ${compact ? 'text-[10.5px]' : 'text-xs'}`}>
          绝密 ★ 启用前
        </div>
      )}
      <div className={`${compact ? 'text-[11px]' : 'text-xs'} text-slate-600 tracking-wide`}>{examTag}</div>
      <h2 className={`${compact ? 'text-[17px]' : 'text-xl'} font-bold text-slate-950 tracking-wide`}>
        {paper.title}
        {!isStudentSheet && '（教师解析与采分标准）'}
      </h2>
      <div className={`${compact ? 'text-[11px] gap-x-4' : 'text-xs gap-x-5'} text-slate-600 flex flex-wrap items-center justify-center gap-y-0.5 font-sans`}>
        <span>满分：{paper.total} 分</span>
        <span>考试时间：{durationMin} 分钟</span>
        <span>{paper.mode === 'draft' ? '学生 ID：________' : '对象：' + paper.name}</span>
        <span>卷号：#{paper.id}</span>
      </div>

      {isStudentSheet && (
        <div className={`${compact ? 'pt-1 space-y-1.5' : 'pt-2 space-y-3'} text-left font-sans`}>
          <div className={`border border-slate-300 rounded ${compact ? 'px-2.5 py-1 text-[10.5px] leading-snug' : 'px-3.5 py-2 text-[11.5px] leading-relaxed'} text-slate-600 bg-slate-50/40`}>
            <strong className="text-slate-800">注意事项：</strong>
            1. 答题前，考生务必将姓名、班级及学生 ID 填写在左侧密封线内及答题卡指定位置； 2.
            选择题请规范填写选项字母或填涂答题卡，非选择题须写出必要文字说明、方程式与演算步骤； 3.
            严禁在密封线内作答，保持卷面整洁。
          </div>
          <div className="flex justify-center">
            <table className={`border-collapse border border-slate-400 ${compact ? 'text-[11px]' : 'text-xs'} text-center`}>
              <thead>
                <tr className="bg-slate-50">
                  <th className={`border border-slate-400 font-semibold ${compact ? 'px-2.5 py-0.5' : 'px-3 py-1'}`}>题号</th>
                  {secCols.map((c) => (
                    <th key={c} className={`border border-slate-400 font-semibold ${compact ? 'px-3 py-0.5' : 'px-4 py-1'}`}>
                      {c}
                    </th>
                  ))}
                  <th className={`border border-slate-400 font-semibold ${compact ? 'px-3 py-0.5' : 'px-4 py-1'}`}>总分</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td className={`border border-slate-400 text-slate-500 ${compact ? 'px-2.5 py-0.5' : 'px-3 py-1.5'}`}>得分</td>
                  {secCols.map((c) => (
                    <td key={c} className={`border border-slate-400 ${compact ? 'px-3 py-0.5' : 'px-4 py-1.5'}`} />
                  ))}
                  <td className={`border border-slate-400 ${compact ? 'px-3 py-0.5' : 'px-4 py-1.5'}`} />
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
