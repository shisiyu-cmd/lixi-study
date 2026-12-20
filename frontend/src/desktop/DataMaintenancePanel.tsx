import { CheckCircle2, Database, Download, HardDrive, Loader2, ShieldCheck, Stethoscope } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Button, Card, Modal } from '../components/ui'
import { api } from '../lib/api'

type StorageData = Awaited<ReturnType<typeof api.getStorageInfo>>
type DiagData = Awaited<ReturnType<typeof api.getDiagnostics>>
type VerifyResult = Awaited<ReturnType<typeof api.verifyBackup>>

function fmtBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return '0 B'
  const units = ['B', 'KB', 'MB', 'GB']
  let v = bytes
  let i = 0
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024
    i++
  }
  return `${v.toFixed(i === 0 ? 0 : 1)} ${units[i]}`
}

export function DataMaintenancePanel({ admin }: { admin: boolean }) {
  const [storage, setStorage] = useState<StorageData | null>(null)
  const [loading, setLoading] = useState(false)
  const [backingUp, setBackingUp] = useState(false)
  const [verifyingId, setVerifyingId] = useState<string | null>(null)
  const [verifyReport, setVerifyReport] = useState<VerifyResult | null>(null)
  const [diagOpen, setDiagOpen] = useState(false)
  const [diagData, setDiagData] = useState<DiagData | null>(null)
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)

  const loadStorage = useCallback(async () => {
    if (!admin) return
    setLoading(true)
    try {
      const info = await api.getStorageInfo()
      setStorage(info)
    } catch (e) {
      setMsg({ ok: false, text: e instanceof Error ? e.message : '读取数据中心信息失败' })
    } finally {
      setLoading(false)
    }
  }, [admin])

  useEffect(() => {
    void loadStorage()
  }, [loadStorage])

  const handleBackup = async () => {
    setBackingUp(true)
    setMsg(null)
    try {
      const res = await api.createBackup()
      setMsg({
        ok: true,
        text: `已生成完整备份 ${res.backup.backup_id}（数据库 ${fmtBytes(res.backup.db_bytes)}，原卷附件 ${res.backup.upload_count} 份，已自动排除所有密钥与缓存）。`,
      })
      await loadStorage()
    } catch (e) {
      setMsg({ ok: false, text: e instanceof Error ? e.message : '创建完整备份失败' })
    } finally {
      setBackingUp(false)
    }
  }

  const handleVerify = async (backupId: string) => {
    setVerifyingId(backupId)
    setVerifyReport(null)
    try {
      const res = await api.verifyBackup(backupId)
      setVerifyReport(res)
    } catch (e) {
      setMsg({ ok: false, text: e instanceof Error ? e.message : '隔离恢复演练失败' })
    } finally {
      setVerifyingId(null)
    }
  }

  const openDiagnostics = async () => {
    setDiagOpen(true)
    try {
      const res = await api.getDiagnostics()
      setDiagData(res)
    } catch {
      setDiagData(null)
    }
  }

  const exportDiagnosticsJson = () => {
    if (!diagData) return
    const blob = new Blob([JSON.stringify(diagData, null, 2)], { type: 'application/json;charset=utf-8' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = `lixi-diagnostics-${new Date().toISOString().slice(0, 10)}.json`
    a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 15000)
  }

  return (
    <Card className="p-5 space-y-4">
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div className="flex items-start gap-3">
          <HardDrive className="w-5 h-5 text-teal-700 mt-0.5 shrink-0" />
          <div>
            <h3 className="text-base font-bold text-slate-900">本机数据中心、完整备份与故障诊断</h3>
            <p className="text-xs text-slate-500 mt-0.5">
              {storage?.scope_notice || '支持在线一致快照、原卷附件校验与脱敏诊断导出，始终排除 .env、会话密钥与浏览器缓存。'}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="glass" size="sm" onClick={() => void openDiagnostics()}>
            <Stethoscope className="w-3.5 h-3.5" />
            系统诊断与日志
          </Button>
          {admin && (
            <Button variant="primary" size="sm" disabled={backingUp} onClick={() => void handleBackup()}>
              {backingUp ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Database className="w-3.5 h-3.5" />}
              {backingUp ? '正在快照校验…' : '立即完整备份'}
            </Button>
          )}
        </div>
      </div>

      {msg && (
        <div
          role="status"
          className={`rounded-2xl border px-3.5 py-2.5 text-xs ${
            msg.ok ? 'border-emerald-200 bg-emerald-50/80 text-emerald-800' : 'border-rose-200 bg-rose-50/80 text-rose-700'
          }`}
        >
          {msg.text}
        </div>
      )}

      {admin && storage && (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-3">
              <div className="text-slate-500">主数据库体积</div>
              <div className="text-base font-bold text-slate-900 mt-1 tabular-nums">{fmtBytes(storage.db_bytes)}</div>
            </div>
            <div className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-3">
              <div className="text-slate-500">原卷与附件</div>
              <div className="text-base font-bold text-slate-900 mt-1 tabular-nums">
                {storage.upload_count} 份 · {fmtBytes(storage.upload_bytes)}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-3">
              <div className="text-slate-500">磁盘剩余空间</div>
              <div className="text-base font-bold text-teal-800 mt-1 tabular-nums">
                {fmtBytes(storage.free_disk_bytes)}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-3">
              <div className="text-slate-500">可用备份数</div>
              <div className="text-base font-bold text-slate-900 mt-1 tabular-nums">{storage.backup_count} 份</div>
            </div>
          </div>

          {verifyReport && (
            <div
              className={`rounded-2xl border p-3.5 text-xs space-y-1 ${
                verifyReport.ok
                  ? 'border-emerald-200 bg-emerald-50/70 text-emerald-900'
                  : 'border-rose-200 bg-rose-50/70 text-rose-800'
              }`}
            >
              <div className="font-semibold flex items-center gap-1.5">
                <ShieldCheck className="w-4 h-4" />
                隔离目录恢复演练结果（{verifyReport.backup_id}）：{verifyReport.ok ? '全部校验通过，可安全恢复' : '发现异常'}
              </div>
              <div>
                SQLite 完整性：{verifyReport.db_integrity_ok ? 'ok' : '异常'} · 已核验附件 SHA-256：
                {verifyReport.checked_upload_files} 份
              </div>
              {verifyReport.issues.length > 0 && (
                <ul className="list-disc pl-5 text-rose-700">
                  {verifyReport.issues.map((iss, i) => (
                    <li key={i}>{iss}</li>
                  ))}
                </ul>
              )}
            </div>
          )}

          {storage.backups.length > 0 && (
            <div className="space-y-1.5">
              <div className="text-xs font-semibold text-slate-700">历史备份与隔离恢复核验</div>
              <div className="divide-y divide-slate-100 rounded-2xl border border-slate-200/80 bg-white max-h-56 overflow-y-auto">
                {storage.backups.map((b) => (
                  <div key={b.backup_id} className="px-3.5 py-2.5 flex items-center justify-between gap-2 text-xs flex-wrap">
                    <div className="min-w-0">
                      <div className="font-mono font-medium text-slate-800 flex items-center gap-1.5">
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                        <span className="truncate">{b.backup_id}</span>
                      </div>
                      <div className="text-slate-500 mt-0.5">
                        {b.kind === 'full_bundle' ? '完整包（库+原卷）' : '数据库快照'} · 库 {fmtBytes(b.db_bytes)}
                        {b.upload_count > 0 ? ` · 附件 ${b.upload_count} 份` : ''}
                        {b.created_at ? ` · ${new Date(b.created_at).toLocaleString('zh-CN')}` : ''}
                      </div>
                    </div>
                    <Button
                      variant="glass"
                      size="sm"
                      disabled={verifyingId === b.backup_id}
                      onClick={() => void handleVerify(b.backup_id)}
                    >
                      {verifyingId === b.backup_id ? (
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      ) : (
                        <ShieldCheck className="w-3.5 h-3.5" />
                      )}
                      隔离演练校验
                    </Button>
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      )}

      {!admin && !loading && (
        <p className="text-xs text-slate-500">
          整机数据库完整备份与恢复仅对空间管理员开放；协作教师可使用上方「系统诊断与日志」排查运行状态。
        </p>
      )}

      <Modal open={diagOpen} onClose={() => setDiagOpen(false)} title="脱敏系统诊断报告" width="max-w-xl">
        <div className="space-y-3">
          <p className="text-xs text-slate-500">
            诊断报告严格剔除数据库原件、原卷图片、API 密钥、学生身份信息、题干正文与磁盘路径，可安全用于故障排查。
          </p>
          <pre className="rounded-2xl border border-slate-200 bg-slate-900 text-teal-100 p-4 text-xs overflow-auto max-h-80 font-mono">
            {diagData ? JSON.stringify(diagData, null, 2) : '正在收集诊断信息…'}
          </pre>
          <div className="flex justify-end gap-2">
            <Button variant="glass" size="sm" onClick={() => setDiagOpen(false)}>
              关闭
            </Button>
            <Button variant="primary" size="sm" disabled={!diagData} onClick={exportDiagnosticsJson}>
              <Download className="w-3.5 h-3.5" />
              导出脱敏 JSON
            </Button>
          </div>
        </div>
      </Modal>
    </Card>
  )
}
