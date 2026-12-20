import { useState, useRef, createContext, useContext, useEffect, useCallback, type ReactNode } from 'react'
import { CircleCheck, Info, TriangleAlert, Inbox, X } from 'lucide-react'
import { Button, Pressable } from './Button'
import { Modal } from './Modal'
type Tone = 'success' | 'error' | 'info'
type Toast = { id: number; message: string; tone: Tone }
const Context = createContext<(message: string, tone?: Tone) => void>(() => {})
export const useToast = () => useContext(Context)
function Notification({ item, remove }: { item: Toast; remove: (id: number) => void }) {
  const { tone, message, id } = item
  const Icon = tone === 'success' ? CircleCheck : tone === 'error' ? TriangleAlert : Info
  const [closing, close] = useState(false)
  useEffect(() => {
    if (!closing) return
    const timer = window.setTimeout(
      () => remove(id),
      window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 240,
    )
    return () => window.clearTimeout(timer)
  }, [closing, remove, id])
  const [paused, hold] = useState(false)
  useEffect(() => {
    if (paused) return
    const timer = window.setTimeout(() => close(true), tone === 'error' ? 8000 : 4500)
    return () => window.clearTimeout(timer)
  }, [paused, id, tone, remove])
  return (
    <div className="ui-toast" data-out={closing}>
      <div>
        <div
          role={tone === 'error' ? 'alert' : 'status'}
          onMouseEnter={() => hold(true)}
          onMouseLeave={() => hold(false)}
          onFocus={() => hold(true)}
          onBlur={() => hold(false)}
          className="ui-glass-bar pointer-events-auto flex gap-3 items-start rounded-xl border border-slate-200 p-4 text-sm text-slate-800"
        >
          <Icon size={18} className={'shrink-0 ' + (tone === 'error' ? 'text-rose-700' : 'text-teal-700')} />
          <span className="flex-1 [overflow-wrap:anywhere]">{message}</span>
          <Pressable type="button" aria-label="关闭提示" onClick={() => close(true)}>
            <X size={16} />
          </Pressable>
        </div>
      </div>
    </div>
  )
}
export function ToastProvider({ children }: { children: ReactNode }) {
  const counter = useRef(0)
  const [items, update] = useState<Toast[]>([])
  const add = useCallback((message: string, tone: Tone = 'info') => {
    if (!message.trim()) return
    const item = { id: ++counter.current, message, tone }
    update((prev) => [...prev.filter((v) => v.message !== message).slice(-2), item])
  }, [])
  const remove = useCallback((id: number) => update((v) => v.filter((t) => t.id !== id)), [])
  return (
    <Context.Provider value={add}>
      {children}
      <aside
        aria-label="操作通知"
        className="no-print pointer-events-none fixed z-[90] top-[max(16px,env(safe-area-inset-top))] right-4 w-[min(360px,calc(100vw-32px))] grid"
      >
        {items.map((item) => (
          <Notification key={item.id} item={item} remove={remove} />
        ))}
      </aside>
    </Context.Provider>
  )
}
export function Notice({ message, tone = 'info' }: { message?: string | null; tone?: Tone }) {
  const send = useToast()
  useEffect(() => {
    if (message) send(message, tone)
  }, [message, tone, send])
  return null
}
export function Skeleton({
  variant = 'text',
  rows = 3,
  label = '正在加载',
}: {
  variant?: 'text' | 'metrics' | 'table'
  rows?: number
  label?: string
}) {
  return (
    <div
      role="status"
      data-skeleton={variant}
      aria-label={label}
      className="grid gap-3 py-3 min-w-0 motion-safe:animate-pulse"
    >
      {Array.from({ length: rows }, (_, i) => (
        <span
          key={i}
          className={
            'block h-4 rounded-md bg-slate-200/80 ' +
            (i === 0 ? 'w-2/5' : i === rows - 1 ? 'w-3/4' : 'w-full')
          }
        />
      ))}
    </div>
  )
}
export function EmptyState({
  title,
  description,
  action,
}: {
  title: string
  description?: string
  action?: ReactNode
}) {
  return (
    <div className="flex flex-col items-center justify-center text-center gap-2 px-3 py-7">
      <span className="p-3 rounded-2xl bg-slate-100 text-slate-600">
        <Inbox size={24} />
      </span>
      <strong className="text-sm text-slate-700">{title}</strong>
      {description && <p className="text-xs text-slate-500 max-w-sm leading-5">{description}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  )
}
export type ConfirmState = { title: string; message: string; onConfirm: () => void; danger?: boolean } | null
export function ConfirmDialog({ state, onClose }: { state: ConfirmState; onClose: () => void }) {
  if (!state) return null
  return (
    <Modal open title={state.title} onClose={onClose} width="max-w-md">
      <p className="text-sm leading-6 text-slate-600">{state.message}</p>
      <div className="mt-5 flex justify-end gap-2">
        <Button type="button" onClick={onClose}>
          取消
        </Button>
        <Button
          type="button"
          variant={state.danger ? 'danger' : 'primary'}
          onClick={() => {
            onClose()
            state.onConfirm()
          }}
        >
          确认继续
        </Button>
      </div>
    </Modal>
  )
}

export function LoadIssue({
  message,
  partial = false,
  retry,
}: {
  message: string
  partial?: boolean
  retry?: () => void
}) {
  const permission = /无权|权限|未授权|403|授权已撤销/.test(message)
  return (
    <div
      role="alert"
      className={
        'flex flex-wrap justify-between gap-3 rounded-xl p-4 ' +
        (permission || partial ? 'bg-sky-50 text-sky-900' : 'bg-rose-50 text-rose-900')
      }
    >
      <div className="flex gap-2 items-start">
        <TriangleAlert size={17} className="shrink-0 mt-0.5" />
        <div className="space-y-1">
          <strong>
            {permission ? '请检查教学空间和学科授权' : partial ? '部分资料未能加载' : '加载失败'}
          </strong>
          <p>{message}</p>
        </div>
      </div>
      {retry && (
        <Button type="button" onClick={retry} variant="glass" size="sm">
          重新加载
        </Button>
      )}
    </div>
  )
}
