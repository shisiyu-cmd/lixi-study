import { Search, CornerDownLeft } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Modal } from '../components/ui'
import type { DesktopCommand } from './commands'

interface Props {
  open: boolean
  onClose: () => void
  commands: DesktopCommand[]
}

export function CommandPalette({ open, onClose, commands }: Props) {
  const [query, setQuery] = useState('')
  const [activeIndex, setActiveIndex] = useState(0)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (open) {
      setQuery('')
      setActiveIndex(0)
      requestAnimationFrame(() => inputRef.current?.focus())
    }
  }, [open])

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return commands
    return commands.filter((cmd) => {
      const hay = [cmd.label, cmd.category, cmd.shortcut || '', ...(cmd.keywords || [])].join(' ').toLowerCase()
      return hay.includes(q)
    })
  }, [commands, query])

  useEffect(() => {
    setActiveIndex(0)
  }, [query])

  const execute = (cmd: DesktopCommand) => {
    if (cmd.enabled === false) return
    onClose()
    void cmd.run()
  }

  return (
    <Modal open={open} onClose={onClose} title="查找命令" width="max-w-xl">
      <div className="space-y-3">
        <div className="relative">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            ref={inputRef}
            type="text"
            aria-label="搜索命令或页面"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'ArrowDown') {
                e.preventDefault()
                setActiveIndex((i) => Math.min(filtered.length - 1, i + 1))
              } else if (e.key === 'ArrowUp') {
                e.preventDefault()
                setActiveIndex((i) => Math.max(0, i - 1))
              } else if (e.key === 'Enter' && filtered[activeIndex]) {
                e.preventDefault()
                execute(filtered[activeIndex])
              }
            }}
            placeholder="输入命令、页面或快捷键（如：新建试卷、印前检查、任务中心、备份）…"
            className="w-full h-10 pl-10 pr-4 rounded-full border border-slate-200 bg-slate-50/70 text-sm text-slate-900 focus:outline-none focus:border-teal-600 focus:bg-white transition-colors"
          />
        </div>

        <div className="max-h-80 overflow-y-auto divide-y divide-slate-100 rounded-2xl border border-slate-200/80 bg-white">
          {filtered.length === 0 ? (
            <div className="py-10 text-center text-sm text-slate-400">未找到匹配的命令</div>
          ) : (
            filtered.map((cmd, idx) => {
              const disabled = cmd.enabled === false
              const selected = idx === activeIndex
              return (
                <button
                  key={cmd.id}
                  type="button"
                  disabled={disabled}
                  onMouseEnter={() => setActiveIndex(idx)}
                  onClick={() => execute(cmd)}
                  className={`w-full flex items-center justify-between gap-3 px-4 py-2.5 text-left transition-colors ${
                    disabled
                      ? 'opacity-50 cursor-not-allowed'
                      : selected
                        ? 'bg-teal-50/90 text-teal-950'
                        : 'hover:bg-slate-50 text-slate-800'
                  }`}
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-slate-100 text-slate-600">
                        {cmd.category}
                      </span>
                      <span className="text-sm font-medium truncate">{cmd.label}</span>
                    </div>
                    {disabled && cmd.disabledReason && (
                      <div className="text-[11px] text-slate-500 mt-0.5 pl-1">{cmd.disabledReason}</div>
                    )}
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    {cmd.shortcut && (
                      <kbd className="text-[11px] font-mono px-2 py-0.5 rounded-full border border-slate-200 bg-slate-50 text-slate-600">
                        {cmd.shortcut}
                      </kbd>
                    )}
                    {selected && !disabled && <CornerDownLeft className="w-3.5 h-3.5 text-teal-700" />}
                  </div>
                </button>
              )
            })
          )}
        </div>
      </div>
    </Modal>
  )
}
