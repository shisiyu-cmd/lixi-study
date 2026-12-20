import { useEffect } from 'react'

export interface DesktopCommand {
  id: string
  label: string
  category: '文件' | '编辑' | '视图' | '教学' | '工具' | '帮助'
  shortcut?: string
  keywords?: string[]
  enabled?: boolean
  disabledReason?: string
  run: () => void | Promise<void>
}

function isEditableElement(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false
  if (target.isContentEditable) return true
  const tag = target.tagName
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || Boolean(target.closest('[contenteditable="true"]'))
}

function hasOpenModal(): boolean {
  return Boolean(document.querySelector('dialog[open], [role="dialog"][aria-modal="true"]'))
}

/**
 * Single keyboard shortcut dispatcher obeying priority order:
 * System/IME -> Modal -> Editable Input -> Active Task -> Global Workbench Commands.
 */
export function useDesktopKeybindings(
  dispatch: (commandId: string) => void,
  options: { enabled: boolean; onEscape?: () => boolean },
) {
  useEffect(() => {
    if (!options.enabled) return

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.isComposing || e.keyCode === 229) return

      const key = e.key.toLowerCase()
      const ctrl = e.ctrlKey || e.metaKey
      const inInput = isEditableElement(e.target)
      const modalOpen = hasOpenModal()

      // Escape closes highest layer when requested
      if (key === 'escape' && !ctrl && !e.altKey) {
        if (options.onEscape?.()) {
          e.preventDefault()
        }
        return
      }

      if (!ctrl || e.altKey) return

      // Ctrl+K: Command palette works everywhere (even from inputs)
      if (key === 'k' && !e.shiftKey) {
        e.preventDefault()
        dispatch('command.palette')
        return
      }

      // Ctrl+S: Save current document works even while editing a numeric score box
      if (key === 's' && !e.shiftKey) {
        e.preventDefault()
        dispatch('doc.save')
        return
      }

      // Do not steal native text editing / clipboard / modal keys
      if (modalOpen) return
      if (inInput) return

      if (key === 'b' && !e.shiftKey) {
        e.preventDefault()
        dispatch('sidebar.toggle')
      } else if (key === 'n' && !e.shiftKey) {
        e.preventDefault()
        dispatch('paper.new')
      } else if (key === 'o' && !e.shiftKey) {
        e.preventDefault()
        dispatch('workspace.recent')
      } else if (key === 'p' && !e.shiftKey) {
        e.preventDefault()
        dispatch('doc.print')
      } else if (key === 'w' && !e.shiftKey) {
        e.preventDefault()
        dispatch('tab.close')
      } else if (key === 'tab') {
        e.preventDefault()
        dispatch(e.shiftKey ? 'tab.prev' : 'tab.next')
      } else if (key === 'z' && !e.shiftKey) {
        e.preventDefault()
        dispatch('edit.undo')
      } else if (key === 'y' || (key === 'z' && e.shiftKey)) {
        e.preventDefault()
        dispatch('edit.redo')
      }
    }

    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [dispatch, options.enabled, options.onEscape])
}
