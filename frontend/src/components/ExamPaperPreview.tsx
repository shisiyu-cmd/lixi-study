import { useMemo, useState } from 'react'
import { Expand, Shrink } from 'lucide-react'
import { ExportMenu } from '../features/exam-studio/ExportMenu'
import { layoutOptions, paperSpec, type Layout, type Kind } from '../features/exam-studio/paperSpecs'
import { bookTitleOf, type KP, type Paper, type PaperItem } from '../features/exam-studio/models'
import { Button, DataTable, Input, Select, SegmentedControl, TierBadge } from './ui'
import { PaperPageView } from './paper-preview/PaperPageView'
import { ProofPageView } from './paper-preview/ProofPageView'

export interface Props {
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
  folded: boolean
  onToggleWidth: () => void
}

type PreviewMode = Kind | 'spec'

export function ExamPaperPreview(props: Props) {
  const { paper, onDownload, onClose, editable, busy, catalog = [], onAdd, folded, onToggleWidth } = props
  const [layout, chooseLayout] = useState<Layout>('a4_single')
  const [mode, setMode] = useState<'edit' | 'proof'>('edit')
  const spec = paperSpec(layout)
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

  return (
    <div className="paper-preview space-y-3">
      <div className="stage-toolbar no-print">
        <div>
          <SegmentedControl<PreviewMode>
            label="试卷视图"
            value={viewMode}
            change={setViewMode}
            options={[
              { value: 'student', label: '学生试卷' },
              { value: 'key', label: '教师解析' },
              { value: 'sheet', label: '配套答题卡' },
              { value: 'spec', label: '双向细目表' },
            ]}
          />
          <div className="stage-actions">
            <Button variant="ghost" size="sm" onClick={onToggleWidth}>
              {folded ? <Shrink size={14} /> : <Expand size={14} />}
              {folded ? '恢复设置' : '全宽预览'}
            </Button>
            <ExportMenu
              activeLayout={layout}
              omr={paper.mode !== 'draft' && paper.choice}
              download={download}
              onDownload={runDownload}
            />
            <Button variant="ghost" size="sm" onClick={onClose}>
              收起
            </Button>
          </div>
        </div>
        {viewMode !== 'spec' && (
          <div>
            <SegmentedControl<Layout>
              label="纸张规格"
              value={layout}
              change={chooseLayout}
              options={layoutOptions}
            />
            <span className="stage-format">
              {spec.name} 配套（{spec.dimensions}
              {spec.wide ? ' 对折' : ''}）
            </span>
            {viewMode !== 'sheet' && (
              <SegmentedControl<'edit' | 'proof'>
                label="预览模式"
                value={mode}
                change={setMode}
                options={[
                  { value: 'edit', label: '交互编题' },
                  { value: 'proof', label: '印前真页' },
                ]}
              />
            )}
          </div>
        )}
      </div>
      {viewMode === 'spec' ? (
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
      ) : viewMode === 'sheet' || mode === 'proof' ? (
        <ProofPageView
          key={layout + viewMode}
          kind={viewMode}
          layout={layout}
          paper={paper}
          onSheet={() => runDownload('sheet', layout)}
          busy={!!download}
        />
      ) : (
        <>
          <p className="no-print text-xs text-slate-500 px-1">
            编题时按屏幕排版，打印前请切换到「印前真页」核对分页。
          </p>
          <PaperPageView
            key={layout + viewMode}
            {...props}
            layout={layout}
            viewMode={viewMode}
            sectionSummary={sectionSummary}
            bookLabelOf={bookLabelOf}
          />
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
        </>
      )}
    </div>
  )
}
