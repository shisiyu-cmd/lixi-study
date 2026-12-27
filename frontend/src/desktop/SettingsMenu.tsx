import {
  Activity,
  Cpu,
  CupSoda,
  Download,
  FilePlus2,
  FileScan,
  FolderClock,
  Info,
  Keyboard,
  Monitor,
  MonitorOff,
  PanelLeftClose,
  PanelLeftOpen,
  Printer,
  RefreshCw,
  Search,
  Settings,
} from 'lucide-react'
import { useEffect, useRef, useState, type ComponentType } from 'react'
import { Button } from '../components/ui'

export interface SettingsMenuProps {
  sidebarCollapsed: boolean
  isDesktop: boolean
  buildVersion: string
  activeTasksCount: number
  exportCount: number
  canPrint: boolean
  canPresent: boolean
  presentationOpen: boolean
  onToggleSidebar: () => void
  onCommand: (commandId: string) => void
  onRestartService?: () => void
}

interface MenuEntry {
  id: string
  label: string
  shortcut?: string
  icon: ComponentType<{ className?: string }>
  disabled?: boolean
  badge?: string
  danger?: boolean
  action: () => void
}

export function SettingsMenu({
  sidebarCollapsed,
  isDesktop,
  buildVersion,
  activeTasksCount,
  exportCount,
  canPrint,
  canPresent,
  presentationOpen,
  onToggleSidebar,
  onCommand,
  onRestartService,
}: SettingsMenuProps) {
  const [open, setOpen] = useState(false)
  const containerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onPointerDown = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false)
      }
    }
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation()
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', onPointerDown)
    document.addEventListener('keydown', onKeyDown, true)
    return () => {
      document.removeEventListener('mousedown', onPointerDown)
      document.removeEventListener('keydown', onKeyDown, true)
    }
  }, [open])

  const run = (fn: () => void) => {
    setOpen(false)
    fn()
  }

  const groups: { title: string; items: MenuEntry[] }[] = [
    {
      title: '文档与快捷入口',
      items: [
        {
          id: 'paper.new',
          label: '新建空白试卷',
          shortcut: 'Ctrl+N',
          icon: FilePlus2,
          action: () => onCommand('paper.new'),
        },
        {
          id: 'workspace.recent',
          label: '最近文档与恢复点',
          shortcut: 'Ctrl+O',
          icon: FolderClock,
          action: () => onCommand('workspace.recent'),
        },
        {
          id: 'doc.print',
          label: '印前检查与导出',
          shortcut: 'Ctrl+P',
          icon: Printer,
          disabled: !canPrint,
          action: () => onCommand('doc.print'),
        },
        {
          id: 'grading.batch',
          label: '拍卷批改与复核',
          icon: FileScan,
          action: () => onCommand('grading.batch'),
        },
      ],
    },
    {
      title: '课堂工具与任务',
      items: [
        {
          id: 'present.inline',
          label: '课堂讲解模式（学生题面）',
          icon: Monitor,
          disabled: !canPresent,
          action: () => onCommand('present.inline'),
        },
        ...(isDesktop
          ? [
              presentationOpen
                ? {
                    id: 'present.close',
                    label: '结束副屏投屏并清屏',
                    icon: MonitorOff,
                    danger: true,
                    action: () => onCommand('present.close'),
                  }
                : {
                    id: 'present.window',
                    label: '投屏到副屏 / 独立窗',
                    icon: Monitor,
                    disabled: !canPresent,
                    action: () => onCommand('present.window'),
                  },
            ]
          : []),
        {
          id: 'tasks.open',
          label: '后台任务中心',
          icon: Activity,
          badge: activeTasksCount > 0 ? String(activeTasksCount) : undefined,
          action: () => onCommand('tasks.open'),
        },
        {
          id: 'exports.history',
          label: '本次会话导出记录',
          icon: Download,
          badge: exportCount > 0 ? String(exportCount) : undefined,
          action: () => onCommand('exports.history'),
        },
      ],
    },
    {
      title: '界面与系统设置',
      items: [
        {
          id: 'sidebar.toggle',
          label: sidebarCollapsed ? '展开左侧边栏' : '收起左侧边栏',
          shortcut: 'Ctrl+B',
          icon: sidebarCollapsed ? PanelLeftOpen : PanelLeftClose,
          action: onToggleSidebar,
        },
        {
          id: 'command.palette',
          label: '查找全部命令…',
          shortcut: 'Ctrl+K',
          icon: Search,
          action: () => onCommand('command.palette'),
        },
        {
          id: 'nav.ai',
          label: '模型供应商与数据备份中心',
          icon: Cpu,
          action: () => onCommand('nav.ai'),
        },
        {
          id: 'help.shortcuts',
          label: '键盘快捷键说明',
          icon: Keyboard,
          action: () => onCommand('help.shortcuts'),
        },
        {
          id: 'help.about',
          label: `关于理析学情`,
          badge: `v${buildVersion}`,
          icon: Info,
          action: () => onCommand('help.about'),
        },
        {
          id: 'help.sponsor',
          label: '请开发者喝奶茶',
          icon: CupSoda,
          action: () => onCommand('help.sponsor'),
        },
        ...(isDesktop && onRestartService
          ? [
              {
                id: 'service.restart',
                label: '重新启动本机服务',
                icon: RefreshCw,
                action: onRestartService,
              },
            ]
          : []),
      ],
    },
  ]

  return (
    <div ref={containerRef} className="relative">
      <Button
        variant="glass"
        size="sm"
        type="button"
        aria-label="设置与工作台菜单"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className="relative"
      >
        <Settings className={`w-4 h-4 transition-transform duration-300 ${open ? 'rotate-45 text-teal-700' : ''}`} />
        <span className="hidden sm:inline">设置</span>
        {activeTasksCount > 0 && (
          <span
            className="w-2 h-2 rounded-full bg-sky-500 ring-2 ring-white absolute -top-0.5 -right-0.5"
            aria-label={`${activeTasksCount} 个进行中任务`}
          />
        )}
      </Button>

      {open && (
        <div
          role="menu"
          aria-label="工作台设置与快捷命令"
          className="motion-enter absolute right-0 mt-2 w-80 max-w-[calc(100vw-24px)] rounded-2xl border border-slate-200/90 bg-white/[0.98] backdrop-blur-2xl shadow-[0_18px_42px_-12px_rgba(15,23,42,0.22)] p-2 z-50 space-y-1.5"
        >
          {groups.map((group, gi) => (
            <div key={group.title} className={gi > 0 ? 'pt-1.5 border-t border-slate-100' : ''}>
              <div className="px-2.5 py-1 text-[11px] font-semibold tracking-wide text-slate-400">
                {group.title}
              </div>
              <div className="space-y-0.5">
                {group.items.map((item) => {
                  const Icon = item.icon
                  return (
                    <button
                      key={item.id}
                      type="button"
                      role="menuitem"
                      disabled={item.disabled}
                      onClick={() => run(item.action)}
                      className={`w-full flex items-center justify-between gap-2.5 px-2.5 py-2 rounded-xl text-left text-[13px] transition-colors ${
                        item.disabled
                          ? 'opacity-45 cursor-not-allowed text-slate-400'
                          : item.danger
                            ? 'text-rose-700 hover:bg-rose-50 font-medium'
                            : 'text-slate-700 hover:bg-teal-50/80 hover:text-teal-950 font-medium'
                      }`}
                    >
                      <span className="flex items-center gap-2.5 min-w-0">
                        <Icon className="w-4 h-4 shrink-0 text-slate-400" />
                        <span className="truncate">{item.label}</span>
                      </span>
                      <span className="flex items-center gap-1.5 shrink-0">
                        {item.badge && (
                          <span className="text-[10px] font-mono font-semibold px-1.5 py-0.5 rounded-full bg-teal-50 text-teal-800 border border-teal-200/70">
                            {item.badge}
                          </span>
                        )}
                        {item.shortcut && (
                          <kbd className="text-[10px] font-mono px-1.5 py-0.5 rounded-full bg-slate-100 text-slate-500">
                            {item.shortcut}
                          </kbd>
                        )}
                      </span>
                    </button>
                  )
                })}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
