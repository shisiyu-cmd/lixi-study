import { CheckCircle2, ExternalLink, FolderOpen, RefreshCw, XCircle } from 'lucide-react'
import { Button, Modal } from '../components/ui'
import {
  clearExportHistory,
  hasNativeWebView,
  openRegisteredFile,
  revealRegisteredFile,
  useExportHistory,
  type ExportHistoryItem,
} from './bridge'

interface Props {
  open: boolean
  onClose: () => void
  onReExport?: (item: ExportHistoryItem) => void
}

function stateBadge(item: ExportHistoryItem) {
  if (item.state === 'completed')
    return (
      <span className="inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200/80">
        <CheckCircle2 className="w-3 h-3" />
        已保存
      </span>
    )
  if (item.state === 'cancelled')
    return (
      <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full bg-slate-100 text-slate-600">
        已取消保存
      </span>
    )
  if (item.state === 'missing')
    return (
      <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full bg-sky-50 text-sky-700">
        文件已移动，可重新导出
      </span>
    )
  if (item.state === 'interrupted')
    return (
      <span className="inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-0.5 rounded-full bg-rose-50 text-rose-700">
        <XCircle className="w-3 h-3" />
        保存失败{item.reason ? `（${item.reason}）` : ''}
      </span>
    )
  return (
    <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full bg-sky-50 text-sky-700">
      保存中…
    </span>
  )
}

export function ExportHistoryModal({ open, onClose, onReExport }: Props) {
  const records = useExportHistory()
  const isDesktop = hasNativeWebView()

  return (
    <Modal open={open} onClose={onClose} title="本次会话导出记录" width="max-w-xl">
      <div className="space-y-3">
        <div className="flex items-center justify-between gap-2 text-xs text-slate-500">
          <span>
            仅记录本次登录会话中生成的导出文件，退出登录后自动清空。外发前请注意核对是否包含教师解析或学生姓名。
          </span>
          {records.length > 0 && (
            <Button variant="ghost" size="sm" onClick={clearExportHistory}>
              清空记录
            </Button>
          )}
        </div>

        {records.length === 0 ? (
          <div className="py-10 text-center text-sm text-slate-500">
            本次会话尚未导出 PDF、Word、Excel 或 ZIP 文件。
          </div>
        ) : (
          <div className="divide-y divide-slate-100 rounded-2xl border border-slate-200/80 max-h-96 overflow-y-auto bg-white">
            {records.map((item) => (
              <div key={item.id} className="px-4 py-3 flex items-center justify-between gap-3 flex-wrap">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-sm font-medium text-slate-900 truncate max-w-[260px]">
                      {item.fileName}
                    </span>
                    {stateBadge(item)}
                  </div>
                  <div className="text-[11px] text-slate-500 mt-0.5">
                    {new Date(item.timestamp).toLocaleTimeString('zh-CN')}
                    {item.layout ? ` · 规格 ${item.layout}` : ''}
                    {item.kind === 'key' || item.kind === 'zip' || item.kind === 'answers'
                      ? ' · 含教师解析，请注意发放对象'
                      : ' · 学生版无答案'}
                  </div>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  {isDesktop && item.downloadId && item.state === 'completed' && (
                    <>
                      <Button
                        variant="glass"
                        size="sm"
                        onClick={() => openRegisteredFile(item.downloadId!)}
                      >
                        <ExternalLink className="w-3.5 h-3.5" />
                        打开
                      </Button>
                      <Button
                        variant="glass"
                        size="sm"
                        onClick={() => revealRegisteredFile(item.downloadId!)}
                      >
                        <FolderOpen className="w-3.5 h-3.5" />
                        定位文件
                      </Button>
                    </>
                  )}
                  {onReExport && item.paperId && (
                    <Button variant="ghost" size="sm" onClick={() => onReExport(item)}>
                      <RefreshCw className="w-3.5 h-3.5" />
                      再次导出
                    </Button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </Modal>
  )
}
