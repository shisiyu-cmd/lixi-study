import { BookmarkPlus, Bot, Check, Copy, Plus, Sparkles, Pencil, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { VectorFigure } from '../../components/FigureBox'
import { MathText } from '../../components/MathText'
import { Button, ConfirmDialog, type ConfirmState, EmptyState, Input, Modal, SegmentedControl, Select, Skeleton, Textarea, useToast } from '../../components/ui'
import { api } from '../../lib/api'
import type { StageType, SubjectType } from '../../types'
import { BankEditor, type BankItem } from './BankEditor'
import type { KP, PaperItem } from './models'

const INN_OPTIONS = [
  { value: 'new_definition', label: '新定义压轴探究' },
  { value: 'tech_context', label: '前沿科技情境建模' },
  { value: 'open_ended', label: '开放性/结构不良' },
  { value: 'lab_innovation', label: '实验创新与误差溯源' },
  { value: 'cross_discipline', label: '跨学科综合融合' },
] as const

export function InnovationAndBankModal({
  open,
  onClose,
  subject,
  stage,
  catalog,
  canInsert,
  onInsertItem,
}: {
  open: boolean
  onClose: () => void
  subject: SubjectType
  stage: StageType
  catalog: KP[]
  canInsert: boolean
  onInsertItem?: (item: PaperItem) => Promise<void>
}) {
  const toast = useToast()
  const [tab, setTab] = useState<'innovate' | 'bank'>('innovate')
  const [nodeId, setNodeId] = useState<number>(catalog[0]?.id || 0)
  const [innType, setInnType] = useState<'new_definition' | 'tech_context' | 'open_ended' | 'lab_innovation' | 'cross_discipline'>('tech_context')
  const [bgText, setBgText] = useState('')
  const [activeOp, setActiveOp] = useState<'idle' | 'generating' | 'saving' | 'inserting' | 'deleting'>('idle')
  const isGenerating = activeOp === 'generating'
  const isSaving = activeOp === 'saving'
  const isInserting = activeOp === 'inserting'
  const opBusy = activeOp !== 'idle'
  const [previewSnap, setPreviewSnap] = useState<{
    item: PaperItem
    targetNodeId: number
    targetNodeCode: string
    targetNodeName: string
    targetStage: StageType
    targetSubject: SubjectType
    requestedType: typeof innType
    verified: boolean
    needsReview: boolean
    isFallback: boolean
    fallbackReason: string
    verifyError: string
    nodeMatched: boolean
    typeMatched: boolean
    sourceNodeCode: string
    savedId: number | null
  } | null>(null)
  const [pendingInnJob, setPendingInnJob] = useState<{
    id: number
    target_agent_name: string
    prompt: string
    reqNode: KP
    reqType: typeof innType
  } | null>(null)
  const [copiedInnPrompt, setCopiedInnPrompt] = useState(false)
  const genAbort = useRef<AbortController | null>(null)
  const genSeq = useRef(0)

  const invalidateGeneration = useCallback(() => {
    ++genSeq.current
    genAbort.current?.abort()
    genAbort.current = null
    setPreviewSnap(null)
    setPendingInnJob(null)
    setActiveOp((cur) => (cur === 'generating' ? 'idle' : cur))
  }, [])

  useEffect(() => {
    if (!pendingInnJob) return
    let alive = true
    const timer = window.setInterval(async () => {
      try {
        const j = await api.getAgentJob(pendingInnJob.id)
        if (!alive) return
        if (j.status === 'completed' && j.result && (j.result as { item?: unknown }).item) {
          const r = j.result as {
            item: PaperItem
            verified?: boolean
            needs_teacher_review?: boolean
            node_matched?: boolean
            type_matched?: boolean
            source_node_code?: string
          }
          setPreviewSnap({
            item: r.item,
            targetNodeId: pendingInnJob.reqNode.id,
            targetNodeCode: pendingInnJob.reqNode.code,
            targetNodeName: pendingInnJob.reqNode.name,
            targetStage: stage,
            targetSubject: subject,
            requestedType: pendingInnJob.reqType,
            verified: Boolean(r.verified ?? true),
            needsReview: Boolean(r.needs_teacher_review ?? true),
            isFallback: false,
            fallbackReason: '',
            verifyError: '',
            nodeMatched: Boolean(r.node_matched ?? true),
            typeMatched: Boolean(r.type_matched ?? true),
            sourceNodeCode: r.source_node_code || pendingInnJob.reqNode.code,
            savedId: null,
          })
          setPendingInnJob(null)
          toast(`${j.claimed_by_agent || j.target_agent_name} 已生成并通过校验，请核对后存入校本题库`, 'success')
        } else if (j.status === 'cancelled') {
          setPendingInnJob(null)
        }
      } catch {
        // ignore transient errors
      }
    }, 2500)
    return () => {
      alive = false
      window.clearInterval(timer)
    }
  }, [pendingInnJob, stage, subject, toast])

  useEffect(() => () => genAbort.current?.abort(), [])
  useEffect(() => {
    if (!open) {
      invalidateGeneration()
    }
  }, [open, invalidateGeneration])

  const [editing, setEditing] = useState<BankItem | null>(null)
  const [confirm, setConfirm] = useState<ConfirmState>(null)
  const pending = useRef(0)
  const [offset, setOffset] = useState(0)
  const [total, setTotal] = useState(0)
  const [bankError, setBankError] = useState('')
  const [bankItems, setBankItems] = useState<BankItem[]>([])
  const [bankLoading, setBankLoading] = useState(false)
  const [bankQuery, setBankQuery] = useState('')
  const [onlyInn, setOnlyInn] = useState(false)
  const [bankRev, setBankRev] = useState(0)
  const prevQuery = useRef(bankQuery)

  useEffect(() => {
    if (catalog.length && !catalog.some((c) => c.id === nodeId)) {
      setNodeId(catalog[0].id)
    }
  }, [catalog, nodeId])

  const loadBank = useCallback(async () => {
    const id = ++pending.current
    setBankLoading(true)
    setBankError('')
    try {
      const res = await api.listPrivateBank({ subject, stage, innovation_only: onlyInn, q: bankQuery.trim(), offset })
      if (id !== pending.current) return
      if (offset && !res.items.length) {
        setOffset(0)
        return
      }
      setTotal(res.count)
      setBankItems(res.items as unknown as BankItem[])
    } catch (e) {
      if (id !== pending.current) return
      setBankItems([])
      setTotal(0)
      setBankError(e instanceof Error ? e.message : '加载校本题库失败')
    } finally {
      if (id === pending.current) setBankLoading(false)
    }
  }, [subject, stage, onlyInn, bankQuery, offset])

  useEffect(() => {
    if (!open || tab !== 'bank') return
    const queryChanged = prevQuery.current !== bankQuery
    prevQuery.current = bankQuery
    setBankLoading(true)
    const timer = window.setTimeout(() => void loadBank(), queryChanged ? 180 : 0)
    return () => {
      window.clearTimeout(timer)
      ++pending.current
    }
  }, [open, tab, loadBank, bankQuery, bankRev])

  function askDelete(item: BankItem) {
    setConfirm({
      title: '删除校本题目？',
      message: `「${item.title || item.stem.slice(0, 32)}」将从校本题库移除，无法撤销。已生成的试卷不受影响。`,
      danger: true,
      onConfirm: async () => {
        if (opBusy) return
        setActiveOp('deleting')
        try {
          await api.deletePrivateBankItem(item.id)
          await loadBank()
          toast('已从校本题库移除', 'info')
        } catch (e) {
          setBankError(e instanceof Error ? e.message : '删除失败')
        } finally {
          setActiveOp('idle')
        }
      },
    })
  }

  async function handleGenerate() {
    if (opBusy) return
    const reqNode = catalog.find((c) => c.id === nodeId)
    if (!reqNode) {
      toast('请先选择目标知识点', 'error')
      return
    }
    if (bgText.trim().length < 4) {
      toast('请输入至少 4 个字的最新科技热点或模考情境素材', 'error')
      return
    }
    genAbort.current?.abort()
    const controller = new AbortController()
    genAbort.current = controller
    const seq = ++genSeq.current
    const reqType = innType
    setActiveOp('generating')
    setPreviewSnap(null)
    try {
      const res = await api.aiInnovateQuestion(
        {
          node_id: reqNode.id,
          background_material: bgText.trim(),
          innovation_type: reqType,
          save_to_bank: false,
          auto_save_on_fallback: false,
        },
        controller.signal,
      )
      if (seq !== genSeq.current || controller.signal.aborted) return
      if (res.agent_queued && res.agent_job) {
        setPendingInnJob({
          id: res.agent_job.id,
          target_agent_name: res.agent_job.target_agent_name,
          prompt: res.agent_job.prompt,
          reqNode,
          reqType,
        })
        window.dispatchEvent(new CustomEvent('lixi:agent-job-created'))
        toast(`已派发给全局所选 Agent「${res.agent_job.target_agent_name}」合成创新题（任务 #${res.agent_job.id}），回写后将自动显示预览`, 'info')
        return
      }
      const item = res.item as unknown as PaperItem
      setPreviewSnap({
        item,
        targetNodeId: reqNode.id,
        targetNodeCode: reqNode.code,
        targetNodeName: reqNode.name,
        targetStage: stage,
        targetSubject: subject,
        requestedType: reqType,
        verified: Boolean(res.verified),
        needsReview: Boolean(res.needs_teacher_review),
        isFallback: Boolean(res.is_fallback),
        fallbackReason: res.fallback_reason || '',
        verifyError: res.verify_error || '',
        nodeMatched: Boolean(res.node_matched),
        typeMatched: Boolean(res.type_matched),
        sourceNodeCode: res.source_node_code || '',
        savedId: null,
      })
      toast(
        res.is_fallback
          ? '已生成本地参考题预览，请核对考点、答案和解析后再确认入库'
          : res.verified
            ? '已生成通过验算的创新题预览，核对后可存入校本题库'
            : '已生成在线预览（未全部自动验算），请核对答案与解析后再决定是否存入',
        'info',
      )
    } catch (e) {
      if (seq !== genSeq.current) return
      setPreviewSnap(null)
      if ((e as Error).name === 'AbortError') {
        toast('已取消预览（如在线模型请求已发出，本次调用仍计入额度，不会写入题库）', 'info')
      } else {
        toast(e instanceof Error ? e.message : '生成失败', 'error')
      }
    } finally {
      if (genAbort.current === controller) genAbort.current = null
      if (seq === genSeq.current) setActiveOp((cur) => (cur === 'generating' ? 'idle' : cur))
    }
  }

  function handleCancelGenerate() {
    if (!isGenerating) return
    invalidateGeneration()
    toast('已取消预览（如在线模型请求已发出，本次调用仍计入额度，不会写入题库）', 'info')
  }

  function resolveEffectiveNode(snap: NonNullable<typeof previewSnap>) {
    if (snap.nodeMatched) {
      return { id: snap.targetNodeId, code: snap.targetNodeCode, name: snap.targetNodeName, exact: true }
    }
    const sourceNode = snap.sourceNodeCode ? catalog.find((c) => c.code === snap.sourceNodeCode) : undefined
    if (sourceNode) {
      return { id: sourceNode.id, code: sourceNode.code, name: sourceNode.name, exact: false }
    }
    return null
  }

  async function handleConfirmSavePreview() {
    if (!previewSnap || previewSnap.savedId != null || opBusy) return
    const snap = previewSnap
    const resolvedNode = resolveEffectiveNode(snap)
    if (!resolvedNode) {
      toast('当前替补题来源考点不在本学段目录中，请勿误存到无关考点', 'error')
      return
    }
    const { item } = snap
    setActiveOp('saving')
    try {
      const saved = await api.saveToPrivateBank({
        stage: snap.targetStage,
        subject: snap.targetSubject,
        node_id: resolvedNode.id,
        title: item.context_carrier || item.innovation_label || resolvedNode.name || '创新题',
        stem: item.stem,
        kind: item.kind || 'manual',
        question_kind: item.question_kind || 'essay_multi_part',
        points: item.points || 12,
        choices: item.choices || [],
        key: item.key ?? '',
        solution: item.solution || '',
        rubric: item.rubric || [],
        sub_questions: item.sub_questions || [],
        figure_svg: item.figure_svg || undefined,
        figure_caption: item.figure_caption || undefined,
        is_innovation: true,
        innovation_type: item.innovation_type || snap.requestedType,
        innovation_label: item.innovation_label || '创新题',
        context_carrier: item.context_carrier || '',
        scaffolding_hints: item.scaffolding_hints || [],
        shared_in_tenant: true,
      })
      setPreviewSnap((prev) => (prev === snap ? { ...prev, savedId: Number(saved.id) } : prev))
      setOffset(0)
      setBankRev((r) => r + 1)
      toast(`已确认存入校本题库（归类考点：${resolvedNode.code} · ${resolvedNode.name}）`, 'success')
    } catch (e) {
      toast(e instanceof Error ? e.message : '保存失败', 'error')
    } finally {
      setActiveOp('idle')
    }
  }

  async function handleInsert(item: PaperItem) {
    if (!onInsertItem || opBusy) return
    setActiveOp('inserting')
    try {
      await onInsertItem(item)
      toast('已插入当前试卷末尾并重算总分', 'success')
      onClose()
    } catch (e) {
      toast(e instanceof Error ? e.message : '插入失败', 'error')
    } finally {
      setActiveOp('idle')
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="创新题与校本题库"
      subtitle="粘贴科技新闻/模考情境一键生成原创创新题，或从校本题库直接插题入卷"
      width="max-w-3xl"
    >
      <div className="space-y-4">
        <SegmentedControl
          label="模式切换"
          value={tab}
          disabled={isSaving || isInserting}
          change={setTab}
          options={[
            { value: 'innovate', label: 'AI 热点创新题合成' },
            { value: 'bank', label: '校本题库' },
          ]}
        />

        {tab === 'innovate' && (
          <div className="space-y-3">
            <div className="grid sm:grid-cols-2 gap-3">
              <label className="text-xs text-slate-600 font-medium">
                目标知识点
                <Select
                  className="mt-1 w-full"
                  disabled={isSaving || isInserting}
                  value={nodeId}
                  onChange={(e) => {
                    setNodeId(+e.target.value)
                    invalidateGeneration()
                  }}
                >
                  {catalog.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.code} · {c.name}
                    </option>
                  ))}
                </Select>
              </label>
              <label className="text-xs text-slate-600 font-medium">
                创新题形态
                <Select
                  className="mt-1 w-full"
                  disabled={isSaving || isInserting}
                  value={innType}
                  onChange={(e) => {
                    setInnType(e.target.value as typeof innType)
                    invalidateGeneration()
                  }}
                >
                  {INN_OPTIONS.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </Select>
              </label>
            </div>

            <label className="block text-xs text-slate-600 font-medium">
              粘贴科技热点 / 模考背景素材
              <Textarea
                rows={3}
                className="mt-1 w-full"
                disabled={isSaving || isInserting}
                placeholder="例如：2025年国产新能源汽车采用单踏板再生制动技术，车重 1800 kg，从 30 m/s 减速回收电能…"
                value={bgText}
                onChange={(e) => {
                  setBgText(e.target.value)
                  if (isGenerating || previewSnap) invalidateGeneration()
                }}
              />
            </label>

            <div className="flex flex-wrap items-center gap-2">
              <Button variant="ai" loading={isGenerating} disabled={opBusy && !isGenerating} onClick={handleGenerate}>
                <Sparkles className="w-4 h-4" />
                {isGenerating ? '正在合成预览…' : '生成创新题预览'}
              </Button>
              {isGenerating && (
                <Button variant="glass" size="sm" type="button" onClick={handleCancelGenerate}>
                  取消合成
                </Button>
              )}
              <span className="text-xs text-slate-500">
                {isGenerating
                  ? '正在生成预览（在线模型约需 5–15 秒）；取消后不会写入题库'
                  : isSaving
                    ? '正在存入校本题库，请稍候…'
                    : isInserting
                      ? '正在插题入卷并重算总分…'
                      : '先预览核对考点、答案、配图与解析，再决定是否存入校本题库'}
              </span>
            </div>

            {pendingInnJob && (
              <div role="status" className="rounded-xl border border-teal-200 bg-teal-50/85 p-3.5 flex flex-wrap items-center justify-between gap-2 text-xs text-teal-950">
                <div className="flex items-center gap-2">
                  <Bot className="w-4 h-4 text-teal-700 shrink-0" />
                  <span>
                    已派发创新题合成任务 #{pendingInnJob.id} 给「{pendingInnJob.target_agent_name}」（免 API Key），Agent 提交后此处将自动加载预览。
                  </span>
                </div>
                <div className="flex items-center gap-1.5">
                  <Button
                    variant="glass"
                    size="sm"
                    type="button"
                    onClick={() => {
                      void navigator.clipboard?.writeText(pendingInnJob.prompt).then(() => {
                        setCopiedInnPrompt(true)
                        window.setTimeout(() => setCopiedInnPrompt(false), 1600)
                      })
                    }}
                  >
                    {copiedInnPrompt ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                    {copiedInnPrompt ? '已复制指令' : '复制任务指令'}
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    type="button"
                    onClick={async () => {
                      await api.cancelAgentJob(pendingInnJob.id).catch(() => {})
                      setPendingInnJob(null)
                    }}
                  >
                    取消
                  </Button>
                </div>
              </div>
            )}

            {previewSnap && (() => {
              const { item: preview } = previewSnap
              const resolvedNode = resolveEffectiveNode(previewSnap)
              return (
              <div className="rounded-xl border border-teal-200 bg-teal-50/40 p-4 space-y-2.5">
                <div className="rounded-lg border border-sky-200 bg-sky-50 px-3 py-2 text-xs text-sky-900 flex flex-wrap items-center justify-between gap-2">
                  <div className="space-y-0.5">
                    <div>
                      {previewSnap.isFallback ? (
                        <>
                          {previewSnap.fallbackReason === 'llm_verify_failed'
                            ? `在线模型验算未通过（${previewSnap.verifyError || '算式与答案不一致'}），已回落本地参考题。`
                            : previewSnap.fallbackReason === 'llm_incomplete'
                              ? '在线模型返回不完整（缺答案或解析），已回落本地参考题。'
                              : previewSnap.fallbackReason === 'llm_error'
                                ? '在线模型暂不可用，已回落本地参考题。'
                                : '未配置在线模型，已从本地创新题库选取参考母题。'}
                        </>
                      ) : previewSnap.verified ? (
                        '算式验算通过。请核对题意、建模与答案，派发前需教师核准。'
                      ) : (
                        '在线生成结果未经程序自动验算，请核对答案与解析后再决定是否存入。'
                      )}
                    </div>
                    <div className="text-[11px] text-sky-800">
                      请求考点：{previewSnap.targetNodeCode} · {previewSnap.targetNodeName}
                      {!previewSnap.nodeMatched && (
                        <> · <b className="text-rose-700">未命中目标考点（实际来源：{previewSnap.sourceNodeCode || '跨考点参考'}）</b></>
                      )}
                      {!previewSnap.typeMatched && <> · <span>形态已回落为「{preview.innovation_label}」</span></>}
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    {previewSnap.savedId != null ? (
                      <span className="text-xs font-semibold text-emerald-700">已存入校本题库</span>
                    ) : resolvedNode ? (
                      <Button size="sm" variant="primary" loading={isSaving} disabled={opBusy && !isSaving} onClick={handleConfirmSavePreview}>
                        {isSaving
                          ? '正在存入题库…'
                          : resolvedNode.exact
                            ? '确认存入校本题库'
                            : `按来源考点 (${resolvedNode.code}) 存入`}
                      </Button>
                    ) : (
                      <span className="text-[11px] text-rose-700 font-medium">跨学段来源，禁止误存</span>
                    )}
                  </div>
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-teal-700 text-white">
                      {preview.innovation_label || '高考创新题'}
                    </span>
                    <span className="text-xs font-medium text-slate-700">{preview.context_carrier}</span>
                    <span className="text-xs text-slate-500">{preview.points} 分</span>
                  </div>
                  {canInsert && onInsertItem && resolvedNode && previewSnap.nodeMatched && (
                    <Button
                      size="sm"
                      variant="primary"
                      loading={isInserting}
                      disabled={opBusy && !isInserting}
                      onClick={() => handleInsert({ ...preview, node: resolvedNode.id, code: resolvedNode.code, name: resolvedNode.name })}
                    >
                      {!isInserting && <Plus className="w-3.5 h-3.5" />}
                      {isInserting ? '正在插题…' : '插入当前试卷'}
                    </Button>
                  )}
                </div>
                <div className="text-sm text-slate-900 leading-relaxed">
                  <MathText text={preview.stem} />
                </div>
                {preview.figure_svg && (
                  <VectorFigure svg={preview.figure_svg} caption={preview.figure_caption} badge="配套示意图" />
                )}
                {preview.sub_questions && preview.sub_questions.length > 0 && (
                  <div className="space-y-1 pl-2 text-xs text-slate-700">
                    {preview.sub_questions.map((sq, i) => (
                      <div key={i}>
                        <b>{sq.label}</b> <MathText text={sq.prompt} /> （{sq.points} 分）
                        {sq.answer && (
                          <div className="text-teal-800 pl-4">
                            参考答案：<MathText text={sq.answer} />
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
                {(!preview.sub_questions || preview.sub_questions.length === 0) && preview.key && (
                  <div className="text-xs text-teal-800 bg-white/70 rounded-lg px-2.5 py-1.5 border border-teal-100">
                    <b>参考答案：</b>
                    <MathText text={preview.key} />
                  </div>
                )}
                {preview.solution && (
                  <div className="text-xs text-slate-700 bg-white/70 rounded-lg px-2.5 py-2 border border-slate-200 leading-relaxed">
                    <b>解析：</b>
                    <MathText text={preview.solution} />
                  </div>
                )}
                {preview.scaffolding_hints && preview.scaffolding_hints.length > 0 && (
                  <div className="text-xs text-teal-900 bg-white/80 border border-teal-100 rounded-lg p-2.5 space-y-1">
                    <div className="font-semibold">配套 3 阶苏格拉底破题引导：</div>
                    {preview.scaffolding_hints.map((h, i) => (
                      <div key={i}>• {h}</div>
                    ))}
                  </div>
                )}
              </div>
              )
            })()}
          </div>
        )}

        {tab === 'bank' && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <Input
                className="flex-1 min-w-[180px]"
                placeholder="搜索校本题干、知识点或情境标签…"
                value={bankQuery} maxLength={120} aria-label="搜索校本题库"
                onChange={(e) => { setOffset(0); setBankQuery(e.target.value) }}
              />
              <Button
                size="sm"
                variant={onlyInn ? 'primary' : 'secondary'}
                onClick={() => { setOffset(0); setOnlyInn((v) => !v) }}
              >
                {onlyInn ? '仅看创新题 ✓' : '筛选创新题'}
              </Button>
              <Button size="sm" variant="secondary" onClick={loadBank}>
                刷新
              </Button>
            </div>

            {bankError && <p role="alert" className="text-sm text-rose-700">{bankError}</p>}
            {!bankLoading && total > 120 && (
              <div className="flex items-center justify-between gap-2 text-xs">
                <Button size="sm" disabled={!offset} onClick={() => setOffset(offset - 120)}>上一页</Button>
                {offset + 1}–{offset + bankItems.length} / {total}
                <Button size="sm" disabled={offset + 120 >= total} onClick={() => setOffset(offset + 120)}>下一页</Button>
              </div>
            )}
            {bankLoading ? (
              <Skeleton rows={4} />
            ) : bankError && !bankItems.length ? null : bankItems.length === 0 ? (
              <EmptyState
                title="校本题库暂无收录题目"
                description="可在「拍卷与复核」点击任意好题的「收入校本题库」，或切换到「AI 热点创新题合成」 合成原创创新题。"
              />
            ) : (
              <div className="space-y-2.5 max-h-[420px] overflow-y-auto pr-1">
                {bankItems.map((it) => (
                  <div key={it.id} className="rounded-xl border border-slate-200 bg-white p-3.5 space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        <BookmarkPlus className="w-3.5 h-3.5 text-teal-700" />
                        <span className="text-xs font-semibold text-slate-800">{it.title || it.node_name}</span>
                        {it.is_innovation && (
                          <span className="text-[11px] font-semibold px-1.5 py-0.5 rounded-full bg-indigo-50 text-indigo-700 border border-indigo-200">
                            {it.innovation_label || '创新题'}
                          </span>
                        )}
                        <span className="text-[11px] text-slate-500">{it.points} 分</span>
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        {canInsert && onInsertItem && (
                          <Button
                            size="sm"
                            variant="primary"
                            disabled={opBusy || !it.node_id}
                            title={!it.node_id ? '请先编辑并指定考点' : undefined}
                            onClick={() =>
                              handleInsert({
                                node: it.node_id!,
                                unit: '',
                                code: it.node_code,
                                name: it.node_name || it.title,
                                stem: it.stem,
                                points: it.points,
                                kind: (it.kind === 'choice' && (!it.choices.length || !it.key)) || it.kind === 'open_constraint' ? 'manual' : it.kind as PaperItem['kind'],
                                question_kind: it.question_kind,
                                choices: it.choices || [],
                                key: it.key,
                                solution: it.solution,
                                rubric: it.rubric,
                                sub_questions: it.sub_questions,
                                figure_svg: it.figure_svg || undefined,
                                figure_caption: it.figure_caption || undefined,
                                is_innovation: it.is_innovation,
                                innovation_type: it.innovation_type || undefined,
                                innovation_label: it.innovation_label || undefined,
                                context_carrier: it.context_carrier || undefined,
                                scaffolding_hints: it.scaffolding_hints,
                                verified: false,
                              })
                            }
                          >
                            <Plus className="w-3.5 h-3.5" />
                            插题入卷
                          </Button>
                        )}
                        {it.can_manage && (
                          <>
                            <Button size="sm" variant="glass" disabled={opBusy} onClick={() => setEditing(it)}>
                              <Pencil className="size-3.5" /> 编辑
                            </Button>
                            <Button size="sm" variant="ghost" aria-label="删除题库条目" disabled={opBusy} onClick={() => askDelete(it)}>
                              <Trash2 className="size-3.5 text-rose-600" />
                            </Button>
                          </>
                        )}
                      </div>
                    </div>
                    <div className="text-xs text-slate-700 line-clamp-3">
                      <MathText text={it.stem} />
                    </div>
                    <div className="text-xs text-slate-500">{it.node_code} {it.node_name || '请先补充考点'}</div>
                    <div className="text-xs leading-6">
                      <details>
                        <summary className="cursor-pointer text-indigo-800">查看答案与解析</summary>
                        {it.sub_questions?.map((q, i) => <p key={i}><MathText text={q.label + ' ' + q.prompt + ' · ' + (q.answer || '')} /></p>)}
                        {it.choices.map((v, i) => <p key={i}><MathText text={String.fromCharCode(65+i) + '. ' + v} /></p>)}
                        <MathText text={[it.key, it.solution].filter(Boolean).join(' · ') || '暂无补充解析'} />
                      </details>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
      <ConfirmDialog state={confirm} onClose={() => setConfirm(null)} />
      {editing && <BankEditor item={editing} catalog={catalog} close={() => setEditing(null)} saved={() => void loadBank()} />}
    </Modal>
  )
}
