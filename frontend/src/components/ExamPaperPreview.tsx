import { useEffect, useMemo, useRef, useState } from 'react'
import { ArrowDown, ArrowUp, Bot, Check, Copy, Monitor, PanelLeftClose, PanelLeftOpen, PanelRight, Redo2, RefreshCw, Trash2, Undo2 } from 'lucide-react'
import { ExportMenu } from '../features/exam-studio/ExportMenu'
import { layoutOptions, paperSpec, spacingOptions, type Layout, type Kind, type SpacingMode } from '../features/exam-studio/paperSpecs'
import {
  bookTitleOf,
  type CandidateCard,
  type CandidatePreviewResponse,
  type KP,
  type Paper,
  type PaperItem,
  type PaperViewportState,
  type ReplaceMode,
} from '../features/exam-studio/models'
import { Button, DataTable, Input, Select, SegmentedControl, TierBadge } from './ui'
import { ApiError } from '../lib/api'
import { CandidateCompare } from './paper-preview/CandidateCompare'
import { PaperPageView } from './paper-preview/PaperPageView'
import { ReplacementActions } from './paper-preview/ReplacementActions'
import { ProofPageView } from './paper-preview/ProofPageView'

export interface Props {
  paper: Paper
  onDownload: (kind: string, layout?: string, expectedRevision?: string, spacing?: SpacingMode) => Promise<void> | void
  onClose: () => void
  editable?: boolean
  busy?: boolean
  catalog?: KP[]
  onReplace?: (idx: number, mode: ReplaceMode, tier?: string) => void
  onPreviewCandidates?: (
    idx: number,
    mode: ReplaceMode,
    opts?: { tier?: string; allow_seen?: boolean; allow_cross_tier?: boolean; include_open_bank?: boolean; limit?: number },
  ) => Promise<CandidatePreviewResponse>
  onApplyCandidate?: (idx: number, candidateId: string, expectedRevision: number) => Promise<void>
  agentMode?: 'agent_first' | 'agent_only' | 'api_first'
  preferredAgent?: string
  preferredAgentName?: string
  agentCatalog?: { id: string; name: string }[]
  paperAgentJobs?: {
    id: number
    job_type?: string
    status: 'pending' | 'claimed' | 'completed' | 'rejected' | 'cancelled'
    target_agent: string
    target_agent_name: string
    slot_index: number | null
    payload?: Record<string, unknown>
    expected_revision?: number | null
    validation_error: string
    prompt: string
    result?: Record<string, unknown> | null
  }[]
  onRequestAgentVariant?: (idx: number, targetAgent?: string) => void
  onApproveAgentJob?: (jobId: number) => void
  onApproveItemReview?: (idx: number) => void
  onCancelAgentJob?: (jobId: number) => void
  onSwitchPreferredAgent?: (agentId: string) => void
  onRefreshAgentJobs?: () => void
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
    onPreviewCandidates,
    onApplyCandidate,
    agentMode = 'agent_first',
    preferredAgent = 'antigravity',
    preferredAgentName = 'Antigravity',
    agentCatalog = [],
    paperAgentJobs = [],
    onRequestAgentVariant,
    onApproveAgentJob,
    onApproveItemReview,
    onCancelAgentJob,
    onSwitchPreferredAgent,
    onRefreshAgentJobs,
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
  const [spacing, setSpacingState] = useState<SpacingMode>(() => {
    if (initialViewport?.spacing === 'compact' || initialViewport?.spacing === 'writing') {
      return initialViewport.spacing
    }
    try {
      const saved = localStorage.getItem('lixi_preview_spacing')
      if (saved === 'compact' || saved === 'writing') return saved
    } catch {
      // ignore storage errors
    }
    return 'writing'
  })
  const chooseSpacing = (next: SpacingMode) => {
    setSpacingState(next)
    try {
      localStorage.setItem('lixi_preview_spacing', next)
    } catch {
      // ignore storage errors
    }
  }
  const [mode, setMode] = useState<'edit' | 'proof'>(initialViewport?.previewMode || 'edit')
  const spec = paperSpec(layout)
  const [download, setDownload] = useState('')
  const [downloadError, setDownloadError] = useState('')
  async function runDownload(kind: string, layoutArg?: string, expectedRevision?: string, spacingArg?: SpacingMode) {
    if (download) return
    setDownload(kind)
    setDownloadError('')
    try {
      await onDownload(kind, layoutArg, expectedRevision, spacingArg ?? spacing)
    } catch (e) {
      setDownloadError(e instanceof Error ? e.message : '导出失败，请检查题目公式与格式')
    } finally {
      setDownload('')
    }
  }
  const jumpToQuestion = (idx: number) => {
    const safeIdx = Math.max(0, Math.min(idx, Math.max(0, paper.items.length - 1)))
    setDownloadError('')
    if (viewMode === 'sheet' || viewMode === 'spec') setViewMode('student')
    setMode('edit')
    setSelectedIndex(safeIdx)
    if (editable) setShowInspector(true)
    window.requestAnimationFrame(() => {
      const el = document.querySelector(`[data-question-index="${safeIdx}"]`)
      if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' })
    })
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
  const [draftTier, setDraftTier] = useState<string>(
    String(paper.items[selectedIndex]?.template_tier || paper.items[selectedIndex]?.tier || 'medium'),
  )
  const [newNodeId, setNewNodeId] = useState<number | ''>('')
  const [newPoints, setNewPoints] = useState(5)
  const [candOpen, setCandOpen] = useState(false)
  const [candIdx, setCandIdx] = useState(0)
  const [candMode, setCandMode] = useState<ReplaceMode>('same_node')
  const [candTier, setCandTier] = useState<string | undefined>(undefined)
  const [candLoading, setCandLoading] = useState(false)
  const [candApplying, setCandApplying] = useState(false)
  const [candError, setCandError] = useState('')
  const [candData, setCandData] = useState<CandidatePreviewResponse | null>(null)
  const [copiedJobId, setCopiedJobId] = useState<number | null>(null)
  const [dismissedJobIds, setDismissedJobIds] = useState<number[]>([])
  const candTicketRef = useRef(0)
  const activeAgentJobs = paperAgentJobs.filter((j) => j.status === 'pending' || j.status === 'claimed')
  const pendingApprovalJobs = paperAgentJobs.filter((j) => {
    if (j.status !== 'completed' || dismissedJobIds.includes(j.id)) return false
    const current = j.slot_index == null ? undefined : paper.items[j.slot_index]
    if (!current || (j.payload?.slot_id && current.slot_id !== j.payload.slot_id)) return false
    if (!j.payload?.batch_variant && j.expected_revision != null && j.expected_revision !== paper.revision) return false
    const res = j.result as Record<string, unknown> | null | undefined
    return Boolean(res && res.applied_directly === false && res.candidate_item)
  })

  const lastCandidateOptions = useRef<{ allow_seen?: boolean; allow_cross_tier?: boolean; include_open_bank?: boolean } | undefined>(undefined)
  const openCandidateCompare = (
    idx: number,
    nextMode: ReplaceMode = 'same_node',
    tierOverride?: string,
    extra?: { allow_seen?: boolean; allow_cross_tier?: boolean; include_open_bank?: boolean },
  ) => {
    if (!onPreviewCandidates) {
      onReplace?.(idx, nextMode, tierOverride)
      return
    }
    lastCandidateOptions.current = extra
    const ticket = ++candTicketRef.current
    setSelectedIndex(idx)
    setShowInspector(true)
    setCandOpen(true)
    setCandIdx(idx)
    setCandMode(nextMode)
    // Only send explicit tier when caller overrides difficulty; otherwise backend matches actual template_tier
    const effectiveTier = tierOverride || undefined
    setCandTier(effectiveTier)
    setCandLoading(true)
    setCandError('')
    setCandData(null)
    onPreviewCandidates(idx, nextMode, {
      ...(effectiveTier ? { tier: effectiveTier } : {}),
      allow_seen: extra?.allow_seen,
      allow_cross_tier: extra?.allow_cross_tier,
      include_open_bank: extra?.include_open_bank ?? false,
      limit: 3,
    })
      .then((res) => {
        if (ticket !== candTicketRef.current) return
        setCandData(res)
      })
      .catch((e) => {
        if (ticket !== candTicketRef.current) return
        setCandError((e as Error).message || '获取候选题目失败')
      })
      .finally(() => {
        if (ticket === candTicketRef.current) setCandLoading(false)
      })
  }

  const closeCandidateCompare = () => {
    ++candTicketRef.current
    setCandOpen(false)
    setCandLoading(false)
    setCandError('')
  }

  const handleApplyCandidate = async (cand: CandidateCard) => {
    if (!onApplyCandidate || !candData) return
    setCandApplying(true)
    setCandError('')
    try {
      await onApplyCandidate(candIdx, cand.candidate_id, candData.base_revision)
      closeCandidateCompare()
    } catch (e) {
      if (e instanceof ApiError && e.status === 410 && candMode !== 'ai_variant') {
        openCandidateCompare(candIdx, candMode, candTier, lastCandidateOptions.current)
        return
      }
      setCandError((e as Error).message || '应用候选失败，请重新获取候选')
    } finally {
      setCandApplying(false)
    }
  }

  useEffect(() => {
    // Discard stale preview when paper id or revision changes externally
    setCandOpen(false)
    setCandData(null)
  }, [paper.id, paper.revision])

  useEffect(() => {
    const safeIdx = Math.max(0, Math.min(selectedIndex, Math.max(0, paper.items.length - 1)))
    if (safeIdx !== selectedIndex) setSelectedIndex(safeIdx)
    const cur = paper.items[safeIdx]
    if (cur) {
      setDraftPts(Number(cur.points ?? 5))
      setDraftTier(String(cur.template_tier || cur.tier || 'medium'))
    }
  }, [selectedIndex, paper.items])

  useEffect(() => {
    onViewportChange?.({
      layout,
      spacing,
      viewMode,
      previewMode: mode,
      selectedIndex,
      pageIndex,
      zoom,
    })
  }, [layout, spacing, viewMode, mode, selectedIndex, pageIndex, zoom, onViewportChange])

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
            <Button variant="ghost" size="sm" onClick={onToggleWidth} title={folded ? '展开左侧出卷设置栏' : '收起左侧出卷设置栏'}>
              {folded ? <PanelLeftOpen size={15} /> : <PanelLeftClose size={15} />}
              {folded ? '展开设置栏' : '收起设置栏'}
            </Button>
            {paper.mode !== 'draft' && paper.items.length > 40 && (
              <span className="text-xs text-slate-600">超过 40 题，请用配套答题卡或分卷后导出 OMR 识别卡。</span>
            )}
            <ExportMenu
              paper={paper}
              activeLayout={layout}
              activeSpacing={spacing}
              omr={paper.mode !== 'draft' && (paper.omr_available ?? paper.choice)}
              download={download}
              externalOpen={preflightOpen}
              onExternalOpenChange={onPreflightOpenChange}
              onDownload={runDownload}
              onJumpToQuestion={jumpToQuestion}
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
              <SegmentedControl<SpacingMode>
                label="布局空间"
                value={spacing}
                change={chooseSpacing}
                options={spacingOptions}
              />
            </div>
            <span className="stage-format">
              {spec.name} 配套（{spec.dimensions}
              {spec.wide ? ' 对折' : ''}） · {spacing === 'writing' ? '留白作答（含大题手写区）' : '省纸紧凑（控页省纸）'}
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
      {editable && activeAgentJobs.length > 0 && (
        <div
          role="status"
          aria-live="polite"
          className="no-print rounded-2xl border border-teal-200 bg-teal-50/85 px-4 py-3 space-y-2 text-xs text-teal-950"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 font-semibold">
              <Bot className="w-4 h-4 text-teal-700 shrink-0" />
              <span>
                Agent 变式协作进行中（{activeAgentJobs.length} 条待回写 · 回传后将进入教师核准区，不会自动覆写试卷）
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              {agentCatalog.length > 0 && onSwitchPreferredAgent && (
                <Select
                  aria-label="切换默认 Agent"
                  value={preferredAgent}
                  onChange={(e) => onSwitchPreferredAgent(e.target.value)}
                  className="h-8 text-xs"
                >
                  {agentCatalog.map((ag) => (
                    <option key={ag.id} value={ag.id}>
                      默认：{ag.name.split('（')[0]}
                    </option>
                  ))}
                  <option value="any">任意已接入 Agent</option>
                </Select>
              )}
              {onRefreshAgentJobs && (
                <Button variant="glass" size="sm" type="button" onClick={() => onRefreshAgentJobs()}>
                  <RefreshCw className="w-3 h-3" />
                  立即同步
                </Button>
              )}
            </div>
          </div>
          <div className="space-y-1.5">
            {activeAgentJobs.map((j) => (
              <div
                key={j.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-white/90 border border-teal-200/80 px-3 py-2"
              >
                <div className="min-w-0 space-y-0.5">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-mono font-bold text-teal-800">#{j.id}</span>
                    <span className="font-medium text-slate-800">
                      {j.slot_index != null ? `第 ${j.slot_index + 1} 题变式` : '试卷变式'}
                    </span>
                    <span className="text-slate-500">→ {j.target_agent_name}</span>
                    <span className="rounded-full bg-teal-100 text-teal-800 px-2 py-0.5 text-[10px] font-semibold">
                      {j.status === 'claimed' ? 'Agent 创作验算中' : '等待 Agent 接单'}
                    </span>
                  </div>
                  {j.validation_error && (
                    <div className="text-[11px] text-rose-700">上次验算未通过：{j.validation_error}</div>
                  )}
                </div>
                <div className="flex items-center gap-1.5">
                  <Button
                    variant="glass"
                    size="sm"
                    type="button"
                    onClick={() => {
                      void navigator.clipboard
                        ?.writeText(j.prompt)
                        .then(() => {
                          setCopiedJobId(j.id)
                          window.setTimeout(() => setCopiedJobId((cur) => (cur === j.id ? null : cur)), 1800)
                        })
                        .catch(() => {})
                    }}
                  >
                    {copiedJobId === j.id ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                    {copiedJobId === j.id ? '已复制指令' : '复制任务指令'}
                  </Button>
                  {onCancelAgentJob && (
                    <Button variant="ghost" size="sm" type="button" onClick={() => onCancelAgentJob(j.id)}>
                      取消
                    </Button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
      {editable && pendingApprovalJobs.length > 0 && (
        <div
          role="region"
          aria-label="待教师核准的 Agent 变式候选"
          className="no-print rounded-2xl border border-amber-300 bg-amber-50/90 px-4 py-3 space-y-2.5 text-xs text-amber-950"
        >
          <div className="flex items-center gap-2 font-semibold">
            <Bot className="w-4 h-4 text-amber-700 shrink-0" />
            <span>
              有 {pendingApprovalJobs.length} 道变式候选等待教师核准（算式自洽不等于题干建模正确，请审阅后再应用）
            </span>
          </div>
          <div className="space-y-2">
            {pendingApprovalJobs.map((j) => {
              const res = (j.result || {}) as Record<string, unknown>
              const cand = (res.candidate_item || {}) as PaperItem
              const arithOk = Boolean(res.arithmetic_verified)
              const vExpr = String(res.verify_expr || '')
              return (
                <div key={j.id} className="rounded-xl bg-white border border-amber-200 p-3 space-y-1.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-mono font-bold text-teal-800">#{j.id}</span>
                      <span className="font-semibold text-slate-900">
                        {j.slot_index != null ? `第 ${j.slot_index + 1} 题候选` : '变式候选'}
                      </span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                          arithOk
                            ? 'bg-amber-100 text-amber-900'
                            : 'bg-rose-100 text-rose-800'
                        }`}
                      >
                        {arithOk ? '算式自洽 · 请核对建模与答案' : '未通过算式检查 · 请人工审校'}
                      </span>
                      {vExpr && (
                        <span className="font-mono text-[11px] text-slate-600 bg-slate-100 px-1.5 py-0.5 rounded">
                          验算式：{vExpr}
                        </span>
                      )}
                    </div>
                    <div className="flex items-center gap-1.5">
                      {onApproveAgentJob && (
                        <Button
                          variant="primary"
                          size="sm"
                          type="button"
                          disabled={busy}
                          onClick={() => onApproveAgentJob(j.id)}
                        >
                          <Check className="w-3 h-3" />
                          核准并应用到{j.slot_index != null ? `第 ${j.slot_index + 1} 题` : '试卷'}
                        </Button>
                      )}
                      <Button
                        variant="ghost"
                        size="sm"
                        type="button"
                        onClick={() => setDismissedJobIds((prev) => [...prev, j.id])}
                      >
                        暂不应用
                      </Button>
                    </div>
                  </div>
                  <div className="text-slate-800 leading-relaxed">{cand.stem}</div>
                  {cand.choices && cand.choices.length > 0 && (
                    <div className="grid grid-cols-2 gap-1 text-[11px] text-slate-700">
                      {cand.choices.map((c, ci) => (
                        <div key={ci}>
                          {'ABCD'[ci]}. {c}
                        </div>
                      ))}
                    </div>
                  )}
                  <div className="text-[11px] text-slate-600">
                    参考答案：<b className="text-teal-800">{cand.key || '见解析'}</b>
                    {cand.solution ? ` · 解析：${cand.solution}` : ''}
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      )}
      {downloadError && (() => {
        const qMatch = downloadError.match(/第\s*(\d+)\s*题/)
        const badQ = qMatch ? Number(qMatch[1]) : null
        const canJump = Boolean(badQ && badQ >= 1 && badQ <= paper.items.length)
        return (
          <div
            role="alert"
            className="no-print rounded-2xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-800 flex flex-wrap items-center justify-between gap-2"
          >
            <span>导出失败：{downloadError}</span>
            <div className="flex items-center gap-1.5">
              {canJump && badQ != null && (
                <Button variant="primary" size="sm" type="button" onClick={() => jumpToQuestion(badQ - 1)}>
                  定位到第 {badQ} 题核对
                </Button>
              )}
              <Button variant="ghost" size="sm" type="button" onClick={() => setDownloadError('')}>
                关闭
              </Button>
            </div>
          </div>
        )
      })()}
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
          key={layout + ':' + spacing + ':' + viewMode}
          kind={viewMode}
          layout={layout}
          spacing={spacing}
          paper={paper}
          onSheet={() => runDownload('sheet', layout, undefined, spacing)}
          onJumpToQuestion={jumpToQuestion}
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
              (showInspector || candOpen) && editable
                ? folded
                  ? 'grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_320px] gap-4 items-start'
                  : 'grid grid-cols-1 2xl:grid-cols-[minmax(0,1fr)_320px] gap-4 items-start'
                : ''
            }
          >
            <div className="min-w-0">
              <PaperPageView
                key={layout + ':' + spacing + ':' + viewMode}
                {...props}
                onOpenCandidates={onPreviewCandidates ? (i, m, t) => openCandidateCompare(i, m, t) : undefined}
                layout={layout}
                spacing={spacing}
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

            {(showInspector || candOpen) && editable && selectedItem && (
              <div className="no-print space-y-3 sticky top-16">
                <CandidateCompare
                  open={candOpen}
                  loading={candLoading}
                  applying={candApplying}
                  error={candError}
                  data={candData}
                  slotIndex={candIdx}
                  mode={candMode}
                  onClose={closeCandidateCompare}
                  onReload={(opts) =>
                    openCandidateCompare(candIdx, opts.mode ?? candMode, candTier, {
                      allow_seen: opts.allow_seen,
                      allow_cross_tier: opts.allow_cross_tier,
                      include_open_bank: opts.include_open_bank,
                    })
                  }
                  onApply={handleApplyCandidate}
                />
                {showInspector && (
                  <aside
                    aria-label="题目属性面板"
                    className="rounded-2xl border border-slate-200/90 bg-white p-4 space-y-4 shadow-2xs"
                  >
                <div className="flex items-center justify-between gap-2 border-b border-slate-100 pb-2.5">
                  <div>
                    <div className="text-sm font-bold text-slate-900">第 {selectedIndex + 1} 题属性</div>
                    <div className="text-[11px] text-slate-500">
                      共 {paper.items.length} 题 · 卷面总分 {paper.total} 分
                    </div>
                  </div>
                  <div className="flex flex-col items-end gap-1">
                    <TierBadge tier={selectedItem.template_tier || selectedItem.tier || 'medium'} />
                    {selectedItem.template_tier && selectedItem.template_tier !== selectedItem.tier && (
                      <span className="text-[10px] text-amber-800 bg-amber-50 border border-amber-200 rounded-full px-1.5 py-0.2">
                        目标：
                        {selectedItem.tier === 'hard'
                          ? '压轴'
                          : selectedItem.tier === 'basic'
                            ? '基础'
                            : '中档'}
                      </span>
                    )}
                  </div>
                </div>

                {selectedItem.needs_teacher_review && (
                  <div className="rounded-xl border border-amber-200 bg-amber-50/85 p-2.5 text-[11px] text-amber-950 space-y-1.5">
                    <div className="font-semibold">本题待教师核准（外部题库/AI 来源）</div>
                    <p className="text-amber-900/90 leading-snug">
                      核对题干、答案与解析无误后点下方核准；未核准题目交卷时将强制进入待复核队列。
                    </p>
                    {onApproveItemReview && (
                      <Button
                        variant="primary"
                        size="sm"
                        type="button"
                        className="w-full"
                        disabled={busy}
                        onClick={() => onApproveItemReview(selectedIndex)}
                      >
                        <Check className="w-3 h-3" />
                        核准本题
                      </Button>
                    )}
                  </div>
                )}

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
                  <ReplacementActions
                    item={selectedItem}
                    index={selectedIndex}
                    tier={
                      draftTier !== String(selectedItem.template_tier || selectedItem.tier || 'medium')
                        ? draftTier
                        : undefined
                    }
                    busy={busy}
                    agentMode={agentMode}
                    preferredAgentName={preferredAgentName}
                    onRequestAgentVariant={onRequestAgentVariant ? (i) => onRequestAgentVariant(i) : undefined}
                    onReplace={onReplace}
                    onOpenCandidates={onPreviewCandidates ? (i, m, t) => openCandidateCompare(i, m, t) : undefined}
                  />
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
