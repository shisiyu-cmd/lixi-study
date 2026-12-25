import { useEffect, useMemo, useState } from 'react'
import type { KP, KnowledgeCardData } from '../exam-studio/models'
import { useData } from '../shared/useData'
import { action, api } from '../../lib/api'
import { SUBJECT_META, type StageType, type SubjectType, type TextbookExperiment } from '../../types'

interface AIVariantResult {
  node: number
  code: string
  name: string
  tier: string
  stem: string
  unit: string
  choices: string[]
  key: string
  solution: string
  rubric: { name: string; points: number }[]
  verified: boolean
  verify_expr?: string
  sandbox_checks?: string[]
  provider: string
  figure_svg?: string
  figure_caption?: string
}

export function useKnowledgeLibrary() {
  const [stage, setStage] = useState<StageType>('senior')
  const [sub, setSub] = useState<SubjectType>('physics')
  const [q, setQ] = useState('')
  const [book, setBook] = useState(6)
  const [moduleFilter, setModuleFilter] = useState<string>('')
  const [onlyTiered, setOnlyTiered] = useState(false)
  const [sortBy, setSortBy] = useState<'book' | 'freq'>('book')
  const [rightTab, setRightTab] = useState<
    'card' | 'examples' | 'confusion' | 'experiments' | 'variant' | 'graph'
  >('card')
  const [nonce, setNonce] = useState(0)
  const [selectedId, setSelectedId] = useState<number>(0)
  const [collapsedBooks, setCollapsedBooks] = useState<Set<string>>(new Set())
  const [collapsedChapters, setCollapsedChapters] = useState<Set<string>>(new Set())
  const [cardDetail, setCardDetail] = useState<{ nodeId: number; card: KnowledgeCardData | null } | null>(
    null,
  )
  const [experiments, setExperiments] = useState<TextbookExperiment[]>([])
  const [expLoading, setExpLoading] = useState(false)
  const [expErr, setExpErr] = useState('')
  const [activeExpId, setActiveExpId] = useState<number | null>(null)

  // Distillation modal state
  const [distillOpen, setDistillOpen] = useState(false)
  const [tbBook, setTbBook] = useState('')
  const [secTitle, setSecTitle] = useState('')
  const [rawText, setRawText] = useState('')
  const [distillBusy, setDistillBusy] = useState(false)
  const [distillMsg, setDistillMsg] = useState('')
  const [pendingDistillJob, setPendingDistillJob] = useState<{ id: number; target_agent_name: string; prompt: string } | null>(null)

  // AI verified variant generator state
  const [variantTier, setVariantTier] = useState<'basic' | 'medium' | 'hard'>('medium')
  const [variantChoice, setVariantChoice] = useState(false)
  const [variantBusy, setVariantBusy] = useState(false)
  const [variant, setVariant] = useState<AIVariantResult | null>(null)
  const [variantErr, setVariantErr] = useState('')
  const [pendingVariantJob, setPendingVariantJob] = useState<{ id: number; target_agent_name: string; prompt: string } | null>(null)

  const { data, error } = useData<KP[]>(
    '/catalog?stage=' + stage + '&subject=' + sub + '&book=' + book + '&q=' + encodeURIComponent(q),
    nonce,
  )

  // Reset module filter & tree collapse when switching stage/subject
  useEffect(() => {
    setModuleFilter('')
    setCollapsedBooks(new Set())
    setCollapsedChapters(new Set())
    setRightTab('card')
  }, [stage, sub])

  const allModules = useMemo(() => {
    const s = new Set<string>()
    for (const n of data || []) {
      if (n.module) s.add(n.module)
    }
    return Array.from(s)
  }, [data])

  const filteredData = useMemo(() => {
    let list = data || []
    if (moduleFilter) list = list.filter((n) => n.module === moduleFilter)
    if (onlyTiered) list = list.filter((n) => (n.tiers?.length || 0) > 1)
    if (sortBy === 'freq' && !q.trim()) {
      list = [...list].sort((a, b) => (b.card?.exam_frequency || 0) - (a.card?.exam_frequency || 0))
    }
    return list
  }, [data, moduleFilter, onlyTiered, sortBy, q])

  useEffect(() => {
    if (filteredData.length > 0) {
      if (!filteredData.some((n) => n.id === selectedId)) {
        setSelectedId(filteredData[0].id)
      }
    } else {
      setSelectedId(0)
    }
  }, [filteredData, selectedId])

  useEffect(() => {
    setVariant(null)
    setVariantErr('')
    setActiveExpId(null)
  }, [selectedId])

  const activeNode = useMemo(
    () => filteredData.find((n) => n.id === selectedId) || filteredData[0] || null,
    [filteredData, selectedId],
  )

  const activeCard: KnowledgeCardData | null =
    cardDetail && activeNode && cardDetail.nodeId === activeNode.id
      ? cardDetail.card
      : activeNode?.card || null

  // Fetch full Phase-4 card detail (worked examples + confusion table + 4-level path)
  useEffect(() => {
    const nodeId = activeNode?.id || 0
    if (!nodeId) {
      setCardDetail(null)
      return
    }
    let cancelled = false
    api
      .getKnowledgeCard(nodeId)
      .then((res) => {
        if (!cancelled) setCardDetail({ nodeId, card: res.card })
      })
      .catch(() => {
        /* graceful fallback to catalog card */
      })
    return () => {
      cancelled = true
    }
  }, [activeNode?.id, nonce])

  // Fetch textbook mandatory experiment library for current stage/subject
  useEffect(() => {
    let cancelled = false
    setExpLoading(true)
    setExpErr('')
    api
      .getKnowledgeExperiments(stage, sub)
      .then((res) => {
        if (!cancelled) setExperiments(res.items || [])
      })
      .catch((e: unknown) => {
        if (!cancelled) {
          setExperiments([])
          setExpErr(e instanceof Error ? e.message : '实验专题加载失败')
        }
      })
      .finally(() => {
        if (!cancelled) setExpLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [stage, sub, nonce])

  // Four-level PEP textbook directory tree: stage+subject / book / chapter / section
  const textbookTree = useMemo(() => {
    const books = new Map<
      string,
      {
        key: string
        bookNo: number
        title: string
        chapters: Map<
          string,
          {
            key: string
            name: string
            sections: Map<string, { key: string; name: string; nodes: KP[] }>
            count: number
          }
        >
        count: number
      }
    >()
    for (const item of filteredData) {
      const parts = (item.card?.textbook_tree_path || '').split('/').filter(Boolean)
      const bookTitle = parts[1] || item.card?.textbook_book || item.book_title || `第 ${item.book} 册`
      const chapterName = parts[2] || item.card?.section_title || item.chapter || item.module || '教材专题'
      const sectionName = parts[3] || item.name
      const bookKey = `${bookTitle}`
      let book = books.get(bookKey)
      if (!book) {
        book = {
          key: bookKey,
          bookNo: item.book,
          title: bookTitle,
          chapters: new Map(),
          count: 0,
        }
        books.set(bookKey, book)
      }
      book.count += 1
      const chapterKey = `${bookKey} / ${chapterName}`
      let chapter = book.chapters.get(chapterName)
      if (!chapter) {
        chapter = { key: chapterKey, name: chapterName, sections: new Map(), count: 0 }
        book.chapters.set(chapterName, chapter)
      }
      chapter.count += 1
      const sectionKey = `${chapterKey} / ${sectionName}`
      let section = chapter.sections.get(sectionName)
      if (!section) {
        section = { key: sectionKey, name: sectionName, nodes: [] }
        chapter.sections.set(sectionName, section)
      }
      section.nodes.push(item)
    }
    const list = Array.from(books.values()).sort((a, b) => a.bookNo - b.bookNo)
    if (q.trim()) list.sort((a, b) => b.count - a.count)
    return list.map((b) => ({
      ...b,
      chapters: Array.from(b.chapters.values()).map((ch) => ({
        ...ch,
        sections: Array.from(ch.sections.values()).map((sec) => ({
          ...sec,
          nodes: [...sec.nodes].sort((x, y) => x.code.localeCompare(y.code)),
        })),
      })),
    }))
  }, [filteredData, q])

  function toggleBook(key: string) {
    setCollapsedBooks((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  }

  function toggleChapter(key: string) {
    setCollapsedChapters((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  }

  const experimentForActive = useMemo(
    () => experiments.find((e) => e.node_code === activeNode?.code) || null,
    [experiments, activeNode?.code],
  )
  const activeExperiment = useMemo(() => {
    if (activeExpId != null) {
      const picked = experiments.find((e) => e.id === activeExpId)
      if (picked) return picked
    }
    return experimentForActive || experiments[0] || null
  }, [activeExpId, experiments, experimentForActive])

  const distilledCount = useMemo(() => (data || []).filter((n) => Boolean(n.card)).length, [data])
  const tieredCount = useMemo(() => (data || []).filter((n) => (n.tiers?.length || 0) > 1).length, [data])

  function openDistillForActive() {
    if (activeNode) {
      setTbBook(
        activeNode.card?.textbook_book ||
          `人教版${stage === 'senior' ? '高中' : '初中'}${SUBJECT_META[sub].label} · ${activeNode.book_title || `第 ${activeNode.book} 册`}`,
      )
      setSecTitle(activeNode.card?.section_title || activeNode.chapter)
    }
    setDistillMsg('')
    setDistillOpen(true)
  }

  useEffect(() => {
    if (!pendingDistillJob) return
    let alive = true
    const timer = window.setInterval(async () => {
      try {
        const j = await api.getAgentJob(pendingDistillJob.id)
        if (!alive) return
        if (j.status === 'completed') {
          setPendingDistillJob(null)
          setNonce((x) => x + 1)
        } else if (j.status === 'cancelled') {
          setPendingDistillJob(null)
        }
      } catch {
        // ignore
      }
    }, 2500)
    return () => {
      alive = false
      window.clearInterval(timer)
    }
  }, [pendingDistillJob?.id])

  useEffect(() => {
    if (!pendingVariantJob) return
    let alive = true
    const timer = window.setInterval(async () => {
      try {
        const j = await api.getAgentJob(pendingVariantJob.id)
        if (!alive) return
        if (j.status === 'completed' && j.result && (j.result as { variant?: AIVariantResult }).variant) {
          setVariant((j.result as { variant: AIVariantResult }).variant)
          setPendingVariantJob(null)
        } else if (j.status === 'cancelled') {
          setPendingVariantJob(null)
        }
      } catch {
        // ignore
      }
    }, 2500)
    return () => {
      alive = false
      window.clearInterval(timer)
    }
  }, [pendingVariantJob?.id])

  async function submitDistill(e: React.FormEvent) {
    e.preventDefault()
    if (!activeNode || rawText.trim().length < 10) return
    setDistillBusy(true)
    setDistillMsg('')
    try {
      const res = await action<{
        agent_queued?: boolean
        agent_job?: { id: number; target_agent_name: string; prompt: string }
      }>('/knowledge/distill', {
        node_id: activeNode.id,
        textbook_book: tbBook.trim(),
        section_title: secTitle.trim() || activeNode.chapter,
        raw_text: rawText.trim(),
      })
      setRawText('')
      setDistillOpen(false)
      if (res?.agent_queued && res.agent_job) {
        setPendingDistillJob(res.agent_job)
        window.dispatchEvent(new CustomEvent('lixi:agent-job-created'))
      } else {
        setNonce((x) => x + 1)
      }
    } catch (err) {
      setDistillMsg((err as Error).message)
    } finally {
      setDistillBusy(false)
    }
  }

  async function generateAIVariant() {
    if (!activeNode) return
    setVariantBusy(true)
    setVariantErr('')
    try {
      const res = await action<
        AIVariantResult & {
          agent_queued?: boolean
          agent_job?: { id: number; target_agent_name: string; prompt: string }
        }
      >('/papers/ai-variant', {
        node_id: activeNode.id,
        tier: variantTier,
        choice: variantChoice,
      })
      setVariant(res)
      if (res.agent_queued && res.agent_job) {
        setPendingVariantJob(res.agent_job)
        window.dispatchEvent(new CustomEvent('lixi:agent-job-created'))
      }
    } catch (err) {
      setVariantErr((err as Error).message)
    } finally {
      setVariantBusy(false)
    }
  }

  const sm = SUBJECT_META[sub]

  return {
    data,
    error,
    stage,
    setStage,
    sub,
    setSub,
    q,
    setQ,
    book,
    setBook,
    moduleFilter,
    setModuleFilter,
    onlyTiered,
    setOnlyTiered,
    sortBy,
    setSortBy,
    rightTab,
    setRightTab,
    setSelectedId,
    collapsedBooks,
    collapsedChapters,
    experiments,
    expLoading,
    expErr,
    setActiveExpId,
    distillOpen,
    setDistillOpen,
    tbBook,
    setTbBook,
    secTitle,
    setSecTitle,
    rawText,
    setRawText,
    distillBusy,
    distillMsg,
    pendingDistillJob,
    setPendingDistillJob,
    variantTier,
    setVariantTier,
    variantChoice,
    setVariantChoice,
    variantBusy,
    variant,
    variantErr,
    pendingVariantJob,
    setPendingVariantJob,
    allModules,
    filteredData,
    activeNode,
    activeCard,
    textbookTree,
    toggleBook,
    toggleChapter,
    activeExperiment,
    distilledCount,
    tieredCount,
    openDistillForActive,
    submitDistill,
    generateAIVariant,
    sm,
  }
}

export type LibraryModel = ReturnType<typeof useKnowledgeLibrary>
export type SelectedModel = Omit<LibraryModel, 'activeNode'> & { activeNode: KP }
