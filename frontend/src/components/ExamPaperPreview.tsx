import { useEffect, useMemo, useState } from 'react'
import { ArrowDown, ArrowUp, Expand, Monitor, PanelLeftClose, PanelLeftOpen, PanelRight, Redo2, RefreshCw, Shrink, Sparkles, Trash2, Undo2 } from 'lucide-react'
import { ExportMenu } from '../features/exam-studio/ExportMenu'
import { layoutOptions, paperSpec, type Layout, type Kind } from '../features/exam-studio/paperSpecs'
import { bookTitleOf, type KP, type Paper, type PaperItem, type PaperViewportState } from '../features/exam-studio/models'
import { Button, DataTable, Input, Select, SegmentedControl, TierBadge } from './ui'
import { PaperPageView } from './paper-preview/PaperPageView'
import { ProofPageView } from './paper-preview/ProofPageView'

export interface Props {
  paper: Paper
  onDownload: (kind: string, layout?: string, expectedRevision?: string) => Promise<void> | void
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
  initialViewport?: PaperViewportState
  onViewportChange?: (vp: PaperViewportState) => void
  canUndo?: boolean
  canRedo?: boolean
  onUndo?: () => void
  onRedo?: () => void
  preflightOpen?: boolean
  onPreflightOpenChange?: (open: boolean) => void
  onStartPresentation?: (paper: Paper, startIndex?: number) => void
}

type PreviewMode = Kind | 'spec'

export function ExamPaperPreview(props: Props) {
  const {
    paper,
    onDownload,
    onClose,
    editable,
    busy,
    catalog = [],
    onAdd,
    onPoints,
    onReplace,
    onMove,
    onDelete,
    folded,
    onToggleWidth,
    initialViewport,
    onViewportChange,
    canUndo,
    canRedo,
    onUndo,
    onRedo,
    preflightOpen,
    onPreflightOpenChange,
    onStartPresentation,
  } = props
  const [layout, chooseLayout] = useState<Layout>(initialViewport?.layout || 'a4_single')
  const [mode, setMode] = useState<'edit' | 'proof'>(initialViewport?.previewMode || 'edit')
  const spec = paperSpec(layout)
  const [download, setDownload] = useState('')
  async function runDownload(kind: string, layoutArg?: string, expectedRevision?: string) {
    if (download) return
    setDownload(kind)
    try {
      await onDownload(kind, layoutArg, expectedRevision)
    } finally {
      setDownload('')
    }
  }
  const [viewMode, setViewMode] = useState<PreviewMode>(initialViewport?.viewMode || 'student')
  const [selectedIndex, setSelectedIndex] = useState<number>(() =>
    Math.max(0, Math.min(initialViewport?.selectedIndex ?? 0, Math.max(0, paper.items.length - 1))),
  )
  const [pageIndex, setPageIndex] = useState<number>(initialViewport?.pageIndex ?? 0)
  const [zoom, setZoom] = useState<'page' | 'width' | number>(initialViewport?.zoom ?? 'page')
  const [showInspector, setShowInspector] = useState<boolean>(
    () => typeof window !== 'undefined' && window.innerWidth >= 1360 && Boolean(editable),
  )
  const [showThumbRail, setShowThumbRail] = useState<boolean>(() => {
    try {
      return localStorage.getItem('lixi_preview_rail_collapsed') !== '1'
    } catch {
      return true
    }
  })
  const toggleThumbRail = () => {
    setShowThumbRail((prev) => {
      const next = !prev
      try {
        localStorage.setItem('lixi_preview_rail_collapsed', next ? '0' : '1')
      } catch {
        // ignore storage errors
      }
      return next
    })
  }
  const [draftPts, setDraftPts] = useState<number>(Number(paper.items[selectedIndex]?.points ?? 5))
  const [draftTier, setDraftTier] = useState<string>(String(paper.items[selectedIndex]?.tier || 'medium'))
  const [newNodeId, setNewNodeId] = useState<number | ''>('')
  const [newPoints, setNewPoints] = useState(5)

  useEffect(() => {
    const safeIdx = Math.max(0, Math.min(selectedIndex, Math.max(0, paper.items.length - 1)))
    if (safeIdx !== selectedIndex) setSelectedIndex(safeIdx)
    const cur = paper.items[safeIdx]
    if (cur) {
      setDraftPts(Number(cur.points ?? 5))
      setDraftTier(String(cur.tier || 'medium'))
    }
  }, [selectedIndex, paper.items])

  useEffect(() => {
    onViewportChange?.({
      layout,
      viewMode,
      previewMode: mode,
      selectedIndex,
      pageIndex,
      zoom,
    })
  }, [layout, viewMode, mode, selectedIndex, pageIndex, zoom, onViewportChange])

  const selectedItem = paper.items[selectedIndex]
  const ptsDirty = Boolean(selectedItem && draftPts !== Number(selectedItem.points ?? 5))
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
            {editable && paper.mode === 'draft' && (
              <>
                <Button
                  variant="ghost"
                  size="sm"
                  type="button"
                  disabled={!canUndo || busy}
                  title="撤销上一步修改 (Ctrl+Z)"
                  onClick={onUndo}
                >
                  <Undo2 size={14} />
                  撤销
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  type="button"
                  disabled={!canRedo || busy}
                  title="重做修改 (Ctrl+Y)"
                  onClick={onRedo}
                >
                  <Redo2 size={14} />
                  重做
                </Button>
              </>
            )}
            {onStartPresentation && (
              <Button
                variant="glass"
                size="sm"
                type="button"
                onClick={() => onStartPresentation(paper, selectedIndex)}
              >
                <Monitor size={14} />
                讲解模式
              </Button>
            )}
            {editable && viewMode !== 'spec' && viewMode !== 'sheet' && mode === 'edit' && (
              <Button
                variant="ghost"
                size="sm"
                type="button"
                aria-pressed={showInspector}
                onClick={() => setShowInspector((v) => !v)}
              >
                <PanelRight size={14} />
                {showInspector ? '收起属性' : '题目属性'}
              </Button>
            )}
            <Button variant="ghost" size="sm" onClick={onToggleWidth}>
              {folded ? <Shrink size={14} /> : <Expand size={14} />}
              {folded ? '恢复设置' : '全宽预览'}
            </Button>
            {paper.mode !== 'draft' && paper.items.length > 40 && (
              <span className="text-xs text-slate-600">超过 40 题，请用配套答题卡或分卷后导出 OMR 识别卡。</span>
            )}
            <ExportMenu
              paper={paper}
              activeLayout={layout}
              omr={paper.mode !== 'draft' && (paper.omr_available ?? paper.choice)}
              download={download}
              externalOpen={preflightOpen}
              onExternalOpenChange={onPreflightOpenChange}
              onDownload={runDownload}
            />
            <Button variant="ghost" size="sm" onClick={onClose}>
              收起
            </Button>
          </div>
        </div>
        {viewMode !== 'spec' && (
          <div className="stage-toolbar-sub">
            <div className="stage-toolbar-sub-left">
              <Button
                variant={showThumbRail ? 'ghost' : 'glass'}
                size="sm"
                type="button"
                className="stage-toolbar-rail-btn"
                aria-expanded={showThumbRail}
                aria-label={showThumbRail ? '收起页栏' : '展开页栏'}
                title={showThumbRail ? '收起页面预览侧栏' : '展开页面预览侧栏'}
                onClick={toggleThumbRail}
              >
                {showThumbRail ? (
                  <PanelLeftClose size={14} />
                ) : (
                  <PanelLeftOpen size={14} className="text-teal-700" />
                )}
                <span>{showThumbRail ? '收起页栏' : '展开页栏'}</span>
              </Button>
              <SegmentedControl<Layout>
                label="纸张规格"
                value={layout}
                change={chooseLayout}
                options={layoutOptions}
              />
            </div>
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
          initialPage={pageIndex}
          onPageChange={setPageIndex}
          initialZoom={zoom}
          onZoomChange={setZoom}
          showRail={showThumbRail}
          onToggleRail={toggleThumbRail}
        />
      ) : (
        <>
          <p className="no-print text-xs text-slate-500 px-1 flex items-center justify-between gap-2 flex-wrap">
            <span>编题时按屏幕排版，点击题目可在右侧属性栏直接改分、调难度或换题；打印前请切换「印前真页」核对分页。</span>
            {paper.revision ? <span className="font-mono text-[11px] text-slate-400">当前版本 v{paper.revision}</span> : null}
          </p>
          <div
            className={
              showInspector && editable
                ? folded
                  ? 'grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_268px] gap-4 items-start'
                  : 'grid grid-cols-1 2xl:grid-cols-[minmax(0,1fr)_268px] gap-4 items-start'
                : ''
            }
          >
            <div className="min-w-0">
              <PaperPageView
                key={layout + viewMode}
                {...props}
                layout={layout}
                viewMode={viewMode}
                sectionSummary={sectionSummary}
                bookLabelOf={bookLabelOf}
                selectedIndex={selectedIndex}
                onSelectQuestion={setSelectedIndex}
                initialPage={pageIndex}
                onPageChange={setPageIndex}
                initialZoom={zoom}
                onZoomChange={setZoom}
                showRail={showThumbRail}
                onToggleRail={toggleThumbRail}
              />
            </div>

            {showInspector && editable && selectedItem && (
              <aside
                aria-label="题目属性面板"
                className="no-print rounded-2xl border border-slate-200/90 bg-white p-4 space-y-4 shadow-2xs sticky top-16"
              >
                <div className="flex items-center justify-between gap-2 border-b border-slate-100 pb-2.5">
                  <div>
                    <div className="text-sm font-bold text-slate-900">第 {selectedIndex + 1} 题属性</div>
                    <div className="text-[11px] text-slate-500">
                      共 {paper.items.length} 题 · 卷面总分 {paper.total} 分
                    </div>
                  </div>
                  <TierBadge tier={selectedItem.tier || 'medium'} />
                </div>

                {/* Quick Question Jump Strip */}
                <div className="space-y-1.5">
                  <div className="text-[11px] font-semibold text-slate-500">快速切换题号</div>
                  <div className="flex flex-wrap gap-1 max-h-24 overflow-y-auto">
                    {paper.items.map((it, qi) => (
                      <button
                        key={qi}
                        type="button"
                        onClick={() => setSelectedIndex(qi)}
                        className={`min-w-7 h-7 px-1.5 rounded-full text-xs font-mono font-semibold border transition-colors ${
                          qi === selectedIndex
                            ? 'bg-teal-700 text-white border-teal-700'
                            : 'bg-slate-50 text-slate-700 border-slate-200 hover:border-teal-400 hover:bg-teal-50/60'
                        }`}
                        title={`第 ${qi + 1} 题 · ${it.name}（${it.points || 5} 分）`}
                      >
                        {qi + 1}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Metadata */}
                <div className="rounded-xl bg-slate-50/80 border border-slate-200/70 p-3 space-y-1.5 text-xs">
                  <div className="flex justify-between gap-2">
                    <span className="text-slate-500 shrink-0">册别</span>
                    <span className="font-medium text-slate-800 text-right">{bookLabelOf(selectedItem)}</span>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span className="text-slate-500 shrink-0">考点</span>
                    <span className="font-medium text-teal-900 text-right truncate" title={selectedItem.name}>
                      {selectedItem.name}
                    </span>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span className="text-slate-500 shrink-0">题型</span>
                    <span className="text-slate-700">
                      {selectedItem.choices?.length ? '选择题' : selectedItem.kind === 'manual' ? '解答题' : '填空题'}
                    </span>
                  </div>
                </div>

                {/* Points Stepper */}
                <div className="space-y-2">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-slate-700">本题分值（1–100）</span>
                    <span className="text-slate-500 tabular-nums">
                      改后总分 {paper.total - Number(selectedItem.points ?? 5) + draftPts} 分
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <Button
                      variant="glass"
                      size="sm"
                      type="button"
                      disabled={busy || draftPts <= 1}
                      onClick={() => setDraftPts((v) => Math.max(1, v - 1))}
                    >
                      −
                    </Button>
                    <Input
                      aria-label="属性栏本题分值"
                      type="number"
                      min={1}
                      max={100}
                      value={draftPts}
                      onChange={(e) => setDraftPts(Math.max(1, Math.min(100, Number(e.target.value) || 1)))}
                      className="text-center font-mono font-bold"
                    />
                    <Button
                      variant="glass"
                      size="sm"
                      type="button"
                      disabled={busy || draftPts >= 100}
                      onClick={() => setDraftPts((v) => Math.min(100, v + 1))}
                    >
                      +
                    </Button>
                  </div>
                  <Button
                    variant="primary"
                    size="sm"
                    type="button"
                    className="w-full"
                    disabled={busy || !ptsDirty}
                    onClick={() => onPoints?.(selectedIndex, draftPts)}
                  >
                    保存分值（同步大题总分）
                  </Button>
                </div>

                {/* Replace & Difficulty */}
                <div className="space-y-2 border-t border-slate-100 pt-3">
                  <div className="text-xs font-semibold text-slate-700">换题与难度微调</div>
                  <Select
                    aria-label="替换目标难度"
                    value={draftTier}
                    onChange={(e) => setDraftTier(e.target.value)}
                    className="w-full text-xs"
                  >
                    <option value="basic">基础巩固</option>
                    <option value="medium">中档综合</option>
                    <option value="hard">压轴拔高</option>
                  </Select>
                  <div className="grid grid-cols-1 gap-1.5">
                    <Button
                      variant="glass"
                      size="sm"
                      type="button"
                      disabled={busy}
                      onClick={() => onReplace?.(selectedIndex, 'same_node', draftTier)}
                    >
                      <RefreshCw size={13} />
                      换一道同考点新题
                    </Button>
                    <Button
                      variant="glass"
                      size="sm"
                      type="button"
                      disabled={busy}
                      onClick={() => onReplace?.(selectedIndex, 'ai_variant', draftTier)}
                    >
                      <Sparkles size={13} className="text-teal-700" />
                      AI 情境变式改数
                    </Button>
                  </div>
                </div>

                {/* Reorder & Delete */}
                <div className="flex items-center gap-1.5 border-t border-slate-100 pt-3">
                  <Button
                    variant="ghost"
                    size="sm"
                    type="button"
                    className="flex-1"
                    disabled={busy || selectedIndex <= 0}
                    onClick={() => {
                      onMove?.(selectedIndex, -1)
                      setSelectedIndex((i) => Math.max(0, i - 1))
                    }}
                  >
                    <ArrowUp size={13} />
                    上移
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    type="button"
                    className="flex-1"
                    disabled={busy || selectedIndex >= paper.items.length - 1}
                    onClick={() => {
                      onMove?.(selectedIndex, 1)
                      setSelectedIndex((i) => Math.min(paper.items.length - 1, i + 1))
                    }}
                  >
                    <ArrowDown size={13} />
                    下移
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    type="button"
                    disabled={busy || paper.items.length <= 1}
                    title="删除当前题目"
                    onClick={() => onDelete?.(selectedIndex)}
                  >
                    <Trash2 size={13} className="text-rose-600" />
                  </Button>
                </div>
              </aside>
            )}
          </div>
          {editable && (
            <div className="no-print mt-5 rounded-xl border-2 border-dashed border-teal-300/80 bg-teal-50/30 p-3.5 flex flex-wrap items-center gap-2.5">
              <span className="text-xs font-semibold text-teal-900">从知识库挑题插入</span>
              <Select
                aria-label="选择知识点"
                className="text-xs min-w-0 w-full sm:w-64"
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
