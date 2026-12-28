import { useEffect, useState } from 'react'

export const DESKTOP_PROTOCOL = 'lixi-desktop-v1'

export interface DesktopCapabilities {
  nativeMenu: boolean
  closeNegotiation: boolean
  downloadEvents: boolean
  registeredFileOpen: boolean
  presentationWindow: boolean
  windowMemory: boolean
  inAppUpdater?: boolean
}

export interface HostShellInfo {
  connected: boolean
  version: number
  uncleanShutdown: boolean
  screenCount: number
  capabilities: DesktopCapabilities
}

export interface ExportHistoryItem {
  id: string
  downloadId?: string
  fileName: string
  kind: string
  layout?: string
  spacing?: string
  paperId?: number
  paperMode?: string
  paperTitle?: string
  state: 'started' | 'completed' | 'cancelled' | 'interrupted' | 'missing'
  reason?: string
  timestamp: number
}

export interface PresentationSlidePayload {
  cleared?: boolean
  title?: string
  subtitle?: string
  questionLabel?: string
  stem?: string
  figureSvg?: string
  figureCaption?: string
  choices?: string[]
  subQuestions?: { label: string; prompt: string }[]
  revealedHints?: string[]
}

export interface EditorHostState {
  authenticated: boolean
  isTeacher: boolean
  canSave: boolean
  canPrint: boolean
  canUndo: boolean
  canRedo: boolean
  canPresent: boolean
  title?: string
}

interface WebView2Bridge {
  postMessage: (message: unknown) => void
  addEventListener: (event: 'message', listener: (ev: { data: unknown }) => void) => void
  removeEventListener: (event: 'message', listener: (ev: { data: unknown }) => void) => void
}

declare global {
  interface Window {
    chrome?: {
      webview?: WebView2Bridge
    }
  }
}

const DEFAULT_CAPS: DesktopCapabilities = {
  nativeMenu: false,
  closeNegotiation: false,
  downloadEvents: false,
  registeredFileOpen: false,
  presentationWindow: false,
  windowMemory: false,
  inAppUpdater: false,
}

let shellInfo: HostShellInfo = {
  connected: false,
  version: 0,
  uncleanShutdown: false,
  screenCount: 1,
  capabilities: { ...DEFAULT_CAPS },
}

let initialized = false
let presentationWindowOpen = false
let exportHistory: ExportHistoryItem[] = []

type Listener<T> = (payload: T) => void

const commandListeners = new Set<Listener<string>>()
const closeRequestListeners = new Set<Listener<string>>()
const downloadListeners = new Set<Listener<{ downloadId: string; state: ExportHistoryItem['state']; fileName: string; reason?: string }>>()
const shellListeners = new Set<Listener<HostShellInfo>>()
const presentationListeners = new Set<Listener<{ open: boolean; screenCount?: number }>>()
const exportHistoryListeners = new Set<Listener<ExportHistoryItem[]>>()

let pendingDownloadMeta: {
  kind: string
  layout?: string
  spacing?: string
  paperId?: number
  paperMode?: string
  paperTitle?: string
  fileName: string
  at: number
} | null = null

export function hasNativeWebView(): boolean {
  return typeof window !== 'undefined' && Boolean(window.chrome?.webview?.postMessage)
}

export function getHostShellInfo(): HostShellInfo {
  return shellInfo
}

export function isPresentationWindowOpen(): boolean {
  return presentationWindowOpen
}

export function postDesktopMessage(payload: Record<string, unknown>): boolean {
  const wv = typeof window !== 'undefined' ? window.chrome?.webview : undefined
  if (!wv?.postMessage) return false
  try {
    wv.postMessage({ protocol: DESKTOP_PROTOCOL, ...payload })
    return true
  } catch {
    return false
  }
}

export function requestRelaunchUpdated(): boolean {
  return postDesktopMessage({ type: 'app.relaunch_updated' })
}

function emitExportHistory() {
  const snapshot = [...exportHistory]
  exportHistoryListeners.forEach((fn) => fn(snapshot))
}

export function markPendingDownload(meta: {
  kind: string
  layout?: string
  spacing?: string
  paperId?: number
  paperMode?: string
  paperTitle?: string
  fileName: string
}) {
  pendingDownloadMeta = { ...meta, at: Date.now() }
}

export function recordWebExport(item: Omit<ExportHistoryItem, 'id' | 'timestamp'>) {
  exportHistory = [
    {
      ...item,
      id: 'exp-' + Date.now() + '-' + Math.random().toString(36).slice(2, 7),
      timestamp: Date.now(),
    },
    ...exportHistory,
  ].slice(0, 40)
  emitExportHistory()
}

export function clearExportHistory() {
  exportHistory = []
  emitExportHistory()
}

export function getExportHistory(): ExportHistoryItem[] {
  return [...exportHistory]
}

export function useExportHistory(): ExportHistoryItem[] {
  const [items, setItems] = useState<ExportHistoryItem[]>(() => getExportHistory())
  useEffect(() => {
    const fn = (next: ExportHistoryItem[]) => setItems(next)
    exportHistoryListeners.add(fn)
    return () => {
      exportHistoryListeners.delete(fn)
    }
  }, [])
  return items
}

export function useDesktopShell(): HostShellInfo {
  const [info, setInfo] = useState<HostShellInfo>(() => getHostShellInfo())
  useEffect(() => {
    initDesktopBridge()
    const fn = (next: HostShellInfo) => setInfo(next)
    shellListeners.add(fn)
    return () => {
      shellListeners.delete(fn)
    }
  }, [])
  return info
}

export function initDesktopBridge(): void {
  if (initialized || !hasNativeWebView()) return
  initialized = true
  const wv = window.chrome!.webview!
  wv.addEventListener('message', (ev) => {
    let data: Record<string, unknown> | null = null
    if (typeof ev.data === 'string') {
      try {
        data = JSON.parse(ev.data) as Record<string, unknown>
      } catch {
        return
      }
    } else if (ev.data && typeof ev.data === 'object') {
      data = ev.data as Record<string, unknown>
    }
    if (!data || data.protocol !== DESKTOP_PROTOCOL) return

    const type = String(data.type || '')
    if (type === 'shell.ready') {
      const caps = (data.capabilities as Partial<DesktopCapabilities>) || {}
      shellInfo = {
        connected: true,
        version: Number(data.version || 1),
        uncleanShutdown: Boolean(data.uncleanShutdown),
        screenCount: Number(data.screenCount || 1),
        capabilities: { ...DEFAULT_CAPS, ...caps },
      }
      shellListeners.forEach((fn) => fn(shellInfo))
      return
    }
    if (type === 'command.invoke' && typeof data.command === 'string') {
      commandListeners.forEach((fn) => fn(data!.command as string))
      return
    }
    if (type === 'close.request' && typeof data.requestId === 'string') {
      closeRequestListeners.forEach((fn) => fn(data!.requestId as string))
      return
    }
    if (type === 'presentation.state') {
      presentationWindowOpen = Boolean(data.open)
      presentationListeners.forEach((fn) =>
        fn({ open: presentationWindowOpen, screenCount: Number(data!.screenCount || shellInfo.screenCount) }),
      )
      return
    }
    if (type === 'download.state') {
      const downloadId = String(data.downloadId || '')
      const state = String(data.state || 'started') as ExportHistoryItem['state']
      const fileName = String(data.fileName || '')
      const reason = data.reason ? String(data.reason) : undefined
      const meta =
        pendingDownloadMeta && Date.now() - pendingDownloadMeta.at < 30000 ? pendingDownloadMeta : null
      const existingIdx = exportHistory.findIndex((it) => it.downloadId === downloadId)
      if (existingIdx >= 0) {
        exportHistory = exportHistory.map((it, idx) =>
          idx === existingIdx ? { ...it, state, fileName: fileName || it.fileName, reason } : it,
        )
      } else {
        exportHistory = [
          {
            id: downloadId || 'dl-' + Date.now(),
            downloadId,
            fileName: fileName || meta?.fileName || '导出文件',
            kind: meta?.kind || 'file',
            layout: meta?.layout,
            spacing: meta?.spacing,
            paperId: meta?.paperId,
            paperMode: meta?.paperMode,
            paperTitle: meta?.paperTitle,
            state,
            reason,
            timestamp: Date.now(),
          },
          ...exportHistory,
        ].slice(0, 40)
      }
      if (state === 'completed' || state === 'cancelled' || state === 'interrupted') {
        pendingDownloadMeta = null
      }
      emitExportHistory()
      downloadListeners.forEach((fn) => fn({ downloadId, state, fileName, reason }))
    }
  })
  postDesktopMessage({ type: 'shell.ready' })
}

export function onDesktopCommand(fn: Listener<string>): () => void {
  commandListeners.add(fn)
  return () => commandListeners.delete(fn)
}

export function onCloseRequest(fn: Listener<string>): () => void {
  closeRequestListeners.add(fn)
  return () => closeRequestListeners.delete(fn)
}

export function onDownloadState(
  fn: Listener<{ downloadId: string; state: ExportHistoryItem['state']; fileName: string; reason?: string }>,
): () => void {
  downloadListeners.add(fn)
  return () => downloadListeners.delete(fn)
}

export function onPresentationState(fn: Listener<{ open: boolean; screenCount?: number }>): () => void {
  presentationListeners.add(fn)
  return () => presentationListeners.delete(fn)
}

export function sendCloseResult(requestId: string, action: 'allow' | 'wait' | 'cancel'): void {
  postDesktopMessage({ type: 'close.result', requestId, action })
}

export function syncEditorState(state: EditorHostState): void {
  postDesktopMessage({ type: 'editor.state', ...state })
}

export function openRegisteredFile(downloadId: string): boolean {
  return postDesktopMessage({ type: 'file.open', downloadId })
}

export function revealRegisteredFile(downloadId: string): boolean {
  return postDesktopMessage({ type: 'file.reveal', downloadId })
}

export function syncPresentationSlide(slide: PresentationSlidePayload): boolean {
  return postDesktopMessage({ type: 'presentation.sync', slide })
}

export function closePresentationWindow(): boolean {
  presentationWindowOpen = false
  return postDesktopMessage({ type: 'presentation.close' })
}

export function requestServiceRestart(): boolean {
  return postDesktopMessage({ type: 'service.restart' })
}
