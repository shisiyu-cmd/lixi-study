import { useLayoutEffect, useRef } from 'react'
import { createPortal } from 'react-dom'
import { X } from 'lucide-react'
import type { Props } from '../ExamPaperPreview'
import type { PaperItem, ReplaceMode } from '../../features/exam-studio/models'
import { TierBadge } from '../ui'
import { ReplacementActions } from './ReplacementActions'

export type Target = { idx: number; el: HTMLDivElement; pinned: boolean }

export function QuestionTools({
  target,
  close,
  pin,
  bookLabelOf,
  paper,
  busy,
  agentMode,
  preferredAgentName,
  onRequestAgentVariant,
  onReplace,
  onOpenCandidates,
  onPoints,
  onMove,
  onDelete,
}: Props & {
  target: Target
  pin: () => void
  close: () => void
  bookLabelOf: (item: PaperItem) => string
  onOpenCandidates?: (idx: number, mode: ReplaceMode, tier?: string) => void
}) {
  const ref = useRef<HTMLDivElement>(null)
  const { idx, el } = target
  const item = paper.items[idx]
  useLayoutEffect(() => {
    const bar = ref.current
    if (!bar) return
    const place = () => {
      const rect = el.getBoundingClientRect()
      const area = el.closest('.stage-desk')?.getBoundingClientRect()
      if (
        !el.isConnected ||
        !rect.width ||
        rect.bottom < Math.max(0, area?.top || 0) ||
        rect.top > Math.min(innerHeight, area?.bottom || innerHeight)
      ) {
        close()
        return
      }
      const above = rect.top - bar.offsetHeight + 1
      const below = Math.min(innerHeight - bar.offsetHeight - 8, rect.bottom - 1)
      bar.style.top = Math.max(6, above > 55 ? above : below) + 'px'
      bar.style.left =
        Math.max(8, Math.min(rect.right - bar.offsetWidth, innerWidth - bar.offsetWidth - 8)) + 'px'
    }
    const outside = (e: PointerEvent) => {
      if (!bar.contains(e.target as Node) && !el.contains(e.target as Node)) {
        bar.querySelector<HTMLInputElement>('input:focus')?.blur()
        close()
      }
    }
    const dismiss = (e: KeyboardEvent) => {
      if (e.key === 'Escape') close()
    }
    place()
    const observer = new ResizeObserver(place)
    observer.observe(el)
    observer.observe(bar)
    window.addEventListener('resize', place)
    window.addEventListener('scroll', place, true)
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', dismiss)
    return () => {
      observer.disconnect()
      window.removeEventListener('resize', place)
      window.removeEventListener('scroll', place, true)
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('keydown', dismiss)
    }
  }, [el, close])
  if (!item) return null
  return createPortal(
    <div
      ref={ref}
      className="stage-tools no-print"
      onPointerDown={pin}
      onFocus={pin}
      role="group"
      aria-label={'编辑第 ' + (idx + 1) + ' 题'}
    >
      <button type="button" className="stage-tools-close" aria-label="关闭编题工具" onClick={close}>
        <X size={16} />
      </button>
      <div className="pr-5 flex flex-wrap items-center gap-1.5 text-[11px] text-slate-600">
        <span className="rounded-full bg-teal-50 border border-teal-200/80 px-2 py-0.5 text-teal-800 font-medium">
          {bookLabelOf(item)}
        </span>
        <span className="rounded-full bg-slate-100 border border-slate-200/80 px-2 py-0.5 text-slate-700">
          {item.code ? `${item.code} · ` : ''}
          {item.name}
        </span>
        <TierBadge tier={item.tier || 'basic'} />
      </div>
      <div className="flex flex-wrap items-center justify-start gap-1.5">
        <ReplacementActions
          compact
          item={item}
          index={idx}
          busy={busy}
          agentMode={agentMode}
          preferredAgentName={preferredAgentName}
          onRequestAgentVariant={
            onRequestAgentVariant
              ? (i) => {
                  close()
                  onRequestAgentVariant(i)
                }
              : undefined
          }
          onReplace={onReplace}
          onOpenCandidates={
            onOpenCandidates
              ? (i, m, t) => {
                  close()
                  onOpenCandidates(i, m, t)
                }
              : undefined
          }
        />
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
          onKeyDown={(e) => {
            if (e.key === 'Enter') e.currentTarget.blur()
          }}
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
          onClick={() => onReplace?.(idx, 'same_node', item.tier === 'hard' ? 'medium' : 'hard')}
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
    </div>,
    document.body,
  )
}
