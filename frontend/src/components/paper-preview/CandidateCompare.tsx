import { Check, ChevronDown, ChevronUp, Loader2, RefreshCw, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import type { CandidateCard, CandidatePreviewResponse, ReplaceMode } from '../../features/exam-studio/models'
import { VectorFigure } from '../FigureBox'
import { MathText } from '../MathText'
import { Button, TierBadge } from '../ui'

export type CandidatePreviewRequest = {
  index: number
  mode: ReplaceMode
  tier?: string
  allow_seen?: boolean
  allow_cross_tier?: boolean
}

type Props = {
  open: boolean
  loading: boolean
  applying: boolean
  error: string
  data: CandidatePreviewResponse | null
  slotIndex: number
  mode: ReplaceMode
  onClose: () => void
  onReload: (opts: { mode?: ReplaceMode; allow_seen?: boolean; allow_cross_tier?: boolean; include_open_bank?: boolean }) => void
  onApply: (candidate: CandidateCard) => Promise<void> | void
}

export function CandidateCompare({
  open,
  loading,
  applying,
  error,
  data,
  slotIndex,
  mode,
  onClose,
  onReload,
  onApply,
}: Props) {
  const [selectedId, setSelectedId] = useState<string>('')
  const [expanded, setExpanded] = useState<Record<string, boolean>>({})

  useEffect(() => {
    if (!open) return
    setSelectedId(data?.candidates?.[0]?.candidate_id || '')
    setExpanded({})
  }, [open, data])

  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !applying) onClose()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [open, applying, onClose])

  if (!open) return null

  const selectedCard = data?.candidates?.find((c) => c.candidate_id === selectedId) || data?.candidates?.[0] || null

  const body = (
    <div className="space-y-3" role="region" aria-label={`第 ${slotIndex + 1} 题候选比较`}>
      <div className="flex items-start justify-between gap-2 border-b border-slate-100 pb-2.5">
        <div className="min-w-0">
          <div className="text-sm font-bold text-slate-900">第 {slotIndex + 1} 题 · 候选比较</div>
          {data?.current && (
            <div className="text-[11px] text-slate-500 mt-0.5 leading-snug">
              当前：{data.current.code} {data.current.name} · {data.current.focus} · {data.current.points}分
              {data.current.tier_mismatch_note && (
                <span className="ml-1.5 text-amber-800 font-medium">
                  （{data.current.tier_mismatch_note}）
                </span>
              )}
            </div>
          )}
        </div>
        <button
          type="button"
          className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          aria-label="关闭候选比较"
          disabled={applying}
          onClick={onClose}
        >
          <X size={16} />
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-1.5">
        <Button
          type="button"
          size="sm"
          variant={mode === 'same_node' ? 'primary' : 'glass'}
          disabled={loading || applying}
          onClick={() => onReload({ mode: 'same_node', allow_seen: false, allow_cross_tier: false })}
        >
          同考点不同问法
        </Button>
        <Button
          type="button"
          size="sm"
          variant={mode === 'same_module' ? 'primary' : 'glass'}
          disabled={loading || applying}
          onClick={() => onReload({ mode: 'same_module', allow_seen: false, allow_cross_tier: false })}
        >
          同模块其他考点
        </Button>
        <Button
          type="button"
          size="sm"
          variant={data?.include_open_bank ? 'primary' : 'glass'}
          disabled={loading || applying}
          title={
            data?.open_bank_status && !data.open_bank_status.available
              ? data.open_bank_status.message || '当前环境未安装外部题包'
              : '切换是否在候选中联动检索 10.7 万本地题包的同考点带解析题'
          }
          onClick={() => onReload({ mode: 'same_node', include_open_bank: !data?.include_open_bank })}
        >
          联动本地题包
          {data?.open_bank_status && !data.open_bank_status.available
            ? data.open_bank_status.status === 'corrupt'
              ? '（损坏）'
              : data.open_bank_status.status === 'empty'
                ? '（空）'
                : '（未安装）'
            : typeof data?.open_bank_available_count === 'number'
              ? `（${data.open_bank_available_count}）`
              : ''}
        </Button>
        <Button
          type="button"
          size="sm"
          variant="ghost"
          disabled={loading || applying}
          title="重新获取候选"
          onClick={() => onReload({ mode, include_open_bank: data?.include_open_bank })}
        >
          <RefreshCw size={12} className={loading ? 'animate-spin' : ''} />
          换一批
        </Button>
      </div>

      {!loading && !error && data?.include_open_bank && data.open_bank_status?.status === 'partial' && (
        <p role="status" className="rounded-xl bg-amber-50 px-3 py-2 text-xs text-amber-900">
          部分题包不可用。{data.open_bank_available_count ? '已检索可用题包和内置题库。' : '此考点未命中可用外部题，当前仅检索内置题库。'}
        </p>
      )}

      {loading && (
        <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600">
          <Loader2 size={14} className="animate-spin text-teal-700" />
          正在筛选不重复的同题型候选…
        </div>
      )}

      {!loading && error && (
        <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50/80 p-3 text-xs text-rose-800 space-y-2">
          <p>{error}</p>
          <Button type="button" size="sm" variant="glass" onClick={() => onReload({ mode })}>
            重新获取候选
          </Button>
        </div>
      )}

      {!loading && !error && data && data.candidates.length === 0 && (
        <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-3.5 text-xs text-amber-950 space-y-2.5">
          <p className="leading-relaxed font-medium">
            {data.message || '当前考点暂无更多符合条件的候选，原题已保留。'}
          </p>
          <div className="flex flex-wrap gap-1.5">
            {data.seen_available_count > 0 && (
              <Button
                type="button"
                size="sm"
                variant="glass"
                onClick={() => onReload({ mode: 'same_node', allow_seen: true })}
              >
                查看之前换过的题（{data.seen_available_count}）
              </Button>
            )}
            {(data.cross_tier_available_count ?? 0) > 0 && (
              <Button
                type="button"
                size="sm"
                variant="glass"
                onClick={() => onReload({ mode: 'same_node', allow_cross_tier: true })}
              >
                放宽难度查看（{data.cross_tier_available_count}）
              </Button>
            )}
            {data.include_open_bank && data.open_bank_status && !data.open_bank_status.available && (
              <Button
                type="button"
                size="sm"
                variant="primary"
                onClick={() => onReload({ mode: 'same_node', include_open_bank: false })}
              >
                改用本地内置题库换题
              </Button>
            )}
            {(data.open_bank_available_count ?? 0) > 0 && !data.include_open_bank && (
              <Button
                type="button"
                size="sm"
                variant="primary"
                onClick={() => onReload({ mode: 'same_node', include_open_bank: true })}
              >
                从 10.7 万本地题包查同考点题（{data.open_bank_available_count}）
              </Button>
            )}
            {mode !== 'same_module' && (
              <Button
                type="button"
                size="sm"
                variant="glass"
                onClick={() => onReload({ mode: 'same_module' })}
              >
                换同模块其他考点
              </Button>
            )}
            <Button type="button" size="sm" variant="ghost" onClick={onClose}>
              保留原题
            </Button>
          </div>
        </div>
      )}

      {!loading && !error && data && data.candidates.length > 0 && (
        <div className="space-y-2.5 lg:max-h-[52vh] lg:overflow-y-auto pr-0.5">
          {data.candidates.map((cand, idx) => {
            const isSel = selectedCard?.candidate_id === cand.candidate_id
            const isExp = Boolean(expanded[cand.candidate_id])
            const item = cand.item
            return (
              <div
                key={cand.candidate_id}
                onClick={() => setSelectedId(cand.candidate_id)}
                className={`rounded-xl border p-3 space-y-2 transition-colors cursor-pointer ${
                  isSel
                    ? 'border-teal-600 bg-teal-50/35 ring-1 ring-teal-600/20'
                    : 'border-slate-200 bg-white hover:border-teal-300'
                }`}
              >
                <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                  <span className="font-mono font-bold text-teal-800">候选 {idx + 1}</span>
                  <TierBadge tier={cand.actual_tier} />
                  {!cand.tier_matched && (
                    <span className="rounded-full bg-amber-50 border border-amber-200 px-1.5 py-0.2 text-amber-800">
                      实际难度不同
                    </span>
                  )}
                  {cand.reused_seen && (
                    <span className="rounded-full bg-slate-100 border border-slate-200 px-1.5 py-0.2 text-slate-600">
                      曾看过
                    </span>
                  )}
                  <span
                    className={`ml-auto ${
                      cand.source_label.includes('待核对')
                        ? 'rounded-full bg-amber-50 border border-amber-200 px-1.5 py-0.2 text-amber-800 font-medium'
                        : 'text-slate-500'
                    }`}
                  >
                    {cand.source_label}
                  </span>
                </div>

                <div className="text-[11px] text-teal-900 bg-teal-50/70 rounded-lg px-2 py-1 leading-snug">
                  {cand.change_summary}
                </div>

                <div className="text-xs text-slate-800 leading-relaxed">
                  <MathText text={item.stem} />
                </div>

                {item.figure_svg && (
                  <div className="rounded-lg border border-slate-200/80 bg-white p-2 max-w-[240px]">
                    <VectorFigure svg={item.figure_svg} caption={item.figure_caption} />
                  </div>
                )}

                {!!item.choices?.length && (
                  <div className="grid grid-cols-1 gap-1 text-[11px] text-slate-700 pl-1">
                    {item.choices.map((ch, ci) => (
                      <div key={ci} className="flex gap-1.5">
                        <span className="font-mono font-semibold text-slate-500">{'ABCD'[ci]}.</span>
                        <MathText text={ch} />
                      </div>
                    ))}
                  </div>
                )}

                {!!item.sub_questions?.length && (
                  <div className="space-y-1 text-[11px] text-slate-700 pl-1 border-l-2 border-slate-200">
                    {item.sub_questions.map((sq, si) => (
                      <div key={si}>
                        <span className="font-semibold">{sq.label || `(${si + 1})`}</span>{' '}
                        <MathText text={sq.prompt} />
                        <span className="text-slate-400">（{sq.points}分）</span>
                      </div>
                    ))}
                  </div>
                )}

                <div className="flex items-center justify-between gap-2 pt-1 border-t border-slate-100">
                  <button
                    type="button"
                    className="inline-flex items-center gap-1 text-[11px] text-slate-600 hover:text-teal-800"
                    onClick={(e) => {
                      e.stopPropagation()
                      setExpanded((prev) => ({ ...prev, [cand.candidate_id]: !prev[cand.candidate_id] }))
                    }}
                  >
                    {isExp ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
                    {isExp ? '收起解析' : '展开答案与解析'}
                  </button>
                  <Button
                    type="button"
                    size="sm"
                    variant="primary"
                    disabled={applying}
                    loading={applying && isSel}
                    onClick={(e) => {
                      e.stopPropagation()
                      setSelectedId(cand.candidate_id)
                      void onApply(cand)
                    }}
                  >
                    <Check size={13} />
                    应用此题
                  </Button>
                </div>

                {isExp && (
                  <div className="rounded-lg bg-slate-50 border border-slate-200/80 p-2.5 text-[11px] text-slate-700 space-y-1">
                    {item.key && (
                      <div>
                        <span className="font-semibold text-slate-900">参考答案：</span>
                        <MathText text={`${item.key}${item.unit ? ' ' + item.unit : ''}`} />
                      </div>
                    )}
                    {item.solution && (
                      <div className="leading-relaxed">
                        <span className="font-semibold text-slate-900">解析：</span>
                        <MathText text={item.solution} />
                      </div>
                    )}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )

  return (
    <>
      {/* Desktop inline inspector card */}
      <div className="hidden lg:block rounded-2xl border border-teal-200 bg-white p-3.5 shadow-xs space-y-3">
        {body}
        <div className="flex justify-end pt-1 border-t border-slate-100">
          <Button type="button" size="sm" variant="ghost" disabled={applying} onClick={onClose}>
            保留原题
          </Button>
        </div>
      </div>

      {/* Mobile full-screen comparison sheet rendered in document.body portal to avoid stacking/backdrop containing blocks */}
      {typeof document !== 'undefined' &&
        createPortal(
          <div
            className="lg:hidden fixed inset-0 z-[90] bg-white flex flex-col"
            role="dialog"
            aria-modal="true"
            aria-label={`第 ${slotIndex + 1} 题候选比较`}
          >
            <div className="flex-1 min-h-0 overflow-y-auto p-4">{body}</div>
            <div className="shrink-0 border-t border-slate-200 bg-white px-4 py-3 flex items-center gap-2.5 shadow-[0_-4px_12px_rgba(15,23,42,0.06)]">
              <Button type="button" variant="secondary" className="flex-1" disabled={applying} onClick={onClose}>
                保留原题
              </Button>
              <Button
                type="button"
                variant="primary"
                className="flex-1"
                disabled={applying || !selectedCard}
                loading={applying}
                onClick={() => {
                  if (selectedCard) void onApply(selectedCard)
                }}
              >
                {selectedCard
                  ? `应用候选 ${(data?.candidates || []).findIndex((c) => c.candidate_id === selectedCard.candidate_id) + 1}`
                  : '应用此题'}
              </Button>
            </div>
          </div>,
          document.body,
        )}
    </>
  )
}
