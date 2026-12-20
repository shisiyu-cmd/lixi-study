import { ExternalLink, GitBranch, Minus, Plus, RotateCcw } from 'lucide-react'
import { useEffect, useId, useMemo, useRef, useState } from 'react'
import { api } from '../lib/api'
import {
  STAGE_LABELS,
  SUBJECT_META,
  type KnowledgeGraph,
  type KnowledgeNode,
  type StageType,
  type SubjectType,
} from '../types'
import { Card, Pressable } from './ui'

const SUBJECTS: SubjectType[] = ['math', 'physics', 'chemistry', 'biology']

const NODE_W = 164
const NODE_H = 48
const COL_GAP = 44
const ROW_GAP = 12
const PAD_X = 28
const HEAD_TOP = 16
const NODES_TOP = 80
const PAD_BOTTOM = 26

function shortLabel(text: string, max = 11) {
  const clean = (text || '').replace(/\s+/g, ' ').trim()
  return clean.length > max ? clean.slice(0, max) + '…' : clean
}

function bfs(startId: number, adjacency: Map<number, number[]>, excludeId?: number) {
  const seen = new Map<number, number>()
  let frontier = [startId]
  for (let depth = 1; depth <= 2; depth += 1) {
    const next: number[] = []
    for (const id of frontier) {
      for (const nb of adjacency.get(id) || []) {
        if (nb === excludeId || seen.has(nb)) continue
        seen.set(nb, depth)
        next.push(nb)
      }
    }
    if (next.length === 0) break
    frontier = next
  }
  return seen
}

export function KnowledgeGraphView({
  stage: propStage,
  subject: propSubject,
  onExportExam,
  onOpenNode,
}: {
  stage?: StageType
  subject?: SubjectType
  onExportExam?: (nodeId: number, subject: SubjectType, stage: StageType) => void
  onOpenNode?: (nodeId: number) => void
} = {}) {
  const [stage, setStage] = useState<StageType>(propStage || 'senior')
  const [subject, setSubject] = useState<SubjectType>(propSubject || 'physics')
  const [graph, setGraph] = useState<KnowledgeGraph | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [windowWidth, setWindowWidth] = useState(() => (typeof window === 'undefined' ? 1440 : window.innerWidth))
  const [view, setView] = useState({ x: 0, y: 0, k: 1 })
  const svgRef = useRef<SVGSVGElement>(null)
  const wrapRef = useRef<HTMLDivElement>(null)
  const dragRef = useRef<{ lastX: number; lastY: number; moved: boolean } | null>(null)
  const uid = useId().replace(/[^a-zA-Z0-9]/g, '')

  useEffect(() => {
    if (propStage) setStage(propStage)
  }, [propStage])

  useEffect(() => {
    if (propSubject) setSubject(propSubject)
  }, [propSubject])

  useEffect(() => {
    const onResize = () => setWindowWidth(window.innerWidth)
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [])

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError('')
    setSelectedId(null)
    api
      .getKnowledgeGraph(stage, subject)
      .then((g) => {
        if (!cancelled) setGraph(g)
      })
      .catch((e: unknown) => {
        if (!cancelled) {
          setGraph(null)
          setError(e instanceof Error ? e.message : '知识图谱加载失败')
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [stage, subject])

  const nodeById = useMemo(
    () => new Map((graph?.nodes || []).map((n) => [n.id, n] as const)),
    [graph],
  )

  const { parents, children, edges } = useMemo(() => {
    const p = new Map<number, number[]>()
    const c = new Map<number, number[]>()
    const es = (graph?.edges || []).filter(
      (e) => nodeById.has(e.source_node_id) && nodeById.has(e.target_node_id),
    )
    for (const e of es) {
      const pa = p.get(e.target_node_id) || []
      pa.push(e.source_node_id)
      p.set(e.target_node_id, pa)
      const ch = c.get(e.source_node_id) || []
      ch.push(e.target_node_id)
      c.set(e.source_node_id, ch)
    }
    return { parents: p, children: c, edges: es }
  }, [graph, nodeById])

  // Layered DAG layout: columns grouped by PEP volume (book), nodes inside each column ordered by code.
  const layout = useMemo(() => {
    const byBook = new Map<number, KnowledgeNode[]>()
    for (const n of graph?.nodes || []) {
      const bk = n.book || 1
      const arr = byBook.get(bk) || []
      arr.push(n)
      byBook.set(bk, arr)
    }
    const books = Array.from(byBook.entries()).sort((a, b) => a[0] - b[0])
    let maxRows = 1
    const columns = books.map(([bookNo, nodes], colIdx) => {
      const sorted = [...nodes].sort((a, b) => a.code.localeCompare(b.code))
      maxRows = Math.max(maxRows, sorted.length)
      const x = PAD_X + colIdx * (NODE_W + COL_GAP)
      const positioned = sorted.map((n, rowIdx) => ({
        node: n,
        x,
        y: NODES_TOP + rowIdx * (NODE_H + ROW_GAP),
      }))
      return {
        bookNo,
        title: sorted[0]?.book_title || `第 ${bookNo} 册`,
        x,
        nodes: positioned,
      }
    })
    const positions = new Map<number, { x: number; y: number }>()
    for (const col of columns) {
      for (const item of col.nodes) positions.set(item.node.id, { x: item.x, y: item.y })
    }
    const width = Math.max(
      720,
      PAD_X * 2 + Math.max(1, columns.length) * NODE_W + Math.max(0, columns.length - 1) * COL_GAP,
    )
    const height = Math.max(300, NODES_TOP + maxRows * (NODE_H + ROW_GAP) + PAD_BOTTOM)
    return { columns, positions, width, height }
  }, [graph])

  const ancestors = useMemo(
    () => (selectedId != null ? bfs(selectedId, parents, selectedId) : new Map<number, number>()),
    [selectedId, parents],
  )
  const descendants = useMemo(
    () => (selectedId != null ? bfs(selectedId, children, selectedId) : new Map<number, number>()),
    [selectedId, children],
  )
  const selectedNode = selectedId != null ? nodeById.get(selectedId) || null : null

  // Initial "readable focus" view: show the first 2-4 PEP volumes at legible node size; drag/pan for the rest.
  const defaultView = useMemo(() => {
    const base = windowWidth < 640 ? 2.75 : windowWidth < 1024 ? 2.0 : 1.55
    return { x: 0, y: (layout.height * (1 - base)) / 2, k: base }
  }, [layout.height, windowWidth])

  useEffect(() => {
    setView(defaultView)
  }, [stage, subject, defaultView])

  // Native non-passive wheel listener so the page does not scroll while zooming the DAG.
  useEffect(() => {
    const el = wrapRef.current
    if (!el) return
    const onWheel = (e: WheelEvent) => {
      e.preventDefault()
      const svg = svgRef.current
      if (!svg) return
      const rect = svg.getBoundingClientRect()
      if (!rect.width || !rect.height) return
      const unit = Math.max(layout.width / rect.width, layout.height / rect.height)
      const mx = (e.clientX - rect.left) * unit
      const my = (e.clientY - rect.top) * unit
      setView((v) => {
        const nk = Math.min(5, Math.max(0.45, v.k * (e.deltaY < 0 ? 1.1 : 0.9)))
        const ratio = nk / v.k
        return { k: nk, x: mx - (mx - v.x) * ratio, y: my - (my - v.y) * ratio }
      })
    }
    el.addEventListener('wheel', onWheel, { passive: false })
    return () => el.removeEventListener('wheel', onWheel)
  }, [layout.width, layout.height])

  function zoomBy(factor: number) {
    setView((v) => {
      const nk = Math.min(5, Math.max(0.45, v.k * factor))
      const ratio = nk / v.k
      const cx = layout.width / 2
      const cy = layout.height / 2
      return { k: nk, x: cx - (cx - v.x) * ratio, y: cy - (cy - v.y) * ratio }
    })
  }

  function handlePointerDown(e: React.PointerEvent<SVGSVGElement>) {
    if (e.button !== 0) return
    dragRef.current = { lastX: e.clientX, lastY: e.clientY, moved: false }
    e.currentTarget.setPointerCapture(e.pointerId)
  }

  function handlePointerMove(e: React.PointerEvent<SVGSVGElement>) {
    const drag = dragRef.current
    const svg = svgRef.current
    if (!drag || !svg) return
    const rect = svg.getBoundingClientRect()
    if (!rect.width || !rect.height) return
    const dx = e.clientX - drag.lastX
    const dy = e.clientY - drag.lastY
    if (Math.abs(dx) + Math.abs(dy) > 1.5) drag.moved = true
    drag.lastX = e.clientX
    drag.lastY = e.clientY
    const unit = Math.max(layout.width / rect.width, layout.height / rect.height)
    setView((v) => ({ ...v, x: v.x + (dx * unit) / v.k, y: v.y + (dy * unit) / v.k }))
  }

  function handlePointerUp(e: React.PointerEvent<SVGSVGElement>) {
    const drag = dragRef.current
    dragRef.current = null
    try {
      e.currentTarget.releasePointerCapture(e.pointerId)
    } catch {
      /* ignore release errors */
    }
    if (drag && !drag.moved) setSelectedId(null)
  }

  const hasFocus = selectedId != null
  const selectedParentList = selectedId != null ? parents.get(selectedId) || [] : []
  const selectedChildList = selectedId != null ? children.get(selectedId) || [] : []
  const selectedPath = selectedNode?.textbook_tree_path
    ? selectedNode.textbook_tree_path.split('/').join(' › ')
    : ''

  return (
    <div className="space-y-4">
      <div className="bg-white border border-slate-200 rounded-xl p-5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900">初高中数理化生课标知识图谱（分层交互 DAG）</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            按人教版册别分列布局 · 滚轮缩放 / 拖拽平移 · 点击节点高亮 1–2 跳先修与后继链路，并可直接出卷
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg border border-slate-200 p-0.5 bg-slate-50">
            {(['junior', 'senior'] as StageType[]).map((st) => (
              <Pressable
                key={st}
                onClick={() => setStage(st)}
                className={`px-3 py-1 rounded-md text-xs font-medium ${
                  stage === st ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600'
                }`}
              >
                {STAGE_LABELS[st]}
              </Pressable>
            ))}
          </div>

          <div className="inline-flex gap-1.5">
            {SUBJECTS.map((s) => {
              const sm = SUBJECT_META[s]
              return (
                <Pressable
                  key={s}
                  onClick={() => setSubject(s)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium border ${
                    subject === s
                      ? `${sm.bgSoft} ${sm.border} ${sm.text}`
                      : 'bg-white border-slate-200 text-slate-600'
                  }`}
                >
                  {sm.label}
                </Pressable>
              )
            })}
          </div>
        </div>
      </div>

      {error && (
        <div role="alert" className="bg-rose-50 border border-rose-200 rounded-xl p-3 text-xs text-rose-700">
          {error}
        </div>
      )}

      <Card className="block p-0 overflow-hidden">
        <div className="px-4 py-2.5 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-600">
            <span className="inline-flex items-center gap-1 font-semibold text-slate-800">
              <GitBranch className="w-3.5 h-3.5 text-teal-700" />
              {STAGE_LABELS[stage]}
              {SUBJECT_META[subject].label}
            </span>
            <span className="text-slate-400">·</span>
            <span>
              {graph?.nodes.length || 0} 个节点 / {edges.length} 条先修边
            </span>
            <span className="hidden sm:inline-flex items-center gap-2 ml-1">
              <span className="inline-flex items-center gap-1">
                <i className="w-2.5 h-2.5 rounded-sm bg-teal-600 inline-block" /> 选中
              </span>
              <span className="inline-flex items-center gap-1">
                <i className="w-2.5 h-2.5 rounded-sm bg-indigo-400 inline-block" /> 先修（1–2 跳）
              </span>
              <span className="inline-flex items-center gap-1">
                <i className="w-2.5 h-2.5 rounded-sm bg-sky-500 inline-block" /> 后继（1–2 跳）
              </span>
            </span>
          </div>

          <div className="flex items-center gap-1.5">
            <button
              type="button"
              aria-label="缩小图谱"
              onClick={() => zoomBy(0.86)}
              className="w-7 h-7 rounded-lg border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 inline-flex items-center justify-center"
            >
              <Minus className="w-3.5 h-3.5" />
            </button>
            <span className="text-[11px] text-slate-500 tabular-nums w-11 text-center">
              {Math.round(view.k * 100)}%
            </span>
            <button
              type="button"
              aria-label="放大图谱"
              onClick={() => zoomBy(1.16)}
              className="w-7 h-7 rounded-lg border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 inline-flex items-center justify-center"
            >
              <Plus className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={() => setView(defaultView)}
              className="h-7 px-2 rounded-lg border border-slate-200 bg-white text-[11px] text-slate-600 hover:bg-slate-50 inline-flex items-center gap-1"
            >
              <RotateCcw className="w-3 h-3" /> 重置
            </button>
          </div>
        </div>

        <div
          ref={wrapRef}
          className="relative w-full bg-gradient-to-b from-slate-50/70 to-white overflow-hidden"
          style={{ height: 500, touchAction: 'none' }}
        >
          {loading && (
            <div className="absolute inset-0 z-10 flex items-center justify-center bg-white/70 text-xs text-slate-500">
              正在加载分层知识图谱…
            </div>
          )}
          {!loading && graph && graph.nodes.length === 0 && (
            <div className="absolute inset-0 flex items-center justify-center text-xs text-slate-400">
              当前学科暂无知识点数据
            </div>
          )}
          <svg
            ref={svgRef}
            role="img"
            aria-label={`${STAGE_LABELS[stage]}${SUBJECT_META[subject].label}先修知识图谱`}
            viewBox={`0 0 ${layout.width} ${layout.height}`}
            preserveAspectRatio="xMidYMid meet"
            className="w-full h-full cursor-grab active:cursor-grabbing select-none"
            onPointerDown={handlePointerDown}
            onPointerMove={handlePointerMove}
            onPointerUp={handlePointerUp}
            onPointerCancel={() => {
              dragRef.current = null
            }}
          >
            <defs>
              {[
                ['base', '#cbd5e1'],
                ['anc', '#4f46e5'],
                ['desc', '#0284c7'],
                ['muted', '#e2e8f0'],
              ].map(([name, color]) => (
                <marker
                  key={name}
                  id={`${uid}-arrow-${name}`}
                  viewBox="0 0 10 10"
                  refX="8.5"
                  refY="5"
                  markerWidth="6"
                  markerHeight="6"
                  orient="auto-start-reverse"
                >
                  <path d="M 0 1 L 9 5 L 0 9 z" fill={color} />
                </marker>
              ))}
            </defs>

            <g transform={`translate(${view.x} ${view.y}) scale(${view.k})`}>
              {/* Book column headers */}
              {layout.columns.map((col) => (
                <g key={`col-${col.bookNo}`}>
                  <rect
                    x={col.x - 8}
                    y={HEAD_TOP}
                    width={NODE_W + 16}
                    height={44}
                    rx={12}
                    fill="#f1f5f9"
                    stroke="#e2e8f0"
                  />
                  <text
                    x={col.x + NODE_W / 2}
                    y={HEAD_TOP + 19}
                    textAnchor="middle"
                    fontSize="12"
                    fontWeight="700"
                    fill="#0f172a"
                    style={{
                      fontFamily: 'ui-sans-serif, system-ui, "Microsoft YaHei", sans-serif',
                      pointerEvents: 'none',
                    }}
                  >
                    {shortLabel(col.title, 12)}
                  </text>
                  <text
                    x={col.x + NODE_W / 2}
                    y={HEAD_TOP + 35}
                    textAnchor="middle"
                    fontSize="10"
                    fill="#64748b"
                    style={{
                      fontFamily: 'ui-sans-serif, system-ui, "Microsoft YaHei", sans-serif',
                      pointerEvents: 'none',
                    }}
                  >
                    第 {col.bookNo} 册 · {col.nodes.length} 个知识点
                  </text>
                </g>
              ))}

              {/* Edges */}
              {edges.map((e, idx) => {
                const ps = layout.positions.get(e.source_node_id)
                const pt = layout.positions.get(e.target_node_id)
                if (!ps || !pt) return null
                const sx = ps.x + NODE_W
                const sy = ps.y + NODE_H / 2
                const tx = pt.x
                const ty = pt.y + NODE_H / 2
                let d = ''
                if (Math.abs(tx - sx) < 6) {
                  const bulge = 26 + ((idx * 7) % 22)
                  d = `M ${sx} ${sy} C ${sx + bulge} ${sy - 12}, ${tx + bulge} ${ty + 12}, ${tx} ${ty}`
                } else {
                  const cdx = Math.max(30, Math.abs(tx - sx) * 0.42)
                  d = `M ${sx} ${sy} C ${sx + cdx} ${sy}, ${tx - cdx} ${ty}, ${tx} ${ty}`
                }
                const src = e.source_node_id
                const tgt = e.target_node_id
                const srcFocus = hasFocus && (src === selectedId || ancestors.has(src) || descendants.has(src))
                const tgtFocus = hasFocus && (tgt === selectedId || ancestors.has(tgt) || descendants.has(tgt))
                const bothFocus = srcFocus && tgtFocus
                let tone: 'base' | 'anc' | 'desc' | 'muted' = 'base'
                if (hasFocus) {
                  if (!bothFocus) tone = 'muted'
                  else if (src === selectedId || descendants.has(src) || descendants.has(tgt)) tone = 'desc'
                  else tone = 'anc'
                }
                const stroke =
                  tone === 'desc'
                    ? '#0284c7'
                    : tone === 'anc'
                      ? '#4f46e5'
                      : tone === 'muted'
                        ? '#e2e8f0'
                        : '#cbd5e1'
                const marker =
                  tone === 'muted'
                    ? `${uid}-arrow-muted`
                    : tone === 'desc'
                      ? `${uid}-arrow-desc`
                      : tone === 'anc'
                        ? `${uid}-arrow-anc`
                        : `${uid}-arrow-base`
                return (
                  <path
                    key={`${e.source_node_id}-${e.target_node_id}-${idx}`}
                    d={d}
                    fill="none"
                    stroke={stroke}
                    strokeWidth={bothFocus ? 2 : 1.2}
                    opacity={hasFocus ? (bothFocus ? 0.95 : 0.35) : 0.55}
                    markerEnd={`url(#${marker})`}
                    style={{ pointerEvents: 'none' }}
                  />
                )
              })}

              {/* Nodes */}
              {Array.from(layout.positions.entries()).map(([id, pos]) => {
                const n = nodeById.get(id)
                if (!n) return null
                const isSelected = selectedId === id
                const isAnc = selectedId != null && ancestors.has(id)
                const isDesc = selectedId != null && descendants.has(id)
                const faded = selectedId != null && !isSelected && !isAnc && !isDesc
                const depth = ancestors.get(id) || descendants.get(id) || 0
                const fill = isSelected ? '#0f766e' : isAnc ? '#eef2ff' : isDesc ? '#f0f9ff' : '#ffffff'
                const stroke = isSelected ? '#0f766e' : isAnc ? '#4f46e5' : isDesc ? '#0284c7' : '#cbd5e1'
                const titleColor = isSelected ? '#ffffff' : isAnc ? '#78350f' : isDesc ? '#0c4a6e' : '#0f172a'
                const subColor = isSelected ? '#ccfbf1' : '#64748b'
                return (
                  <g
                    key={id}
                    transform={`translate(${pos.x} ${pos.y})`}
                    opacity={faded ? 0.2 : 1}
                    style={{ cursor: 'pointer' }}
                    onPointerDown={(e) => e.stopPropagation()}
                    onClick={(e) => {
                      e.stopPropagation()
                      setSelectedId((prev) => (prev === id ? null : id))
                    }}
                  >
                    <title>{`${n.code} ${n.name}`}</title>
                    <rect
                      width={NODE_W}
                      height={NODE_H}
                      rx={10}
                      fill={fill}
                      stroke={stroke}
                      strokeWidth={isSelected ? 2.2 : isAnc || isDesc ? 1.5 : 1}
                    />
                    {depth > 0 && (
                      <>
                        <circle cx={NODE_W - 10} cy={10} r={7.5} fill={isAnc ? '#4f46e5' : '#0284c7'} />
                        <text
                          x={NODE_W - 10}
                          y={13.2}
                          textAnchor="middle"
                          fontSize="8.5"
                          fontWeight="700"
                          fill="#ffffff"
                          style={{ pointerEvents: 'none' }}
                        >
                          {depth}
                        </text>
                      </>
                    )}
                    <text
                      x={10}
                      y={16}
                      fontSize="9.5"
                      fontWeight="600"
                      fill={subColor}
                      style={{
                        fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace',
                        pointerEvents: 'none',
                      }}
                    >
                      {n.code}
                    </text>
                    <text
                      x={10}
                      y={35}
                      fontSize="12"
                      fontWeight="600"
                      fill={titleColor}
                      style={{
                        fontFamily: 'ui-sans-serif, system-ui, "Microsoft YaHei", sans-serif',
                        pointerEvents: 'none',
                      }}
                    >
                      {shortLabel(n.name, 11)}
                    </text>
                  </g>
                )
              })}
            </g>
          </svg>

          <div className="absolute left-3 bottom-2.5 text-[10.5px] text-slate-400 bg-white/85 backdrop-blur px-2 py-1 rounded-md border border-slate-200/70 pointer-events-none">
            拖拽空白处平移 · 滚轮以指针为中心缩放 · 点击节点高亮链路
          </div>
        </div>

        {/* Selected node detail / chain panel */}
        <div className="border-t border-slate-100 px-4 py-3.5 bg-slate-50/40">
          {!selectedNode ? (
            <div className="text-xs text-slate-500">
              点击图中任意节点：高亮 1–2 跳先修与后继链路；再次点击或点击空白处取消选择。
            </div>
          ) : (
            <div className="space-y-2.5">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-mono text-[11px] px-1.5 py-0.5 rounded bg-teal-700 text-white font-semibold">
                      {selectedNode.code}
                    </span>
                    <span className="text-sm font-bold text-slate-900">{selectedNode.name}</span>
                    <span className="text-[11px] text-slate-500">
                      {selectedNode.book_title || `第 ${selectedNode.book || 1} 册`} · 难度{' '}
                      {selectedNode.difficulty}/5
                    </span>
                  </div>
                  {selectedPath && <div className="text-[11px] text-slate-500 mt-1">{selectedPath}</div>}
                </div>
                <div className="flex flex-wrap items-center gap-2 shrink-0">
                  {onOpenNode && (
                    <button
                      type="button"
                      onClick={() => onOpenNode(selectedNode.id)}
                      className="h-7 px-2.5 rounded-lg border border-slate-200 bg-white text-[11px] font-medium text-slate-700 hover:bg-slate-50 inline-flex items-center gap-1"
                    >
                      查看精讲卡
                    </button>
                  )}
                  {onExportExam && (
                    <button
                      type="button"
                      onClick={() => onExportExam(selectedNode.id, subject, stage)}
                      className="h-7 px-2.5 rounded-lg bg-teal-700 text-white text-[11px] font-semibold hover:bg-teal-800 inline-flex items-center gap-1"
                    >
                      用此节点出卷 <ExternalLink className="w-3 h-3" />
                    </button>
                  )}
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-[11px]">
                <div className="rounded-lg border border-indigo-200/80 bg-indigo-50/60 px-2.5 py-2">
                  <div className="font-semibold text-indigo-800 mb-1">
                    先修链路（1–2 跳，{ancestors.size} 个）
                  </div>
                  <div className="flex flex-wrap gap-1">
                    {ancestors.size === 0 && <span className="text-slate-400">无先修前置节点</span>}
                    {Array.from(ancestors.entries()).map(([nid, depth]) => {
                      const nn = nodeById.get(nid)
                      if (!nn) return null
                      return (
                        <button
                          key={nid}
                          type="button"
                          onClick={() => setSelectedId(nid)}
                          className="px-1.5 py-0.5 rounded bg-white border border-indigo-200 text-indigo-900 hover:bg-indigo-100"
                        >
                          {depth}跳 · {nn.name}
                        </button>
                      )
                    })}
                  </div>
                </div>
                <div className="rounded-lg border border-sky-200/80 bg-sky-50/60 px-2.5 py-2">
                  <div className="font-semibold text-sky-800 mb-1">
                    后继链路（1–2 跳，{descendants.size} 个）
                  </div>
                  <div className="flex flex-wrap gap-1">
                    {descendants.size === 0 && <span className="text-slate-400">无后继知识点</span>}
                    {Array.from(descendants.entries()).map(([nid, depth]) => {
                      const nn = nodeById.get(nid)
                      if (!nn) return null
                      return (
                        <button
                          key={nid}
                          type="button"
                          onClick={() => setSelectedId(nid)}
                          className="px-1.5 py-0.5 rounded bg-white border border-sky-200 text-sky-900 hover:bg-sky-100"
                        >
                          {depth}跳 · {nn.name}
                        </button>
                      )
                    })}
                  </div>
                </div>
              </div>

              {(selectedParentList.length > 0 || selectedChildList.length > 0) && (
                <div className="text-[11px] text-slate-500">
                  直接先修：
                  {selectedParentList.length
                    ? selectedParentList
                        .map((id) => nodeById.get(id)?.name)
                        .filter(Boolean)
                        .join('、')
                    : '无'}
                  ；直接后继：
                  {selectedChildList.length
                    ? selectedChildList
                        .map((id) => nodeById.get(id)?.name)
                        .filter(Boolean)
                        .join('、')
                    : '无'}
                </div>
              )}
            </div>
          )}
        </div>
      </Card>
    </div>
  )
}