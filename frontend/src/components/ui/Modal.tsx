import { Button } from './Button'
import { createPortal } from 'react-dom'
import { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'

interface ModalProps {
  open: boolean
  title: string
  subtitle?: string
  description?: string
  onClose: () => void
  children: React.ReactNode
  maxWidth?: string
  width?: string
}

export function Modal({
  open,
  title,
  subtitle,
  description,
  onClose,
  children,
  maxWidth,
  width,
}: ModalProps) {
  const mw = width || maxWidth || 'max-w-xl'
  const sub = subtitle || description
  const ref = useRef<HTMLDialogElement>(null)
  const [visible, setVisible] = useState(open)
  const [leaving, leave] = useState(false)
  const dismiss = () => leave(true)
  useEffect(() => {
    if (open) setVisible(true)
  }, [open])
  useEffect(() => {
    const dialog = ref.current
    if (!visible || !dialog) return
    dialog.showModal()
    return () => dialog.close()
  }, [visible])
  const latest = useRef(onClose)
  useEffect(() => {
    latest.current = onClose
  }, [onClose])
  useEffect(() => {
    if (!visible || (open && !leaving)) return
    const timer = setTimeout(
      () => {
        setVisible(false)
        leave(false)
        if (open) latest.current()
      },
      window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 220,
    )
    return () => clearTimeout(timer)
  }, [open, visible, leaving])
  if (!visible) return null
  return createPortal(
    <dialog
      ref={ref}
      data-out={!open || leaving}
      aria-label={title}
      onCancel={(e) => {
        e.preventDefault()
        dismiss()
      }}
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) dismiss()
      }}
      className={
        'ui-dialog m-auto w-[calc(100vw-2rem)] max-h-[90dvh] overflow-hidden rounded-xl bg-white shadow-2xl backdrop:bg-slate-900/45 ' +
        mw
      }
    >
      <section className="max-h-[90dvh] flex flex-col text-slate-900">
        <div className="flex justify-between items-start gap-3 border-b border-slate-100 p-4 sm:px-5">
          <div>
            <h3 className="text-base font-semibold">{title}</h3>
            {sub && <p className="text-xs text-slate-500 mt-1">{sub}</p>}
          </div>
          <Button variant="ghost" size="sm" type="button" onClick={dismiss} aria-label="关闭弹窗">
            <X size={16} />
          </Button>
        </div>
        <div className="overflow-y-auto overscroll-contain p-4 sm:p-5">{children}</div>
      </section>
    </dialog>,
    document.body,
  )
}
export function TierBadge({ tier }: { tier?: string }) {
  if (!tier) return null
  const map: Record<string, { label: string; cls: string }> = {
    basic: { label: '基础', cls: 'bg-slate-100 text-slate-700 border-slate-200' },
    medium: { label: '中档', cls: 'bg-sky-50 text-sky-800 border-sky-200' },
    hard: { label: '压轴', cls: 'bg-rose-50 text-rose-700 border-rose-200' },
  }
  const m = map[tier] || map.basic
  return (
    <span
      className={`inline-flex items-center whitespace-nowrap shrink-0 text-[11px] font-semibold px-2 py-0.5 rounded-md border ${m.cls}`}
    >
      {m.label}
    </span>
  )
}
