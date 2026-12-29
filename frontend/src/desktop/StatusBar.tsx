import { Activity, Download, Info, Layers, Search } from 'lucide-react'

export type SaveIndicatorState = 'saved' | 'dirty' | 'saving' | 'error'

interface Props {
  runtimeMode: 'desktop' | 'web'
  buildVersion: string
  updateAvailableVersion?: string | null
  saveState: SaveIndicatorState
  saveDetail: string
  activeTasksCount: number
  exportCount: number
  presentationOpen: boolean
  onOpenCommandPalette: () => void
  onOpenTasks: () => void
  onOpenExports: () => void
  onOpenAbout: () => void
  onRetrySave?: () => void
}

export function StatusBar({
  runtimeMode,
  buildVersion,
  updateAvailableVersion,
  saveState,
  saveDetail,
  activeTasksCount,
  exportCount,
  presentationOpen,
  onOpenCommandPalette,
  onOpenTasks,
  onOpenExports,
  onOpenAbout,
  onRetrySave,
}: Props) {
  const dotColor =
    saveState === 'error'
      ? 'bg-rose-500'
      : saveState === 'saving'
        ? 'bg-sky-500 animate-pulse'
        : saveState === 'dirty'
          ? 'bg-indigo-500'
          : 'bg-emerald-500'

  return (
    <footer
      aria-label="工作台状态栏"
      className="no-print hidden md:flex shrink-0 items-center justify-between gap-3 h-7 px-3 border-t border-[#d8e1eb] bg-[#f1f5f9] text-slate-600 text-xs select-none"
    >
      <div className="flex items-center gap-2 min-w-0">
        <span className="inline-flex items-center gap-1.5 font-medium text-teal-800 shrink-0">
          <span className={`w-2 h-2 rounded-full ${dotColor}`} />
          {runtimeMode === 'desktop' ? '本机服务就绪' : '浏览器模式'}
        </span>
        <span className="text-slate-300">·</span>
        <span className="truncate text-slate-500" role="status" aria-live="polite">
          {saveDetail}
        </span>
        {saveState === 'error' && onRetrySave && (
          <button
            type="button"
            onClick={onRetrySave}
            className="px-2 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200 hover:bg-rose-100 font-medium transition-colors"
          >
            重试保存
          </button>
        )}
        {presentationOpen && (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-teal-50 text-teal-800 border border-teal-200 font-medium">
            <Layers className="w-3.5 h-3.5" strokeWidth={1.8} />
            副屏讲解中
          </span>
        )}
      </div>

      <div className="flex items-center gap-1 shrink-0">
        <button
          type="button"
          onClick={onOpenTasks}
          className="inline-flex items-center gap-1.5 px-2 h-5 rounded hover:bg-slate-200/70 text-slate-600 hover:text-slate-900 transition-colors"
        >
          <Activity className={`w-3.5 h-3.5 ${activeTasksCount > 0 ? 'text-sky-600 animate-pulse' : 'text-slate-500'}`} strokeWidth={1.8} />
          <span>任务{activeTasksCount > 0 ? ` ${activeTasksCount}` : ''}</span>
        </button>

        <button
          type="button"
          onClick={onOpenExports}
          className="inline-flex items-center gap-1.5 px-2 h-5 rounded hover:bg-slate-200/70 text-slate-600 hover:text-slate-900 transition-colors"
        >
          <Download className="w-3.5 h-3.5 text-slate-500" strokeWidth={1.8} />
          <span>导出{exportCount > 0 ? ` ${exportCount}` : ''}</span>
        </button>

        <button
          type="button"
          onClick={onOpenCommandPalette}
          className="inline-flex items-center gap-1.5 px-2 h-5 rounded bg-white hover:bg-teal-50 text-slate-700 hover:text-teal-900 border border-[#cbd5e1] transition-colors"
        >
          <Search className="w-3.5 h-3.5 text-teal-700" strokeWidth={1.8} />
          <span>命令</span>
          <kbd className="font-mono text-[10px] text-slate-500">Ctrl+K</kbd>
        </button>

        <button
          type="button"
          onClick={onOpenAbout}
          className={`inline-flex items-center gap-1 px-2 h-5 rounded transition-colors font-mono text-[11px] ${
            updateAvailableVersion
              ? 'bg-teal-50 text-teal-800 border border-teal-200 hover:bg-teal-100'
              : 'hover:bg-slate-200/70 text-slate-500 hover:text-slate-800'
          }`}
          title={
            updateAvailableVersion
              ? `发现新版本 v${updateAvailableVersion}，点击流式更新`
              : '查看版本、检查流式更新与构建信息'
          }
        >
          {updateAvailableVersion ? (
            <span className="w-1.5 h-1.5 rounded-full bg-teal-600 animate-pulse" />
          ) : (
            <Info className="w-3.5 h-3.5" strokeWidth={1.8} />
          )}
          v{buildVersion}
          {updateAvailableVersion ? <span className="font-sans font-semibold text-[10px]">· 可更新</span> : null}
        </button>
      </div>
    </footer>
  )
}
