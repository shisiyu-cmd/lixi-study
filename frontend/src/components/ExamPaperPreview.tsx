import { ExportMenu } from '../features/exam-studio/ExportMenu'
import { Eye, FileSpreadsheet, FileText, Table2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { bookTitleOf, type KP, type Paper, type PaperItem } from '../features/exam-studio/models'
import { VectorFigure } from './FigureBox'
import { MathText } from './MathText'
import { Button, DataTable, Input, Select, SegmentedControl, TierBadge } from './ui'

interface Props {
  paper: Paper
  onDownload: (kind: string, layout?: string) => Promise<void> | void
  onClose: () => void
  editable?: boolean
  busy?: boolean
  catalog?: KP[]
  onReplace?: (idx: number, mode: 'same_node' | 'same_module' | 'ai_variant', tier?: string) => void
  onMove?: (idx: number, delta: -1 | 1) => void
  onPoints?: (idx: number, points: number) => void
  onDelete?: (idx: number) => void
  onAdd?: (nodeId: number, points: number) => void
}

type PreviewMode = 'student' | 'a3' | 'teacher' | 'spec' | 'card'

export function ExamPaperPreview({
  paper,
  onDownload,
  onClose,
  editable = false,
  busy = false,
  catalog = [],
  onReplace,
  onMove,
  onPoints,
  onDelete,
  onAdd,
}: Props) {
  const [download, setDownload] = useState('')
  async function runDownload(kind: string, layout?: string) {
    if (download) return
    setDownload(kind)
    try {
      await onDownload(kind, layout)
    } finally {
      setDownload('')
    }
  }
  const [viewMode, setViewMode] = useState<PreviewMode>('student')
  const [newNodeId, setNewNodeId] = useState<number | ''>('')
  const [newPoints, setNewPoints] = useState(5)

  const firstItem = paper.items[0] as Record<string, unknown> | undefined
  const examTag = (firstItem?.exam_tag as string) || '2025—2026 学年度中高考标准化测评'
  const durationMin =
    (firstItem?.duration_min as number) ||
    (paper.total >= 120 ? 120 : paper.total >= 90 ? 75 : paper.total >= 60 ? 45 : 20)

  const sectionSummary = useMemo(() => {
    const out: {
      title: string
      start: number
      note: string
      count: number
      points: number
      per: number | null
    }[] = []
    for (const [idx, it] of paper.items.entries()) {
      const sec =
        it.section || (it.choices?.length ? '一、选择题' : it.kind === 'manual' ? '二、解答题' : '一、填空题')
      const last = out[out.length - 1]
      const pts = Number(it.points ?? 5)
      if (last && last.title === sec) {
        last.count++
        last.points += pts
        if (last.per !== pts) last.per = null
      } else {
        const note = String((it as Record<string, unknown>).section_note || '').replace(
          /^本(?:大)?题共[^。]*。/,
          '',
        )
        out.push({ title: sec, start: idx, note, count: 1, points: pts, per: pts })
      }
    }
    return out
  }, [paper.items])

  const moduleBreakdown = useMemo(() => {
    const map = new Map<string, { count: number; points: number }>()
    for (const it of paper.items) {
      const mod = ((it as Record<string, unknown>).module as string) || '核心综合'
      const cur = map.get(mod) || { count: 0, points: 0 }
      cur.count += 1
      cur.points += Number(it.points || 5)
      map.set(mod, cur)
    }
    const totalPts = Array.from(map.values()).reduce((a, b) => a + b.points, 0) || 1
    return Array.from(map.entries())
      .map(([mod, v]) => ({
        module: mod,
        count: v.count,
        points: v.points,
        pct: Math.round((v.points / totalPts) * 100),
      }))
      .sort((a, b) => b.points - a.points)
  }, [paper.items])

  const tierBreakdown = useMemo(() => {
    const counts = { basic: 0, medium: 0, hard: 0 }
    for (const it of paper.items) {
      const t = (it.tier || 'basic') as keyof typeof counts
      if (t in counts) counts[t] += 1
    }
    return counts
  }, [paper.items])

  const catalogById = useMemo(() => new Map(catalog.map((k) => [k.id, k])), [catalog])
  const bookLabelOf = (it: PaperItem) => {
    if (it.book_title) return it.book_title
    const kp = catalogById.get(it.node)
    if (kp?.book_title) return kp.book_title
    const bk = it.book || kp?.book
    return bk ? bookTitleOf(paper.stage, paper.subject, bk) : '—'
  }

  const secCols = ['一', '二', '三', '四'].slice(0, Math.max(1, Math.min(4, sectionSummary.length)))
  const isStudentSheet = viewMode === 'student' || viewMode === 'a3'
  const choiceItems = paper.items.map((it, idx) => ({ it, idx })).filter(({ it }) => it.choices?.length)
  const fillItems = paper.items
    .map((it, idx) => ({ it, idx }))
    .filter(
      ({ it }) => !it.choices?.length && it.kind !== 'manual' && it.question_kind !== 'essay_multi_part',
    )
  const essayItems = paper.items
    .map((it, idx) => ({ it, idx }))
    .filter(({ it }) => it.kind === 'manual' || it.question_kind === 'essay_multi_part')

  return (
    <div className="space-y-3">
      {/* Studio Preview Toolbar */}
      <div className="no-print bg-white border border-slate-200/90 rounded-2xl p-3.5 sm:px-5 flex flex-wrap items-center justify-between gap-3 shadow-2xs">
        <div className="flex items-center gap-2 flex-wrap">
          <SegmentedControl<PreviewMode>
            label="试卷视图"
            value={viewMode}
            change={setViewMode}
            className="max-sm:w-full max-sm:rounded-2xl max-sm:[&>button]:w-full"
            options={[
              {
                value: 'student',
                label: (
                  <>
                    <Eye size={14} />
                    A4 仿真学生卷
                  </>
                ),
              },
              {
                value: 'a3',
                label: (
                  <>
                    <Table2 size={14} />
                    A3 双栏预览
                  </>
                ),
              },
              {
                value: 'teacher',
                label: (
                  <>
                    <FileText size={14} />
                    教师解析与采分点
                  </>
                ),
              },
              {
                value: 'spec',
                label: (
                  <>
                    <Table2 size={14} />
                    双向细目表与难度曲线
                  </>
                ),
              },
              {
                value: 'card',
                label: (
                  <>
                    <FileSpreadsheet size={14} />
                    答题卡预览
                  </>
                ),
              },
            ]}
          />
          <span className="text-xs text-slate-400 tabular-nums">
            卷号 #{paper.id} · {paper.items.length} 题 · {paper.total} 分 · {durationMin} 分钟
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 ml-auto">
          <ExportMenu download={download} onDownload={runDownload} />
          <Button size="sm" variant="ghost" type="button" onClick={onClose}>
            收起
          </Button>
        </div>
      </div>

      {/* VIEW 3: Official Two-Way Specification Table (双向细目表) */}
      {viewMode === 'card' ? (
        <div className="bg-white border border-slate-200/90 rounded-2xl p-5 space-y-5 shadow-2xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-base font-bold text-slate-900">标准中高考综合答题卡预览</h3>
              <p className="text-xs text-slate-500 mt-0.5">
                含 8 位准考证号涂点阵、客观题（含多选）填涂区、填空/实验多空横线与主观题扫描定位框
              </p>
            </div>
            <Button size="sm" type="button" variant="primary" loading={download === 'sheet'} disabled={!!download} onClick={() => runDownload('sheet')}>
              导出答题卡 PDF
            </Button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-2.5 text-xs">
            <div className="rounded-lg border border-slate-300 px-3 py-2">姓名：____________</div>
            <div className="rounded-lg border border-slate-300 px-3 py-2">班级：__________</div>
            <div className="rounded-lg border border-slate-300 px-3 py-2">座位号：________</div>
            <div className="rounded-lg border border-dashed border-slate-400 px-3 py-2 text-slate-500">
              缺考标记 [ ] 监考员填涂
            </div>
          </div>
          <div className="rounded-xl border border-slate-300 p-3.5 space-y-2">
            <div className="text-xs font-bold text-slate-800">准考证号 / SID 八位涂点阵</div>
            <div className="flex gap-2.5 overflow-x-auto pb-1">
              {Array.from({ length: 8 }).map((_, d) => (
                <div key={d} className="flex flex-col items-center gap-1 shrink-0">
                  <div className="w-6 h-6 border border-slate-400 rounded text-[11px] flex items-center justify-center text-slate-500">
                    {d + 1}
                  </div>
                  {Array.from({ length: 10 }).map((__, v) => (
                    <span
                      key={v}
                      className="w-6 h-4 rounded-full border border-slate-400 text-[9px] leading-4 text-center text-slate-600"
                    >
                      {v}
                    </span>
                  ))}
                </div>
              ))}
            </div>
          </div>
          {choiceItems.length > 0 && (
            <div className="space-y-2">
              <div className="text-xs font-bold text-slate-800">一、客观题涂卡区</div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                {choiceItems.map(({ it, idx }) => (
                  <div
                    key={idx}
                    className="flex items-center gap-2 border border-slate-200 rounded-lg px-2.5 py-1.5"
                  >
                    <span className="text-xs font-semibold w-6 shrink-0">{idx + 1}.</span>
                    {it.question_kind === 'multi_choice' && (
                      <span className="text-[10px] px-1 rounded bg-teal-50 text-teal-700 shrink-0">多选</span>
                    )}
                    <div className="flex gap-1.5">
                      {['A', 'B', 'C', 'D'].map((l) => (
                        <span
                          key={l}
                          className="w-6 h-6 border border-slate-400 rounded-sm text-[11px] flex items-center justify-center text-slate-600"
                        >
                          {l}
                        </span>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
          {fillItems.length > 0 && (
            <div className="space-y-2">
              <div className="text-xs font-bold text-slate-800">二、填空与实验作答区</div>
              <div className="space-y-2">
                {fillItems.map(({ it, idx }) => (
                  <div key={idx} className="border border-slate-300 rounded-lg px-3 py-2 space-y-1.5 text-xs">
                    <div className="font-medium text-slate-700">
                      {idx + 1}. {it.question_kind === 'experiment' ? '实验探究' : '填空题'}（{it.points || 5}{' '}
                      分）
                    </div>
                    {(it.sub_questions?.length
                      ? it.sub_questions
                      : [
                          { label: '(1)', prompt: '' },
                          { label: '(2)', prompt: '' },
                        ]
                    ).map((s, k) => (
                      <div key={k} className="flex items-baseline gap-2 text-slate-600">
                        <span className="shrink-0">{s.label || `(${k + 1})`}</span>
                        <span className="min-w-0 break-words text-slate-600">
                          <MathText text={s.prompt || ''} />
                        </span>
                        <span className="min-w-12 flex-1 border-b border-slate-400 border-dashed" />
                      </div>
                    ))}
                  </div>
                ))}
              </div>
            </div>
          )}
          {essayItems.length > 0 && (
            <div className="space-y-2">
              <div className="text-xs font-bold text-slate-800">三、主观解答题作答区</div>
              <div className="space-y-2.5">
                {essayItems.map(({ it, idx }) => (
                  <div key={idx} className="relative border-2 border-slate-700 rounded-sm p-3 min-h-28">
                    {['left-1 top-1', 'right-1 top-1', 'left-1 bottom-1', 'right-1 bottom-1'].map((pos) => (
                      <span key={pos} className={`absolute ${pos} w-3 h-3 bg-slate-900`} />
                    ))}
                    <div className="text-xs font-semibold text-slate-800">
                      {idx + 1}. 解答题（{it.points || 10} 分）
                    </div>
                    <div className="mt-2 space-y-2">
                      {Array.from({ length: 3 }).map((_, k) => (
                        <div key={k} className="border-b border-slate-200" />
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      ) : viewMode === 'spec' ? (
        <div className="bg-white border border-slate-200/90 rounded-2xl p-5 space-y-5 shadow-2xs">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            <div className="space-y-2.5">
              <div className="text-xs font-bold text-slate-800">知识模块分值配比（对标真实中高考权重）</div>
              <div className="space-y-2">
                {moduleBreakdown.map((m) => (
                  <div key={m.module} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium text-slate-700">{m.module}</span>
                      <span className="text-slate-500 tabular-nums">
                        {m.count} 题 · {m.points} 分（{m.pct}%）
                      </span>
                    </div>
                    <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
                      <div className="h-full bg-teal-600 rounded-full" style={{ width: `${m.pct}%` }} />
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="space-y-3">
              <div className="text-xs font-bold text-slate-800">题型与难度梯度分布</div>
              <div className="grid grid-cols-3 gap-2.5 text-center">
                <div className="rounded-xl bg-emerald-50/70 border border-emerald-200/70 p-3">
                  <div className="text-[11px] text-emerald-700">基础送分题</div>
                  <div className="text-xl font-bold text-emerald-900 tabular-nums mt-0.5">
                    {tierBreakdown.basic}
                  </div>
                </div>
                <div className="rounded-xl bg-sky-50/70 border border-sky-200/70 p-3">
                  <div className="text-[11px] text-sky-800">中档拉分题</div>
                  <div className="text-xl font-bold text-sky-900 tabular-nums mt-0.5">
                    {tierBreakdown.medium}
                  </div>
                </div>
                <div className="rounded-xl bg-rose-50/70 border border-rose-200/70 p-3">
                  <div className="text-[11px] text-rose-700">压轴拔高题</div>
                  <div className="text-xl font-bold text-rose-900 tabular-nums mt-0.5">
                    {tierBreakdown.hard}
                  </div>
                </div>
              </div>
              <div className="space-y-1.5 pt-1">
                {sectionSummary.map((s) => (
                  <div
                    key={s.start}
                    className="flex items-center justify-between text-xs px-3 py-1.5 rounded-lg bg-slate-50 text-slate-700"
                  >
                    <span className="font-semibold">{s.title}</span>
                    <span className="tabular-nums text-slate-500">
                      {s.count} 小题 · 共 {s.points} 分
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="overflow-x-auto border border-slate-200 rounded-xl">
            <DataTable responsive className="w-full text-xs text-left">
              <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="px-3 py-2 font-semibold">题号</th>
                  <th className="px-3 py-2 font-semibold">所属大题</th>
                  <th className="px-3 py-2 font-semibold">册别/年级</th>
                  <th className="px-3 py-2 font-semibold">知识模块</th>
                  <th className="px-3 py-2 font-semibold">核心考点</th>
                  <th className="px-3 py-2 font-semibold text-right">分值</th>
                  <th className="px-3 py-2 font-semibold text-center">梯度与难度</th>
                  <th className="px-3 py-2 font-semibold text-center">配图</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {paper.items.map((it, idx) => (
                  <tr key={idx} className="hover:bg-slate-50/60">
                    <td data-label="题号" className="px-3 py-2 font-mono font-bold text-slate-800">
                      第 {idx + 1} 题
                    </td>
                    <td data-label="所属大题" className="px-3 py-2 text-slate-600">
                      {it.section || (it.choices?.length ? '选择题' : '填空/解答')}
                    </td>
                    <td data-label="册别/年级" className="px-3 py-2">
                      <span className="inline-flex rounded-full bg-teal-50 border border-teal-200/80 px-2 py-0.5 text-[11px] text-teal-800 font-medium">
                        {bookLabelOf(it)}
                      </span>
                    </td>
                    <td data-label="知识模块" className="px-3 py-2 text-slate-700 font-medium">
                      {((it as Record<string, unknown>).module as string) || '—'}
                    </td>
                    <td data-label="核心考点" className="px-3 py-2 text-slate-800">
                      {it.code ? <span className="font-mono text-slate-500 mr-1">{it.code}</span> : null}
                      {it.name}
                    </td>
                    <td data-label="分值" className="px-3 py-2 text-right font-semibold tabular-nums">
                      {it.points || 5} 分
                    </td>
                    <td data-label="梯度与难度" className="px-3 py-2 text-center">
                      <span className="inline-flex items-center gap-1.5">
                        <TierBadge tier={it.tier || 'basic'} />
                        {it.difficulty_p != null && (
                          <span className="text-[11px] tabular-nums text-slate-500">
                            p={Math.round(it.difficulty_p * 100)}%
                          </span>
                        )}
                      </span>
                    </td>
                    <td data-label="配图" className="px-3 py-2 text-center text-slate-500">
                      {it.figure_svg ? '矢量图 ✓' : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
          </div>
        </div>
      ) : (
        /* VIEW 1 & 2: Authentic Chinese A4 Paper Sheet (with left Sealing Line on student view) */
        <div className="paper-desk">
          <div className="exam-paper-sheet flex">
            {isStudentSheet && (
              <div className="exam-sealing-rail hidden sm:flex flex-col items-center justify-start py-6 px-2 w-11 shrink-0">
                <div className="flex flex-col items-center gap-10">
                  <span className="exam-sealing-text text-slate-600 font-medium">
                    姓名：________　班级：______　准考证号：__________
                  </span>
                  <span className="exam-sealing-text font-bold text-slate-500">
                    · 密 · 封 · 线 · 内 · 不 · 要 · 答 · 题 ·
                  </span>
                </div>
              </div>
            )}

            <div className="flex-1 min-w-0 p-6 sm:p-10 space-y-6">
              {/* Official Exam Cover Header */}
              <div className="space-y-2.5 text-center border-b border-slate-300 pb-5">
                {isStudentSheet && (
                  <div className="text-left text-xs font-bold tracking-widest text-slate-600">
                    绝密 ★ 启用前
                  </div>
                )}
                <div className="text-xs sm:text-sm text-slate-600 tracking-wide">{examTag}</div>
                <h2 className="text-xl sm:text-2xl font-bold text-slate-950 tracking-wide">
                  {paper.title}
                  {viewMode === 'teacher' && '（教师解析与采分标准）'}
                </h2>
                <div className="text-xs text-slate-600 flex flex-wrap items-center justify-center gap-x-5 gap-y-1 font-sans">
                  <span>满分：{paper.total} 分</span>
                  <span>考试时间：{durationMin} 分钟</span>
                  <span>{paper.mode === 'draft' ? '学生 ID：________' : '对象：' + paper.name}</span>
                  <span>卷号：#{paper.id}</span>
                </div>

                {isStudentSheet && (
                  <div className="pt-2 space-y-3 text-left font-sans">
                    <div className="border border-slate-300 rounded px-3.5 py-2 text-[11.5px] text-slate-600 leading-relaxed bg-slate-50/40">
                      <strong className="text-slate-800">注意事项：</strong>
                      1. 答题前，考生务必将姓名、班级及学生 ID 填写在左侧密封线内及答题卡指定位置； 2.
                      选择题请规范填写选项字母或填涂答题卡，非选择题须写出必要文字说明、方程式与演算步骤； 3.
                      严禁在密封线内作答，保持卷面整洁。
                    </div>
                    <div className="flex justify-center">
                      <DataTable className="border-collapse border border-slate-400 text-xs text-center max-sm:[&_th]:px-1 max-sm:[&_td]:px-1">
                        <thead>
                          <tr className="bg-slate-50">
                            <th className="border border-slate-400 px-3 py-1 font-semibold">题号</th>
                            {secCols.map((c) => (
                              <th key={c} className="border border-slate-400 px-4 py-1 font-semibold">
                                {c}
                              </th>
                            ))}
                            <th className="border border-slate-400 px-4 py-1 font-semibold">总分</th>
                          </tr>
                        </thead>
                        <tbody>
                          <tr>
                            <td className="border border-slate-400 px-3 py-1.5 text-slate-500">得分</td>
                            {secCols.map((c) => (
                              <td key={c} className="border border-slate-400 px-4 py-1.5" />
                            ))}
                            <td className="border border-slate-400 px-4 py-1.5" />
                          </tr>
                        </tbody>
                      </DataTable>
                    </div>
                  </div>
                )}
              </div>

              {/* Questions rendered with real Chinese exam typography & aligned choice grid */}
              <div
                className={
                  viewMode === 'a3' ? 'md:columns-2 md:gap-8 [&>div]:break-inside-avoid' : 'space-y-5'
                }
              >
                {paper.items.map((item, idx) => {
                  const sec = item.section
                  const prevSec = idx > 0 ? paper.items[idx - 1].section : undefined
                  const showSec = Boolean(sec && sec !== prevSec)
                  const secInfo = sectionSummary.find((s) => s.start === idx)
                  const isLongChoice = (item.choices || []).some((c) => String(c).length > 14)

                  return (
                    <div key={idx} className="relative group space-y-2.5">
                      {editable && (
                        <div className="item-tools no-print flex flex-wrap items-center justify-between gap-1.5 px-2 py-1 font-sans">
                          <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-slate-600">
                            <span className="rounded-full bg-teal-50 border border-teal-200/80 px-2 py-0.5 text-teal-800 font-medium">
                              {bookLabelOf(item)}
                            </span>
                            <span className="rounded-full bg-slate-100 border border-slate-200/80 px-2 py-0.5 text-slate-700">
                              {item.code ? `${item.code} · ` : ''}
                              {item.name}
                            </span>
                            <TierBadge tier={item.tier || 'basic'} />
                          </div>
                          <div className="flex flex-wrap items-center justify-end gap-1.5 ml-auto">
                          <button
                            type="button"
                            disabled={busy}
                            className="ui-press ui-btn ui-primary px-2.5 py-1 text-[11px] min-h-7"
                            onClick={() => onReplace?.(idx, 'same_node')}
                          >
                            换同考点题
                          </button>
                          {!item.sub_questions?.length && item.question_kind !== 'multi_choice' && (
                            <button
                              type="button"
                              disabled={busy}
                              className="ui-press ui-btn ui-ai px-2.5 py-1 text-[11px] min-h-7"
                              onClick={() => onReplace?.(idx, 'ai_variant')}
                            >
                              AI 情境改数
                            </button>
                          )}
                          <button
                            type="button"
                            disabled={busy || idx === 0}
                            className="ui-press ui-btn ui-glass px-2.5 py-1 text-[11px] min-h-7"
                            onClick={() => onMove?.(idx, -1)}
                            aria-label="上移本题"
                          >
                            ↑
                          </button>
                          <button
                            type="button"
                            disabled={busy || idx === paper.items.length - 1}
                            className="ui-press ui-btn ui-glass px-2.5 py-1 text-[11px] min-h-7"
                            onClick={() => onMove?.(idx, 1)}
                            aria-label="下移本题"
                          >
                            ↓
                          </button>
                          <input
                            key={`${idx}-${item.points}`}
                            type="number"
                            min={item.sub_questions?.length || 1}
                            max={100}
                            defaultValue={item.points || 5}
                            disabled={busy}
                            aria-label="修改本题分值"
                            className="w-12 h-7 text-[11px] text-center rounded-full border border-slate-200 bg-white/85 tabular-nums"
                            onBlur={(e) => {
                              const n = Math.max(
                                item.sub_questions?.length || 1,
                                Math.min(100, Math.round(Number(e.target.value) || item.points || 5)),
                              )
                              e.target.value = String(n)
                              if (n !== (item.points || 5)) onPoints?.(idx, n)
                            }}
                          />
                          <button
                            type="button"
                            disabled={busy}
                            className="ui-press ui-btn ui-glass px-2.5 py-1 text-[11px] min-h-7 text-indigo-800"
                            onClick={() =>
                              onReplace?.(idx, 'same_node', item.tier === 'hard' ? 'medium' : 'hard')
                            }
                          >
                            {item.tier === 'hard' ? '降难度' : '升难度'}
                          </button>
                          <button
                            type="button"
                            disabled={busy || paper.items.length <= 1}
                            className="ui-press ui-btn ui-glass px-2.5 py-1 text-[11px] min-h-7 text-rose-700"
                            onClick={() => onDelete?.(idx)}
                          >
                            删除
                          </button>
                          </div>
                        </div>
                      )}
                      {showSec && sec && (
                        <div className="pt-3 pb-1 border-b border-slate-200">
                          <span className="text-[15px] font-bold text-slate-950">{sec}</span>
                          <span className="ml-2 text-xs text-slate-600 font-sans">
                            {secInfo && (
                              <>
                                本题共 {secInfo.count} 小题
                                {secInfo.per !== null && <>，每小题 {secInfo.per} 分</>}，共 {secInfo.points}{' '}
                                分。{secInfo.note}
                              </>
                            )}
                          </span>
                        </div>
                      )}

                      <div className="space-y-2">
                        <div className="text-[14.5px] leading-relaxed text-slate-900">
                          <span className="font-bold mr-1">{idx + 1}.</span>
                          {item.is_innovation && (
                            <span className="no-print inline-flex items-center mr-1.5 px-1.5 py-0.5 rounded bg-sky-100 text-sky-900 border border-sky-200 font-sans text-[11px] font-semibold align-middle">
                              {item.innovation_label || '创新题'}
                            </span>
                          )}
                          {item.points ? (
                            <span className="text-slate-700 mr-1">（{item.points} 分）</span>
                          ) : null}
                          <MathText text={item.stem} />
                          {item.external_id && item.source_note && (
                            <span className="mt-1 block break-all text-[11px] text-slate-500">
                              {item.source_note}
                            </span>
                          )}
                          {viewMode === 'teacher' && item.question_kind === 'multi_choice' && (
                            <span className="ml-1.5 text-xs font-sans font-semibold text-teal-700">
                              （多项选择）
                            </span>
                          )}
                          {viewMode === 'teacher' && item.question_kind === 'experiment' && (
                            <span className="ml-1.5 text-xs font-sans font-semibold text-teal-700">
                              （实验探究）
                            </span>
                          )}
                          {viewMode === 'teacher' && (
                            <span className="inline-flex items-center gap-1.5 ml-2 align-middle font-sans">
                              <TierBadge tier={item.tier || 'basic'} />
                              <span className="text-[11px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-500">
                                {item.name}
                              </span>
                            </span>
                          )}
                        </div>

                        {item.figure_svg &&
                          (isStudentSheet ? (
                            <div className="max-w-sm mx-auto py-1.5 text-center">
                              <div
                                className="inline-block [&_svg]:max-w-full [&_svg]:h-auto"
                                dangerouslySetInnerHTML={{ __html: item.figure_svg }}
                              />
                              {item.figure_caption && (
                                <div className="text-[11px] text-slate-500 mt-1 font-sans">
                                  {item.figure_caption}
                                </div>
                              )}
                            </div>
                          ) : (
                            <div className="max-w-md mx-auto py-1 font-sans">
                              <VectorFigure svg={item.figure_svg} caption={item.figure_caption} />
                            </div>
                          ))}

                        {item.sub_questions && item.sub_questions.length > 0 && (
                          <div className="pl-5 space-y-1 text-[14px] text-slate-800">
                            {item.sub_questions.map((sub, k) => (
                              <div key={k} className="flex gap-1.5 items-start">
                                <span className="font-semibold shrink-0">{sub.label || `(${k + 1})`}</span>
                                <span className="break-words flex-1">
                                  <MathText text={sub.prompt} />
                                  {viewMode === 'teacher' && sub.answer && (
                                    <span className="ml-1.5 font-mono text-xs text-emerald-700">
                                      【{sub.answer}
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
                            className={`pl-5 grid gap-x-6 gap-y-1.5 text-[14px] ${
                              isLongChoice ? 'grid-cols-1 sm:grid-cols-2' : 'grid-cols-2 sm:grid-cols-4'
                            }`}
                          >
                            {item.choices.map((opt, j) => (
                              <div key={j} className="py-0.5">
                                <span className="font-semibold mr-1">{'ABCD'[j]}.</span>
                                <MathText text={opt} />
                              </div>
                            ))}
                          </div>
                        )}

                        {isStudentSheet && !item.choices?.length && item.kind === 'manual' && (
                          <div className="mt-2 ml-4 border border-slate-300/90 rounded p-3 min-h-[84px] text-xs text-slate-400 font-sans">
                            解：
                          </div>
                        )}

                        {isStudentSheet && !item.choices?.length && item.kind === 'multi_blank' && (
                          <div className="pl-5 text-xs text-slate-500 font-sans">
                            答：
                            {(item.sub_questions || []).map((_, k) => `(${k + 1}) __________`).join('　')}
                          </div>
                        )}

                        {isStudentSheet &&
                          !item.choices?.length &&
                          item.kind !== 'manual' &&
                          item.kind !== 'multi_blank' && (
                            <div className="pl-5 text-xs text-slate-500 font-sans">
                              答：________________________________________
                            </div>
                          )}

                        {viewMode === 'teacher' && (
                          <div className="ml-4 rounded-lg bg-emerald-50/50 border border-emerald-200/70 p-3 space-y-1.5 text-xs font-sans">
                            <div className="text-slate-800 leading-relaxed">
                              <strong className="text-emerald-800 mr-1">【参考答案与解析】</strong>
                              {item.key && (
                                <span className="font-mono font-bold text-emerald-900 mr-2">
                                  {item.key} {item.unit || ''}
                                </span>
                              )}
                              {viewMode === 'teacher' && item.question_kind === 'multi_choice' && (
                                <span className="text-emerald-700 mr-2">
                                  （多选，少选且无错选按比例得部分分）
                                </span>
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
                })}
              </div>
              {editable && (
                <div className="no-print mt-5 rounded-xl border-2 border-dashed border-teal-300/80 bg-teal-50/30 p-3.5 flex flex-wrap items-center gap-2.5">
                  <span className="text-xs font-semibold text-teal-900">从知识库挑题插入</span>
                  <Select
                    aria-label="选择知识点"
                    className="h-9 rounded-lg border border-slate-200 bg-white px-2.5 text-xs text-slate-700 min-w-0 w-full sm:w-64"
                    value={newNodeId}
                    onChange={(e) => setNewNodeId(e.target.value ? Number(e.target.value) : '')}
                  >
                    <option value="">选择知识点…</option>
                    {catalog.map((k) => (
                      <option key={k.id} value={k.id}>
                        {k.code} {k.name}
                      </option>
                    ))}
                  </Select>
                  <Input
                    type="number"
                    min={1}
                    max={100}
                    aria-label="新题分值"
                    className="w-20"
                    value={newPoints}
                    onChange={(e) => setNewPoints(Math.max(1, Math.min(100, Number(e.target.value) || 5)))}
                  />
                  <Button
                    size="sm"
                    disabled={busy || !newNodeId}
                    type="button"
                    onClick={() => {
                      if (newNodeId) onAdd?.(Number(newNodeId), newPoints)
                    }}
                  >
                    + 插入题目
                  </Button>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
