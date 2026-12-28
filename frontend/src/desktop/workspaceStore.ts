import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../lib/api'
import type { StageType, SubjectType } from '../types'

export type WorkspaceTabKind = 'paper_draft' | 'paper' | 'template' | 'review'

export interface WorkspaceTab {
  key: string
  kind: WorkspaceTabKind
  resourceId: number | string
  subject: SubjectType
  stage?: StageType
  title: string
  layout?: 'a4_single' | 'a4_double' | 'a3_double'
  spacing?: 'writing' | 'compact'
  viewMode?: 'student' | 'key' | 'sheet' | 'spec'
  previewMode?: 'edit' | 'proof'
  selectedIndex?: number
  pageIndex?: number
  zoom?: 'page' | 'width' | number
  scrollY?: number
  revision?: number
  dirty?: boolean
  updatedAt: string
}

export const MAX_WORKSPACE_TABS = 6

export function buildTabKey(
  tenantId: number,
  userId: number,
  kind: WorkspaceTabKind,
  subject: string,
  resourceId: number | string,
): string {
  return `${tenantId}:${userId}:${kind}:${subject}:${resourceId}`
}

function normalizeTab(raw: Record<string, unknown>): WorkspaceTab | null {
  const key = String(raw.key || '').trim()
  const kind = String(raw.kind || '').trim() as WorkspaceTabKind
  if (!key || !['paper_draft', 'paper', 'template', 'review'].includes(kind)) return null
  return {
    key,
    kind,
    resourceId: (raw.resourceId as number | string) ?? 0,
    subject: (String(raw.subject || 'physics') as SubjectType),
    stage: raw.stage ? (String(raw.stage) as StageType) : undefined,
    title: String(raw.title || '未命名文档'),
    layout: (raw.layout as WorkspaceTab['layout']) || undefined,
    spacing: raw.spacing === 'compact' ? 'compact' : raw.spacing === 'writing' ? 'writing' : undefined,
    viewMode: (raw.viewMode as WorkspaceTab['viewMode']) || undefined,
    previewMode: (raw.previewMode as WorkspaceTab['previewMode']) || undefined,
    selectedIndex: Number(raw.selectedIndex || 0),
    pageIndex: Number(raw.pageIndex || 0),
    zoom: (raw.zoom as WorkspaceTab['zoom']) || 'page',
    scrollY: Number(raw.scrollY || 0),
    revision: Number(raw.revision || 0),
    dirty: false,
    updatedAt: String(raw.updatedAt || new Date().toISOString()),
  }
}

function serializeTab(t: WorkspaceTab): Record<string, unknown> {
  return {
    key: t.key,
    kind: t.kind,
    resourceId: t.resourceId,
    subject: t.subject,
    stage: t.stage || '',
    title: t.title.slice(0, 80),
    layout: t.layout || '',
    viewMode: t.viewMode || '',
    selectedIndex: t.selectedIndex ?? 0,
    pageIndex: t.pageIndex ?? 0,
    zoom: t.zoom ?? 'page',
    scrollY: t.scrollY ?? 0,
    revision: t.revision ?? 0,
    updatedAt: t.updatedAt,
  }
}

export function useWorkspaceStore(tenantId: number, userId: number, allowedSubjects: SubjectType[]) {
  const [tabs, setTabs] = useState<WorkspaceTab[]>([])
  const [activeKey, setActiveKey] = useState<string>('')
  const [recentDocs, setRecentDocs] = useState<WorkspaceTab[]>([])
  const [loaded, setLoaded] = useState(false)
  const [overflowCandidate, setOverflowCandidate] = useState<WorkspaceTab | null>(null)
  const saveTimerRef = useRef<number | null>(null)
  const skipNextSyncRef = useRef(true)

  useEffect(() => {
    let alive = true
    skipNextSyncRef.current = true
    setTabs([])
    setActiveKey('')
    setRecentDocs([])
    setLoaded(false)
    api
      .getWorkspaceState()
      .then((res) => {
        if (!alive) return
        const allowedSet = new Set<string>(allowedSubjects)
        const restoredTabs = (res.open_tabs || [])
          .map(normalizeTab)
          .filter((t): t is WorkspaceTab => Boolean(t && allowedSet.has(t.subject)))
          .slice(0, MAX_WORKSPACE_TABS)
        const restoredRecents = (res.recent_docs || [])
          .map(normalizeTab)
          .filter((t): t is WorkspaceTab => Boolean(t && allowedSet.has(t.subject)))
          .slice(0, 20)
        setTabs(restoredTabs)
        setRecentDocs(restoredRecents)
        setActiveKey(
          restoredTabs.some((t) => t.key === res.active_tab_key) ? res.active_tab_key : '',
        )
        setLoaded(true)
      })
      .catch(() => {
        if (alive) setLoaded(true)
      })
    return () => {
      alive = false
    }
  }, [tenantId, userId, allowedSubjects.join(',')])

  useEffect(() => {
    if (!loaded) return
    if (skipNextSyncRef.current) {
      skipNextSyncRef.current = false
      return
    }
    if (saveTimerRef.current) window.clearTimeout(saveTimerRef.current)
    saveTimerRef.current = window.setTimeout(() => {
      void api
        .saveWorkspaceState({
          open_tabs: tabs.map(serializeTab),
          active_tab_key: activeKey,
          recent_docs: recentDocs.map(serializeTab),
        })
        .catch(() => {
          // Non-fatal; workspace preferences sync lazily
        })
    }, 600)
    return () => {
      if (saveTimerRef.current) window.clearTimeout(saveTimerRef.current)
    }
  }, [tabs, activeKey, recentDocs, loaded])

  const upsertRecent = useCallback((doc: WorkspaceTab) => {
    setRecentDocs((prev) => [doc, ...prev.filter((d) => d.key !== doc.key)].slice(0, 20))
  }, [])

  const openOrActivateTab = useCallback(
    (
      spec: Omit<WorkspaceTab, 'key' | 'updatedAt'> & { key?: string },
      options?: { replaceKey?: string },
    ): WorkspaceTab | null => {
      const key = spec.key || buildTabKey(tenantId, userId, spec.kind, spec.subject, spec.resourceId)
      const now = new Date().toISOString()
      const candidate: WorkspaceTab = { ...spec, key, updatedAt: now }
      let activated: WorkspaceTab | null = candidate

      setTabs((prev) => {
        const existing = prev.find((t) => t.key === key)
        if (existing) {
          const merged = { ...existing, title: spec.title || existing.title, revision: spec.revision ?? existing.revision, updatedAt: now }
          activated = merged
          return prev.map((t) => (t.key === key ? merged : t))
        }
        if (options?.replaceKey) {
          const filtered = prev.filter((t) => t.key !== options.replaceKey)
          return [...filtered, candidate].slice(-MAX_WORKSPACE_TABS)
        }
        if (prev.length >= MAX_WORKSPACE_TABS) {
          activated = null
          setOverflowCandidate(candidate)
          return prev
        }
        return [...prev, candidate]
      })

      if (activated) {
        setActiveKey(key)
        upsertRecent(activated)
      }
      return activated
    },
    [tenantId, userId, upsertRecent],
  )

  const updateTabMeta = useCallback((key: string, patch: Partial<WorkspaceTab>) => {
    const now = new Date().toISOString()
    setTabs((prev) =>
      prev.map((t) => (t.key === key ? { ...t, ...patch, updatedAt: now } : t)),
    )
    setRecentDocs((prev) =>
      prev.map((t) => (t.key === key ? { ...t, ...patch, updatedAt: now } : t)),
    )
  }, [])

  const closeTab = useCallback((key: string): WorkspaceTab | null => {
    let nextActive: WorkspaceTab | null = null
    setTabs((prev) => {
      const idx = prev.findIndex((t) => t.key === key)
      if (idx < 0) return prev
      const rest = prev.filter((t) => t.key !== key)
      if (activeKey === key) {
        nextActive = rest[Math.min(idx, rest.length - 1)] || null
        setActiveKey(nextActive?.key || '')
      }
      return rest
    })
    return nextActive
  }, [activeKey])

  const removeResource = useCallback(
    (kind: WorkspaceTabKind, resourceId: number | string) => {
      const targetId = String(resourceId)
      setTabs((prev) => {
        const rest = prev.filter((t) => !(t.kind === kind && String(t.resourceId) === targetId))
        if (rest.length !== prev.length) {
          setActiveKey((cur) => (rest.some((t) => t.key === cur) ? cur : ''))
        }
        return rest
      })
      setRecentDocs((prev) =>
        prev.filter((t) => !(t.kind === kind && String(t.resourceId) === targetId)),
      )
    },
    [],
  )

  const cycleTab = useCallback(
    (delta: 1 | -1): WorkspaceTab | null => {
      if (tabs.length <= 1) return null
      const idx = tabs.findIndex((t) => t.key === activeKey)
      const nextIdx = idx < 0 ? 0 : (idx + delta + tabs.length) % tabs.length
      const target = tabs[nextIdx]
      if (target) setActiveKey(target.key)
      return target || null
    },
    [tabs, activeKey],
  )

  const resolveOverflow = useCallback(
    (closeExistingKey: string) => {
      if (!overflowCandidate) return null
      const candidate = overflowCandidate
      setOverflowCandidate(null)
      return openOrActivateTab(candidate, { replaceKey: closeExistingKey })
    },
    [overflowCandidate, openOrActivateTab],
  )

  const activeTab = tabs.find((t) => t.key === activeKey) || null

  return {
    loaded,
    tabs,
    activeKey,
    activeTab,
    recentDocs,
    overflowCandidate,
    setActiveKey,
    openOrActivateTab,
    updateTabMeta,
    closeTab,
    removeResource,
    cycleTab,
    resolveOverflow,
    dismissOverflow: () => setOverflowCandidate(null),
  }
}
