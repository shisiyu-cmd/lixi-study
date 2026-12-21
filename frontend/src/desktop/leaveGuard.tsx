import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, Loader2, Save } from 'lucide-react'
import { Button, Modal } from '../components/ui'
import { onCloseRequest, sendCloseResult } from './bridge'

export interface DirtySource {
  id: string
  label: string
  isDirty: () => boolean
  isBusy?: () => boolean
  save?: () => Promise<boolean>
  discard?: () => void
}

const sources = new Map<string, DirtySource>()
const changeListeners = new Set<() => void>()

function emitChange() {
  changeListeners.forEach((fn) => fn())
}

export function registerDirtySource(source: DirtySource): () => void {
  sources.set(source.id, source)
  emitChange()
  return () => {
    sources.delete(source.id)
    emitChange()
  }
}

export function notifyDirtyChange(): void {
  emitChange()
}

export function snapshotDirtyState() {
  const dirty: DirtySource[] = []
  const busy: DirtySource[] = []
  sources.forEach((src) => {
    if (src.isBusy?.()) busy.push(src)
    if (src.isDirty()) dirty.push(src)
  })
  return { dirty, busy }
}

export function useLeaveGuardSummary() {
  const [summary, setSummary] = useState(() => {
    const s = snapshotDirtyState()
    return { dirtyCount: s.dirty.length, busyCount: s.busy.length }
  })
  useEffect(() => {
    const sync = () => {
      const s = snapshotDirtyState()
      setSummary((prev) =>
        prev.dirtyCount === s.dirty.length && prev.busyCount === s.busy.length
          ? prev
          : { dirtyCount: s.dirty.length, busyCount: s.busy.length },
      )
    }
    changeListeners.add(sync)
    sync()
    return () => {
      changeListeners.delete(sync)
    }
  }, [])
  return summary
}

/**
 * Coordinates both browser `beforeunload` and native WebView2 `close.request` / `close.result`.
 * Guarantees that cancelling or a failed save keeps the window open without losing edits.
 */
export function DesktopCloseGuardModal() {
  const [requestId, setRequestId] = useState<string | null>(null)
  const [items, setItems] = useState<{ id: string; label: string; dirty: boolean; busy: boolean; canSave: boolean }[]>([])
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      const { dirty, busy } = snapshotDirtyState()
      if (dirty.length > 0 || busy.length > 0) {
        e.preventDefault()
        e.returnValue = true
      }
    }
    window.addEventListener('beforeunload', onBeforeUnload)
    return () => window.removeEventListener('beforeunload', onBeforeUnload)
  }, [])

  useEffect(() => {
    return onCloseRequest((reqId) => {
      // Blur active element first so numeric inputs commit local pending text before checking
      if (document.activeElement instanceof HTMLElement) {
        document.activeElement.blur()
      }
      window.setTimeout(() => {
        const { dirty, busy } = snapshotDirtyState()
        if (dirty.length === 0 && busy.length === 0) {
          sendCloseResult(reqId, 'allow')
          return
        }
        sendCloseResult(reqId, 'wait')
        const merged = new Map<string, { id: string; label: string; dirty: boolean; busy: boolean; canSave: boolean }>()
        for (const s of busy) {
          merged.set(s.id, { id: s.id, label: s.label, dirty: s.isDirty(), busy: true, canSave: Boolean(s.save) })
        }
        for (const s of dirty) {
          const prev = merged.get(s.id)
          merged.set(s.id, {
            id: s.id,
            label: s.label,
            dirty: true,
            busy: prev?.busy || false,
            canSave: Boolean(s.save),
          })
        }
        setItems(Array.from(merged.values()))
        setError('')
        setRequestId(reqId)
      }, 40)
    })
  }, [])

  const handleCancel = useCallback(() => {
    if (requestId) sendCloseResult(requestId, 'cancel')
    setRequestId(null)
    setError('')
  }, [requestId])

  const handleSaveAndExit = useCallback(async () => {
    if (!requestId || saving) return
    setSaving(true)
    setError('')
    try {
      const { dirty } = snapshotDirtyState()
      for (const src of dirty) {
        if (src.save) {
          const ok = await src.save()
          if (!ok) {
            setError(`「${src.label}」保存未完成，已取消退出，请先核查该文档。`)
            setSaving(false)
            return
          }
        }
      }
      // Allow React state/effect commit to settle after synchronous/async saves before re-checking busy state.
      await new Promise<void>((resolve) => window.setTimeout(resolve, 0))
      const after = snapshotDirtyState()
      if (after.busy.length > 0) {
        setError(`仍有 ${after.busy.length} 项任务正在写入或导出，请稍候完成后再退出。`)
        setSaving(false)
        return
      }
      if (after.dirty.length > 0) {
        setError(`「${after.dirty[0].label}」仍有未保存更改，已取消退出。`)
        setSaving(false)
        return
      }
      const req = requestId
      setRequestId(null)
      sendCloseResult(req, 'allow')
    } catch (e) {
      setError(e instanceof Error ? e.message : '保存失败，已取消退出')
    } finally {
      setSaving(false)
    }
  }, [requestId, saving])

  const handleDiscardAndExit = useCallback(() => {
    if (!requestId || saving) return
    const { dirty } = snapshotDirtyState()
    for (const src of dirty) {
      try {
        src.discard?.()
      } catch {
        // ignore discard errors
      }
    }
    const req = requestId
    setRequestId(null)
    sendCloseResult(req, 'allow')
  }, [requestId, saving])

  const hasBusy = items.some((i) => i.busy)
  const hasSavable = items.some((i) => i.dirty && i.canSave)

  return (
    <Modal open={Boolean(requestId)} onClose={handleCancel} title="退出前保存检查" width="max-w-lg">
      <div className="space-y-4">
        <div className="flex items-start gap-3 rounded-2xl border border-sky-200/80 bg-sky-50/70 p-3.5 text-sm text-slate-700">
          <AlertTriangle className="w-5 h-5 text-sky-700 shrink-0 mt-0.5" />
          <div className="space-y-1">
            <div className="font-semibold text-slate-900">检测到未保存的编辑或正在进行中的写入操作</div>
            <div className="text-xs text-slate-600">
              已写入服务器的修改不会因放弃本地更改而回退；建议先保存后再退出。
            </div>
          </div>
        </div>

        <ul className="space-y-1.5">
          {items.map((item) => (
            <li
              key={item.id}
              className="flex items-center justify-between gap-2 rounded-xl border border-slate-200/90 bg-white px-3.5 py-2.5 text-sm"
            >
              <span className="font-medium text-slate-800 truncate">{item.label}</span>
              <span className="text-xs shrink-0 px-2.5 py-0.5 rounded-full bg-slate-100 text-slate-700 font-medium">
                {item.busy ? '写入 / 导出中' : '有未保存更改'}
              </span>
            </li>
          ))}
        </ul>

        {error && (
          <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2 text-xs text-rose-700">
            {error}
          </div>
        )}

        <div className="flex flex-wrap items-center justify-end gap-2 pt-2">
          <Button variant="glass" type="button" onClick={handleCancel} disabled={saving}>
            返回继续
          </Button>
          <Button variant="danger" type="button" onClick={handleDiscardAndExit} disabled={saving}>
            放弃本地修改并退出
          </Button>
          {hasSavable && !hasBusy && (
            <Button variant="primary" type="button" onClick={() => void handleSaveAndExit()} disabled={saving}>
              {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
              {saving ? '正在保存…' : '保存后退出'}
            </Button>
          )}
        </div>
      </div>
    </Modal>
  )
}
