import { ClipboardList, FilePenLine, FileScan, FolderClock, Plus, X } from 'lucide-react'
import { Button, Modal } from '../components/ui'
import type { WorkspaceTab } from './workspaceStore'

interface Props {
  tabs: WorkspaceTab[]
  activeKey: string
  overflowCandidate: WorkspaceTab | null
  onActivate: (tab: WorkspaceTab) => void
  onClose: (tab: WorkspaceTab) => void
  onNewPaper: () => void
  onOpenRecent: () => void
  onResolveOverflow: (closeKey: string) => void
  onDismissOverflow: () => void
}

function tabIcon(kind: WorkspaceTab['kind']) {
  if (kind === 'review') return FileScan
  if (kind === 'template') return FilePenLine
  return ClipboardList
}

function kindBadge(kind: WorkspaceTab['kind']) {
  if (kind === 'paper_draft') return '草稿'
  if (kind === 'paper') return '已派发'
  if (kind === 'template') return '模板'
  return '复核'
}

export function WorkspaceTabs({
  tabs,
  activeKey,
  overflowCandidate,
  onActivate,
  onClose,
  onNewPaper,
  onOpenRecent,
  onResolveOverflow,
  onDismissOverflow,
}: Props) {
  return (
    <>
      <div
        role="tablist"
        aria-label="打开的工作文档"
        className="no-print hidden md:flex items-center gap-1 px-3 h-9 shrink-0 bg-[#edf1f6] border-b border-[#d8e1eb] overflow-x-auto select-none workbench-scroll"
      >
        {tabs.map((tab) => {
          const active = tab.key === activeKey
          const Icon = tabIcon(tab.kind)
          return (
            <div
              key={tab.key}
              role="tab"
              aria-selected={active}
              className={`group inline-flex items-center gap-1.5 max-w-[230px] pl-2.5 pr-1.5 h-7 rounded-md text-xs border transition-colors cursor-pointer select-none ${
                active
                  ? 'bg-white border-[#c4d2e0] text-teal-950 font-semibold shadow-2xs'
                  : 'bg-transparent border-transparent text-slate-600 hover:bg-white/75 hover:border-[#d8e1eb] hover:text-slate-900'
              }`}
              onClick={() => onActivate(tab)}
            >
              <Icon className={`w-4 h-4 shrink-0 ${active ? 'text-teal-700' : 'text-slate-500'}`} strokeWidth={1.8} />
              <span className="truncate">{tab.title}</span>
              <span className="text-[10px] px-1.5 py-0.2 rounded bg-slate-100 text-slate-500 shrink-0">
                {kindBadge(tab.kind)}
              </span>
              {tab.dirty && (
                <span className="w-1.5 h-1.5 rounded-full bg-teal-600 shrink-0" title="有未保存修改" />
              )}
              <button
                type="button"
                aria-label={`关闭标签 ${tab.title}`}
                onClick={(e) => {
                  e.stopPropagation()
                  onClose(tab)
                }}
                className="p-0.5 rounded text-slate-400 hover:text-slate-800 hover:bg-slate-200/80 transition-colors shrink-0"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          )
        })}

        <div className="flex items-center gap-1 ml-auto shrink-0">
          <button
            type="button"
            onClick={onNewPaper}
            title="新建仅出卷草稿 (Ctrl+N)"
            className="inline-flex items-center gap-1 px-2 h-7 rounded-md text-xs font-medium text-slate-600 hover:text-teal-900 hover:bg-white border border-transparent hover:border-[#d0dae5] transition-colors"
          >
            <Plus className="w-4 h-4" strokeWidth={1.8} />
            新建试卷
          </button>
          <button
            type="button"
            onClick={onOpenRecent}
            title="打开最近文档与可恢复记录 (Ctrl+O)"
            className="inline-flex items-center gap-1 px-2 h-7 rounded-md text-xs font-medium text-slate-600 hover:text-teal-900 hover:bg-white border border-transparent hover:border-[#d0dae5] transition-colors"
          >
            <FolderClock className="w-4 h-4" strokeWidth={1.8} />
            最近文档
          </button>
        </div>
      </div>

      <Modal
        open={Boolean(overflowCandidate)}
        onClose={onDismissOverflow}
        title="工作标签已达上限（最多 6 个）"
        width="max-w-md"
      >
        <p className="text-sm text-slate-600 mb-3">
          为保持画布和真页预览流畅，请先选择一个已打开的标签关闭，再打开「{overflowCandidate?.title}」：
        </p>
        <div className="space-y-1.5 mb-4">
          {tabs.map((t) => (
            <button
              key={t.key}
              type="button"
              onClick={() => onResolveOverflow(t.key)}
              className="w-full flex items-center justify-between gap-2 px-3.5 py-2.5 rounded-xl border border-slate-200 hover:border-teal-400 hover:bg-teal-50/50 text-left text-sm transition-colors"
            >
              <span className="font-medium text-slate-800 truncate">{t.title}</span>
              <span className="text-xs text-slate-500 shrink-0">
                {t.dirty ? '有未保存修改 · ' : ''}关闭此标签
              </span>
            </button>
          ))}
        </div>
        <div className="flex justify-end">
          <Button variant="glass" size="sm" onClick={onDismissOverflow}>
            取消
          </Button>
        </div>
      </Modal>
    </>
  )
}
