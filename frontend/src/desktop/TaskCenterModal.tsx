import { Activity, AlertTriangle, CheckCircle2, ChevronDown, ChevronRight, RefreshCw, RotateCcw, StopCircle, XCircle } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Button, Modal } from '../components/ui'
import { api } from '../lib/api'

export type DesktopTaskRecord = Awaited<ReturnType<typeof api.listTasks>>[number]

interface Props {
  open: boolean
  onClose: () => void
  onRetryTask?: (task: DesktopTaskRecord, retriedKeys: string[]) => void
  onCountChange?: (activeCount: number) => void
}

const STATUS_META: Record<string, { label: string; cls: string }> = {
  queued: { label: '排队中', cls: 'bg-slate-100 text-slate-700' },
  running: { label: '处理中', cls: 'bg-sky-50 text-sky-700 border border-sky-200' },
  partial: { label: '部分完成', cls: 'bg-indigo-50 text-indigo-700 border border-indigo-200' },
  succeeded: { label: '已完成', cls: 'bg-emerald-50 text-emerald-700 border border-emerald-200' },
  failed: { label: '失败', cls: 'bg-rose-50 text-rose-700 border border-rose-200' },
  cancelled: { label: '已取消', cls: 'bg-slate-100 text-slate-500' },
  needs_check: { label: '结果待核对', cls: 'bg-sky-100 text-sky-900 border border-sky-300 font-semibold' },
}

export function TaskCenterModal({ open, onClose, onRetryTask, onCountChange }: Props) {
  const [tasks, setTasks] = useState<DesktopTaskRecord[]>([])
  const [loading, setLoading] = useState(false)
  const [expanded, setExpanded] = useState<Record<number, boolean>>({})
  const [busyId, setBusyId] = useState<number | null>(null)
  const [notice, setNotice] = useState('')

  const refresh = useCallback(async () => {
    setLoading(true)
    try {
      const rows = await api.listTasks()
      setTasks(rows)
      const active = rows.filter((t) => t.status === 'queued' || t.status === 'running' || t.status === 'partial' || t.status === 'needs_check').length
      onCountChange?.(active)
    } catch {
      // ignore
    } finally {
      setLoading(false)
    }
  }, [onCountChange])

  useEffect(() => {
    if (open) {
      setNotice('')
      void refresh()
    }
  }, [open, refresh])

  const handleRetryFailed = async (task: DesktopTaskRecord) => {
    setBusyId(task.id)
    setNotice('')
    try {
      const res = await api.retryFailedTask(task.id)
      setNotice(`已将 ${res.retried_keys.length} 个失败项重新加入队列，已完成项不会重复执行。`)
      await refresh()
      onClose()
      onRetryTask?.(res.task || task, res.retried_keys)
    } catch (e) {
      setNotice(e instanceof Error ? e.message : '重试失败')
    } finally {
      setBusyId(null)
    }
  }

  const handleCancel = async (taskId: number) => {
    setBusyId(taskId)
    setNotice('')
    try {
      await api.cancelTask(taskId)
      setNotice('已取消未开始的排队项，已完成项结果保留。')
      await refresh()
    } catch (e) {
      setNotice(e instanceof Error ? e.message : '取消失败')
    } finally {
      setBusyId(null)
    }
  }

  return (
    <Modal open={open} onClose={onClose} title="后台任务中心（跨页面持久化队列）" width="max-w-2xl">
      <div className="space-y-4">
        <div className="flex items-center justify-between gap-2 text-xs text-slate-500">
          <span>
            批量阅卷与导出任务按账号与教学空间持久化；部分失败时仅重试失败项，已发出但未收到回执的外部识别标注「结果待核对」，绝不自动重发。
          </span>
          <Button variant="glass" size="sm" onClick={() => void refresh()} disabled={loading}>
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            刷新
          </Button>
        </div>

        {notice && (
          <div role="status" className="rounded-xl border border-teal-200 bg-teal-50/70 px-3.5 py-2 text-xs text-teal-900">
            {notice}
          </div>
        )}

        {tasks.length === 0 ? (
          <div className="py-12 text-center space-y-2 text-slate-500">
            <Activity className="w-8 h-8 mx-auto text-slate-300" />
            <div className="text-sm font-medium text-slate-700">当前没有后台任务记录</div>
            <div className="text-xs">在「拍卷与复核 → 整班自由卷」提交批量识别或导出任务时，进度会自动记录在此。</div>
          </div>
        ) : (
          <div className="space-y-2.5 max-h-[60vh] overflow-y-auto pr-1">
            {tasks.map((t) => {
              const awaitingFiles = t.task_type === 'batch_grading' &&
                t.items.some((it) => it.status === 'queued' && it.attempts > 0)
              const meta = awaitingFiles
                ? { ...STATUS_META.queued, label: '等待补传' }
                : STATUS_META[t.status] || STATUS_META.queued
              const pct = t.total_count > 0 ? Math.round((t.done_count / t.total_count) * 100) : 0
              const isOpen = Boolean(expanded[t.id])
              return (
                <div key={t.id} className="rounded-2xl border border-slate-200/90 bg-white p-3.5 space-y-2.5">
                  <div className="flex items-start justify-between gap-3">
                    <button
                      type="button"
                      onClick={() => setExpanded((prev) => ({ ...prev, [t.id]: !prev[t.id] }))}
                      className="flex items-start gap-2 text-left min-w-0 flex-1"
                    >
                      {isOpen ? (
                        <ChevronDown className="w-4 h-4 text-slate-400 mt-0.5 shrink-0" />
                      ) : (
                        <ChevronRight className="w-4 h-4 text-slate-400 mt-0.5 shrink-0" />
                      )}
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="text-sm font-semibold text-slate-900 truncate">{t.title}</span>
                          <span className={`text-[11px] px-2 py-0.5 rounded-full ${meta.cls}`}>{meta.label}</span>
                        </div>
                        <div className="text-[11px] text-slate-500 mt-0.5 flex flex-wrap gap-2">
                          <span>
                            进度 {t.done_count} / {t.total_count}
                            {t.failed_count > 0 ? `（失败 ${t.failed_count}）` : ''}
                          </span>
                          {t.provider_id && (
                            <span className="font-mono">
                              {t.provider_id}
                              {t.model_name ? ` / ${t.model_name}` : ''}
                            </span>
                          )}
                          {t.updated_at && <span>{new Date(t.updated_at).toLocaleString('zh-CN')}</span>}
                        </div>
                      </div>
                    </button>

                    <div className="flex items-center gap-1.5 shrink-0">
                      {(t.failed_count > 0 || awaitingFiles) && (
                        <Button
                          variant="glass"
                          size="sm"
                          disabled={busyId === t.id || t.items.some((it) => it.status === 'running')}
                          onClick={() => void handleRetryFailed(t)}
                        >
                          <RotateCcw className="w-3.5 h-3.5" />
                          {awaitingFiles ? '继续补传' : '仅重试失败项'}
                        </Button>
                      )}
                      {t.status === 'queued' && (
                        <Button
                          variant="ghost"
                          size="sm"
                          disabled={busyId === t.id}
                          onClick={() => void handleCancel(t.id)}
                        >
                          <StopCircle className="w-3.5 h-3.5" />
                          取消排队
                        </Button>
                      )}
                    </div>
                  </div>

                  <div className="h-1.5 rounded-full bg-slate-100 overflow-hidden">
                    <div
                      className={`h-full rounded-full transition-all ${
                        t.failed_count > 0 ? 'bg-indigo-600' : 'bg-teal-600'
                      }`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>

                  {isOpen && t.items.length > 0 && (
                    <div className="rounded-xl border border-slate-100 bg-slate-50/70 divide-y divide-slate-100 text-xs max-h-52 overflow-y-auto">
                      {t.items.map((it) => (
                        <div key={it.key} className="px-3 py-2 flex items-center justify-between gap-2">
                          <div className="flex items-center gap-2 min-w-0">
                            {it.status === 'succeeded' ? (
                              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                            ) : it.status === 'failed' ? (
                              <XCircle className="w-3.5 h-3.5 text-rose-600 shrink-0" />
                            ) : it.status === 'needs_check' ? (
                              <AlertTriangle className="w-3.5 h-3.5 text-sky-700 shrink-0" />
                            ) : (
                              <Activity className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                            )}
                            <span className="font-medium text-slate-800 truncate">{it.label || it.key}</span>
                          </div>
                          <span className="text-[11px] text-slate-500 shrink-0">
                            {it.error || STATUS_META[it.status]?.label || it.status}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        )}
      </div>
    </Modal>
  )
}
