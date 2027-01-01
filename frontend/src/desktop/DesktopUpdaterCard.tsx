import {
  CheckCircle2,
  CloudDownload,
  ExternalLink,
  History,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  XCircle,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api } from '../lib/api'
import { streamSSE } from '../lib/sse'
import { hasNativeWebView, requestRelaunchUpdated } from './bridge'
import { Button, Card } from '../components/ui'

export type UpdateCheckInfo = Awaited<ReturnType<typeof api.checkSystemUpdate>>

interface StreamProgressState {
  stage: string
  percent: number
  message: string
  downloadedBytes?: number
  totalBytes?: number
  speedBps?: number
}

const STAGE_STEPS: { id: string; label: string }[] = [
  { id: 'checking', label: '核验版本' },
  { id: 'downloading', label: '流式下载' },
  { id: 'verifying', label: 'SHA-256' },
  { id: 'backup', label: '备份数据' },
  { id: 'extracting', label: '并排解压' },
  { id: 'self_check', label: '隔离自检' },
  { id: 'switching', label: '切换入口' },
]

function stageIndex(stage: string): number {
  const idx = STAGE_STEPS.findIndex((s) => s.id === stage)
  if (idx >= 0) return idx
  if (stage === 'ready' || stage === 'up_to_date') return STAGE_STEPS.length
  return -1
}

function formatMb(bytes: number): string {
  if (!bytes || bytes <= 0) return '0 MB'
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export function DesktopUpdaterCard({
  compact = false,
  canInstall = true,
  onUpdateFound,
}: {
  compact?: boolean
  canInstall?: boolean
  onUpdateFound?: (info: UpdateCheckInfo) => void
}) {
  const [info, setInfo] = useState<UpdateCheckInfo | null>(null)
  const [checking, setChecking] = useState(false)
  const [updating, setUpdating] = useState(false)
  const [rollingBack, setRollingBack] = useState(false)
  const [progress, setProgress] = useState<StreamProgressState | null>(null)
  const [traceLines, setTraceLines] = useState<string[]>([])
  const [readyToRelaunch, setReadyToRelaunch] = useState<{
    version: string
    buildId: string
    backupDir?: string
    isRollback?: boolean
  } | null>(null)
  const [feedback, setFeedback] = useState<{ ok: boolean; text: string } | null>(null)
  const abortRef = useRef<AbortController | null>(null)
  const paused = useRef(false)

  const checkUpdate = async (force = false) => {
    setChecking(true)
    if (force) setFeedback(null)
    try {
      const res = await api.checkSystemUpdate(force)
      setInfo(res)
      if (res.staged_update) {
        setReadyToRelaunch({
          version: res.staged_update.version,
          buildId: res.staged_update.build_id,
          isRollback: res.staged_update.is_rollback,
        })
      } else {
        setReadyToRelaunch(null)
      }
      onUpdateFound?.(res)
      if (!res.ok && res.error) {
        setFeedback({ ok: false, text: res.error })
      } else if (force) {
        setFeedback({
          ok: true,
          text: res.has_update
            ? `发现新版本 v${res.latest_version}（当前 v${res.current_version}），支持 SHA-256 校验流式更新。`
            : `当前已是最新版本 v${res.current_version}。`,
        })
      }
    } catch (err) {
      setFeedback({ ok: false, text: err instanceof Error ? err.message : '检查更新失败' })
    } finally {
      setChecking(false)
    }
  }

  useEffect(() => {
    void checkUpdate(false)
    return () => {
      abortRef.current?.abort()
      abortRef.current = null
    }
  }, [])

  const startStreamingUpdate = async () => {
    if (abortRef.current) return
    paused.current = false
    let finished = false
    const ctrl = new AbortController()
    abortRef.current = ctrl
    setUpdating(true)
    setFeedback(null)
    setTraceLines([])
    setProgress({ stage: 'checking', percent: 2, message: '正在连接流式更新通道…' })

    try {
      await streamSSE('/api/v1/system/update/stream', {
        method: 'POST',
        signal: ctrl.signal,
        onEvent: (eventName, raw) => {
          if (ctrl.signal.aborted) return
          const ev = (raw && typeof raw === 'object' ? raw : {}) as Record<string, unknown>
          const msg = String(ev.message || '')
          const stg = String(ev.stage || '')
          const pct = Number(ev.percent ?? 0)
          if (msg) {
            setTraceLines((prev) => {
              if (prev[prev.length - 1] === msg) return prev
              return [...prev.slice(-14), msg]
            })
          }
          if (eventName === 'progress') {
            setProgress({
              stage: stg,
              percent: pct,
              message: msg,
              downloadedBytes: Number(ev.downloaded_bytes || 0),
              totalBytes: Number(ev.total_bytes || 0),
              speedBps: Number(ev.speed_bps || 0),
            })
          } else if (eventName === 'done') {
            finished = true
            setProgress({ stage: stg || 'ready', percent: 100, message: msg })
            setFeedback({ ok: true, text: msg })
            if (ev.requires_relaunch) {
              setReadyToRelaunch({
                version: String(ev.latest_version || info?.latest_version || ''),
                buildId: String(ev.installed_build || ''),
                backupDir: ev.backup_dir ? String(ev.backup_dir) : undefined,
                isRollback: false,
              })
            }
            void checkUpdate(false)
          } else if (eventName === 'error') {
            finished = true
            void checkUpdate(false)
            setFeedback({ ok: false, text: msg || '流式更新失败，旧版本保持完好未受影响。' })
            setProgress(null)
          }
        },
      })
      if (!finished && !ctrl.signal.aborted) throw new Error('更新连接已断开，可从保存的进度继续。')
    } catch (err) {
      if (!ctrl.signal.aborted) {
        setFeedback({ ok: false, text: err instanceof Error ? err.message : '连接已中断，请继续更新。' })
        setProgress(null)
        void checkUpdate(false)
      }
    } finally {
      if (abortRef.current === ctrl) {
        abortRef.current = null
        setUpdating(false)
        if (paused.current) {
          setProgress(null)
          setFeedback({ ok: true, text: '已暂停。关闭本页后也可继续下载。' })
          void checkUpdate(false)
        }
      }
    }
  }

  const pauseDownload = () => {
    if (progress?.stage !== 'downloading') return
    paused.current = true
    abortRef.current?.abort()
  }

  const handleRollback = async () => {
    if (!info?.previous_build) return
    setRollingBack(true)
    setFeedback(null)
    try {
      const res = await api.rollbackSystemUpdate()
      setReadyToRelaunch({
        version: res.target_version,
        buildId: res.target_build,
        isRollback: true,
      })
      setFeedback({ ok: true, text: res.message })
    } catch (err) {
      setFeedback({ ok: false, text: err instanceof Error ? err.message : '回退失败' })
    } finally {
      setRollingBack(false)
    }
  }

  const handleRelaunch = () => {
    if (hasNativeWebView() && requestRelaunchUpdated()) {
      return
    }
    setFeedback({
      ok: true,
      text: '新版本已安装并写入桌面快捷方式；请关闭当前窗口后重新双击桌面「理析学情」即可进入新版。',
    })
  }

  const curStageIdx = progress ? stageIndex(progress.stage) : -1

  const cached = info?.cached_bytes ?? 0
  const complete = cached > 0 && cached === info?.asset_size
  const canPause = updating && progress?.stage === 'downloading'
    && (!progress.totalBytes || (progress.downloadedBytes ?? 0) < progress.totalBytes)

  const body = (
    <div className="space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-2.5">
        <div className="flex items-start gap-2.5 min-w-0">
          <div className="w-8 h-8 rounded-xl bg-teal-700/10 text-teal-700 border border-teal-200 flex items-center justify-center shrink-0">
            <CloudDownload className="w-4 h-4" />
          </div>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-sm font-bold text-slate-900">桌面端流式更新与安全回滚</h3>
              {readyToRelaunch ? (
                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 text-emerald-800 border border-emerald-200 px-2 py-0.5 text-[10px] font-semibold">
                  <Sparkles className="w-3 h-3" />
                  {readyToRelaunch.isRollback ? '回退已就绪' : `v${readyToRelaunch.version} 已就绪`}
                </span>
              ) : info?.has_update ? (
                <span className="inline-flex items-center gap-1 rounded-full bg-teal-100 text-teal-800 border border-teal-200 px-2 py-0.5 text-[10px] font-semibold">
                  发现新版 v{info.latest_version}
                </span>
              ) : info?.ok ? (
                <span className="rounded-full bg-slate-100 text-slate-600 px-2 py-0.5 text-[10px] font-medium">
                  当前已是最新
                </span>
              ) : null}
            </div>
            <p className="text-xs text-slate-500 mt-0.5">
              当前版本 <code className="font-mono text-slate-700">v{info?.current_version || '1.2.7'}</code>
              {info?.current_build_id ? (
                <span className="font-mono text-[11px] text-slate-400">（{info.current_build_id}）</span>
              ) : null}
              {info?.ok ? (
                <>
                  {' '}
                  · 线上最新 <code className="font-mono text-teal-800">v{info.latest_version}</code>
                  {info.asset_size > 0 ? ` · ${formatMb(info.asset_size)}` : ''}
                </>
              ) : null}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <Button
            variant="glass"
            size="sm"
            type="button"
            disabled={checking || updating}
            onClick={() => void checkUpdate(true)}
          >
            <RefreshCw className={`w-3.5 h-3.5 ${checking ? 'animate-spin' : ''}`} />
            {checking ? '检查中…' : '检查更新'}
          </Button>

          {readyToRelaunch ? (
            <Button variant="primary" size="sm" type="button" onClick={handleRelaunch}>
              <RotateCcw className="w-3.5 h-3.5" />
              {readyToRelaunch.isRollback ? '立即重启回退' : '立即重启切换到新版'}
            </Button>
          ) : canPause ? (
            <Button variant="glass" size="sm" type="button" onClick={pauseDownload}>
              暂停下载
            </Button>
          ) : info?.has_update && info.can_auto_install && canInstall ? (
            <Button
              variant="primary"
              size="sm"
              type="button"
              disabled={updating || checking || rollingBack}
              onClick={() => void startStreamingUpdate()}
            >
              <CloudDownload className="w-3.5 h-3.5" />
              {
                updating ? '更新中…'
                  : complete ? '继续校验并安装'
                  : cached > 0 ? '继续下载'
                  : `下载并安装 v${info.latest_version}`
              }
            </Button>
          ) : info?.has_update && info.release_url ? (
            <a
              href={info.release_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-xl bg-teal-700 text-white px-3 py-1.5 text-xs font-semibold hover:bg-teal-800 transition-colors"
            >
              <ExternalLink className="w-3.5 h-3.5" />
              前往 Release 下载
            </a>
          ) : null}

          {info?.rollback_available && !updating && canInstall && (
            <Button
              variant="ghost"
              size="sm"
              type="button"
              disabled={rollingBack}
              onClick={() => void handleRollback()}
              title={`回退至上一保留构建 ${info.previous_build}`}
            >
              <History className="w-3.5 h-3.5 text-slate-500" />
              {rollingBack ? '回退中…' : '回退上一版'}
            </Button>
          )}
        </div>
      </div>

      {!updating && !readyToRelaunch && info?.has_update && canInstall && cached > 0 && (
        <p className="text-xs text-teal-800" role="status">
          {complete
            ? '安装包已下载，继续时会先核验本地文件。'
            : `已保存 ${formatMb(cached)}，服务器支持续传时只下载剩余部分。`}
        </p>
      )}

      {/* Streaming progress bar & 7-stage pipeline */}
      {progress && (
        <div className="rounded-xl border border-teal-200/80 bg-teal-50/40 p-3 space-y-2.5">
          <div className="flex items-center justify-between gap-2 text-xs">
            <span className="font-semibold text-teal-900 truncate">{progress.message}</span>
            <span className="font-mono font-bold text-teal-800 shrink-0">{progress.percent}%</span>
          </div>
          <div className="h-2 w-full rounded-full bg-teal-100 overflow-hidden">
            <div
              className="h-full rounded-full bg-gradient-to-r from-teal-600 to-emerald-500 transition-all duration-300"
              style={{ width: `${Math.max(4, Math.min(100, progress.percent))}%` }}
            />
          </div>
          <div className="flex flex-wrap gap-1.5">
            {STAGE_STEPS.map((st, idx) => {
              const done = curStageIdx > idx
              const active = curStageIdx === idx
              return (
                <span
                  key={st.id}
                  className={`rounded-full px-2 py-0.5 text-[10px] font-medium border ${
                    done
                      ? 'bg-emerald-100 text-emerald-800 border-emerald-200'
                      : active
                        ? 'bg-teal-700 text-white border-teal-700 animate-pulse'
                        : 'bg-white/80 text-slate-400 border-slate-200'
                  }`}
                >
                  {idx + 1}. {st.label}
                </span>
              )
            })}
          </div>
          {traceLines.length > 0 && (
            <div className="max-h-24 overflow-y-auto rounded-lg bg-slate-950/95 text-slate-200 px-2.5 py-1.5 font-mono text-[10px] space-y-0.5">
              {traceLines.map((line, i) => (
                <div key={i} className="truncate">
                  › {line}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Release Notes preview when update exists */}
      {!compact && info?.has_update && info.release_notes && !progress && (
        <div className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-3 space-y-1">
          <div className="text-[11px] font-semibold text-slate-700">
            {info.release_name || info.latest_tag} 更新说明
          </div>
          <pre className="whitespace-pre-wrap font-sans text-xs text-slate-600 max-h-32 overflow-y-auto leading-relaxed">
            {info.release_notes}
          </pre>
        </div>
      )}

      {/* Safety summary strip */}
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-slate-500">
        <span className="inline-flex items-center gap-1">
          <ShieldCheck className="w-3.5 h-3.5 text-teal-600" />
          仅允许官方 GitHub Release + 强制 SHA-256 校验
        </span>
        <span>·</span>
        <span>升级前自动备份数据库，并排安装保留上一版随时回滚</span>
      </div>

      {feedback && (
        <div
          role="status"
          className={`flex items-start gap-2 rounded-xl border px-3 py-2 text-xs ${
            feedback.ok
              ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
              : 'bg-rose-50 border-rose-200 text-rose-700'
          }`}
        >
          {feedback.ok ? (
            <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
          ) : (
            <XCircle className="w-4 h-4 shrink-0 mt-0.5" />
          )}
          <span>{feedback.text}</span>
        </div>
      )}
    </div>
  )

  if (compact) {
    return <div className="rounded-2xl border border-teal-200/80 bg-teal-50/20 p-4">{body}</div>
  }
  return <Card className="block p-5 border-teal-200/80 bg-gradient-to-b from-teal-50/25 to-white">{body}</Card>
}
