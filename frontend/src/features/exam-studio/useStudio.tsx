import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { submitEntry } from '../../components/Answers'
import { registerDirtySource, notifyDirtyChange } from '../../desktop/leaveGuard'
import { action, api, ApiError, download } from '../../lib/api'
import { type StageType, type SubmissionDetail } from '../../types'

import {
  bookTitleOf,
  type ExamBlueprint,
  type KP,
  type Paper,
  type PaperFormat,
  type PaperItem,
  type PaperPlanResponse,
  type ReplaceMode,
  type StudioProps,
} from '../exam-studio/models'
import { useData } from '../shared/useData'
import type { PracticePoint } from './WeakPointPicker'
import { paperPath } from './paperSpecs'

export function useStudio({
  role,
  subject,
  students,
  classes = [],
  focus,
  focusStage,
  focusStudent,
  onlyTasks,
  initialPaper,
  onPaperOpened,
  onClearPreview,
}: StudioProps) {
  const teacher = role === 'teacher',
    student = role === 'student'
  const [draftStage, setDraftStage] = useState<StageType>(initialPaper?.stage || focusStage || 'senior')
  const [mode, modeSet] = useState(
    initialPaper?.mode === 'draft' || (teacher && !students.some((s) => !focusStage || s.stage === focusStage))
      ? 'draft'
      : 'single',
  ),
    [id, select] = useState(
      (teacher && initialPaper?.mode === 'single' ? initialPaper.student_id : null)
        ?? focusStudent?.id ?? (focusStage ? students.find((s) => s.stage === focusStage)?.id : undefined) ?? students[0]?.id,
    ),
    [cid, setClass] = useState(
      (focusStage ? classes.find((c) => c.stage === focusStage)?.id : undefined) || classes[0]?.id,
    )
  const [weakPractice, setWeakPractice] = useState(Boolean(teacher && !initialPaper && focusStudent?.weak))
  const [practicePurpose, setPracticePurpose] = useState<'auto' | 'consolidation' | 'transfer' | 'error_retest'>('auto')
  const [pointVersion, refreshPoints] = useState(0)
  const [count, size] = useState(student || weakPractice ? 3 : 5),
    [target, setTarget] = useState(65),
    [bookFrom, setBookFromRaw] = useState(1),
    [book, setBookRaw] = useState(6)
  const [selectedNodeIds, setSelectedNodeIds] = useState<number[]>(focus ? [focus] : []),
    [planData, setPlanData] = useState<PaperPlanResponse | null>(null),
    [planLoading, setPlanLoading] = useState(false),
    [planError, setPlanError] = useState(''),
    [planDirty, setPlanDirty] = useState(false),
    [planSeed, setPlanSeed] = useState(0),
    [paperFormat, setPaperFormat] = useState<PaperFormat>(focus ? 'all_blank' : 'exam_mix'),
    [choiceCount, setChoiceCount] = useState(7),
    [blankCount, setBlankCount] = useState(2),
    [essayCount, setEssayCount] = useState(3),
    [total, points] = useState(weakPractice ? 0 : 100),
    [blueprint, setBlueprint] = useState(''),
    [useAiVariants, setUseAiVariants] = useState(false),
    [useTeacherBank, setUseTeacherBank] = useState(true),
    [useOpenBank, setUseOpenBank] = useState(false),
    [includeInnovation, setIncludeInnovation] = useState(!weakPractice),
    [innovationRatio, setInnovationRatio] = useState(20),
    [preflight, setPreflight] = useState<{
      paper_id: number
      item_count: number
      duplicate_count: number
      duplicate_indices: number[]
      innovation_count: number
      innovation_ratio: number
      figure_count: number
      avg_reading_chars: number
      health_score: number
      warnings: string[]
    } | null>(null),
    [stepChecks, setStepChecks] = useState<
      Record<
        number,
        {
          busy?: boolean
          error?: string
          auto_graded?: boolean
          earned_score?: number | null
          max_score?: number
          student_steps_summary?: string
          coaching_tip?: string
          hits?: { name: string; points: number; status: 'hit' | 'partial' | 'miss' | 'pending'; evidence: string }[]
        }
      >
    >({})
  const node = selectedNodeIds.length === 1 ? selectedNodeIds[0] : 0
  const pick = (nid: number) => {
    setWeakPractice(false)
    setSelectedNodeIds(nid ? [nid] : [])
  }
  const setBookFrom = (next: number) => {
    const clamped = Math.max(1, Math.min(6, next))
    setBookFromRaw(clamped)
    if (clamped > book) setBookRaw(clamped)
  }
  const progress = (next: number) => {
    const clamped = Math.max(1, Math.min(6, next))
    setBookRaw(clamped)
    if (clamped < bookFrom) setBookFromRaw(clamped)
  }
  // Teacher entries remount with their original context. A fresh roster array must never
  // silently switch the recipient back to the first student in the same stage.
  useEffect(() => {
    if (!teacher && focus) pick(focus)
  }, [teacher, focus])
  const [v, reload] = useState(0),
    [msg, notify] = useState(''),
    [busy, wait] = useState(false)
  const [opened, open] = useState<Paper | undefined>(initialPaper),
    [answers, fill] = useState<string[]>(initialPaper?.items.map(() => '') || []),
    [attachments, attach] = useState<File[]>([]),
    [result, show] = useState<SubmissionDetail>()
  const [undoStack, setUndoStack] = useState<PaperItem[][]>([])
  const [redoStack, setRedoStack] = useState<PaperItem[][]>([])
  const [agentBridge, setAgentBridge] = useState<{
    ai_execution_mode: 'agent_first' | 'agent_only' | 'api_first'
    preferred_agent: string
    preferred_agent_name: string
    raw_preferred_agent: string
    reasoning_agent: string
    agent_catalog: { id: string; name: string }[]
  }>({
    ai_execution_mode: 'agent_first',
    preferred_agent: 'antigravity',
    preferred_agent_name: 'Antigravity',
    raw_preferred_agent: 'antigravity',
    reasoning_agent: '',
    agent_catalog: [],
  })
  const [paperAgentJobs, setPaperAgentJobs] = useState<Awaited<ReturnType<typeof api.listAgentJobs>>>([])
  const trackedActiveJobIdsRef = useRef<Set<number>>(new Set())
  const [saveStatus, setSaveStatus] = useState<{ state: 'saved' | 'dirty' | 'saving' | 'error'; detail: string }>({
    state: 'saved',
    detail: '当前已保存',
  })
  const [conflictMsg, setConflictMsg] = useState('')
  const lastEditRef = useRef<((mustSucceed: boolean) => Promise<void>) | null>(null)
  const busyRef = useRef(false)
  const saveStatusRef = useRef(saveStatus.state)
  saveStatusRef.current = saveStatus.state
  const setBusySync = (next: boolean) => {
    busyRef.current = next
    wait(next)
    notifyDirtyChange()
  }
  const updateSaveStatus = (next: { state: 'saved' | 'dirty' | 'saving' | 'error'; detail: string }) => {
    saveStatusRef.current = next.state
    setSaveStatus(next)
    notifyDirtyChange()
  }
  useEffect(() => {
    busyRef.current = busy
    notifyDirtyChange()
  }, [busy])
  useEffect(() => {
    if (!teacher) return
    return registerDirtySource({
      id: 'exam-studio',
      label: opened ? `试卷《${opened.title}》` : '智能出卷',
      isDirty: () => saveStatusRef.current === 'error' || saveStatusRef.current === 'dirty',
      isBusy: () => busyRef.current,
      save: async () => {
        if (lastEditRef.current && saveStatusRef.current === 'error') {
          try {
            await lastEditRef.current(true)
            const current: string = saveStatusRef.current
            return current === 'saved' && !busyRef.current
          } catch {
            return false
          }
        }
        return saveStatusRef.current === 'saved' && !busyRef.current
      },
    })
  }, [teacher, opened?.id, opened?.title])
  useEffect(() => {
    if (initialPaper && (!opened || opened.id !== initialPaper.id || opened.mode !== initialPaper.mode
      || opened.revision !== initialPaper.revision)) {
      syncRecipient(initialPaper)
      open(initialPaper)
      fill(initialPaper.items.map(() => ''))
      setUndoStack([])
      setRedoStack([])
      setConflictMsg('')
      setSaveStatus({
        state: 'saved',
        detail: `已加载《${initialPaper.title}》${initialPaper.revision ? ` v${initialPaper.revision}` : ''}`,
      })
    }
  }, [initialPaper?.id, initialPaper?.mode, initialPaper?.revision])
  const draft = teacher && mode === 'draft'
  const single = mode === 'single'
  const stage = draft ? draftStage : single ? students.find((s) => s.id === id)?.stage : classes.find((c) => c.id === cid)?.stage
  const recipient = single ? students.find((s) => s.id === id) : undefined
  const pointQuery = useData<PracticePoint[]>(
    teacher && recipient ? '/students/' + recipient.id + '/practice-points?subject=' + subject : null,
    pointVersion,
  )
  const chooseWeakPoints = (ids: number[]) => {
    if (!weakPractice) {
      setWeakPractice(true)
      setBlueprint('')
      if (paperFormat === 'exam_mix' || blueprint) {
        setPaperFormat('all_blank')
        size(3)
        setTarget(65)
        points(0)
      }
      setIncludeInnovation(false)
      setBookFromRaw(1)
      setBookRaw(6)
    }
    setCreateError('')
    setSelectedNodeIds(ids)
  }
  const [sentCount, setSentCount] = useState(0)
  const [createError, setCreateError] = useState('')
  const [previewSequence, showPreview] = useState(0)
  const { data: fullCatalog, error } = useData<KP[]>(
    onlyTasks ? null : '/catalog?stage=' + (stage || 'senior') + '&subject=' + subject + '&book=6',
  )
  const availableBooks = useMemo(() => {
    const map = new Map<number, string>()
    for (const k of fullCatalog || []) {
      if (!map.has(k.book)) map.set(k.book, k.book_title || bookTitleOf(stage || 'senior', subject, k.book))
    }
    return Array.from(map.entries())
      .sort((a, b) => a[0] - b[0])
      .map(([b, title]) => ({ book: b, title }))
  }, [fullCatalog, stage, subject])
  const catalog = useMemo(() => {
    if (!fullCatalog) return undefined
    return [...fullCatalog]
      .filter((k) => k.book >= bookFrom && k.book <= book)
      .sort((a, b) => a.book - b.book || (a.difficulty ?? 3) - (b.difficulty ?? 3) || a.code.localeCompare(b.code))
  }, [fullCatalog, bookFrom, book])
  useEffect(() => {
    if (!catalog || weakPractice) return
    const valid = new Set(catalog.map((k) => k.id))
    setSelectedNodeIds((prev) => {
      const next = prev.filter((nid) => valid.has(nid))
      return next.length === prev.length ? prev : next
    })
  }, [catalog, weakPractice])
  const addNodeId = (nid: number) => {
    if (!nid || !catalog) return
    const byId = new Map(catalog.map((k) => [k.id, k]))
    setSelectedNodeIds((prev) => {
      if (prev.includes(nid)) return prev
      const next = [...prev, nid].sort((a, b) => {
        const ka = byId.get(a)
        const kb = byId.get(b)
        return (
          (ka?.book ?? 9) - (kb?.book ?? 9) ||
          (ka?.difficulty ?? 3) - (kb?.difficulty ?? 3) ||
          (ka?.code || '').localeCompare(kb?.code || '')
        )
      })
      return next
    })
  }
  const removeNodeId = (nid: number) => setSelectedNodeIds((prev) => prev.filter((x) => x !== nid))
  const clearNodeIds = () => pick(0)
  const { data: blueprints, error: blueprintError } = useData<ExamBlueprint[]>(
    teacher ? '/blueprints?stage=' + (stage || 'senior') + '&subject=' + subject : null,
  )
  useEffect(() => {
    if (teacher && paperFormat === 'exam_mix' && !blueprint && blueprints?.length) {
      const defBp =
        blueprints.find((b) => b.stage !== 'all' && b.paper_format === 'exam_mix') || blueprints[0]
      if (defBp) {
        setBlueprint(defBp.id)
        size(defBp.count)
        setTarget(defBp.target_p)
        points(defBp.total_score)
        setChoiceCount(defBp.choice_count ?? 6)
        setBlankCount(defBp.blank_count ?? 3)
        setEssayCount(defBp.essay_count ?? 3)
      }
    }
  }, [teacher, paperFormat, blueprint, focus, blueprints])
  useEffect(() => {
    setBlueprint('')
    setBookFromRaw(1)
    setBookRaw(6)
    setPlanData(null)
    if (!focus || (focusStage && stage !== focusStage)) {
      pick(0)
    }
  }, [stage, subject])
  const showTaskList = !student || onlyTasks
  const taskPath = draft
    ? '/paper-drafts?subject=' + subject + '&stage=' + stage
    : '/papers?subject=' + subject + (teacher ? '' : '&student_id=' + id)
  const tasks = useData<Paper[]>(
    showTaskList ? taskPath : null,
    v,
  )
  useEffect(() => {
    if (!teacher || !opened?.id) {
      setPreflight(null)
      return
    }
    let alive = true
    api
      .preflightCheckPaper(opened.id, 30, opened.mode === 'draft')
      .then((res) => {
        if (alive) setPreflight(res)
      })
      .catch(() => {
        if (alive) setPreflight(null)
      })
    return () => {
      alive = false
    }
  }, [teacher, opened?.mode, opened?.id, opened?.items.length, opened?.total])

  const selected = catalog?.find((k) => k.id === node)
  const current = useRef(0)
  function syncRecipient(paper: Paper) {
    if (teacher && paper.mode === 'single' && paper.student_id && (paper.student_id !== id || !single)) {
      modeSet('single')
      select(paper.student_id)
      pick(0)
    }
  }
  const task = (p: Paper) => {
    const ticket = ++current.current
    syncRecipient(p)
    open(p)
    setUndoStack([])
    setRedoStack([])
    setConflictMsg('')
    setSaveStatus({
      state: 'saved',
      detail: `已保存 ${new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })}${p.revision ? ` · v${p.revision}` : ''}`,
    })
    onPaperOpened?.(p)
    setSentCount(0)
    showPreview((n) => n + 1)
    setCreateError('')
    setStepChecks({})
    attach([])
    fill(p.items.map(() => ''))
    show(undefined)
    notify('')
    if (p.submission)
      api
        .getSubmissionDetail(p.submission)
        .then((res) => {
          if (ticket === current.current) show(res)
        })
        .catch((e) => {
          if (ticket === current.current) notify(e.message)
        })
  }
  const mixTotal = choiceCount + blankCount + essayCount
  const effectiveCount =
    teacher && (paperFormat === 'exam_mix' || paperFormat === 'custom_mix') ? mixTotal : count

  const practiceIssue = !weakPractice ? ''
    : !selectedNodeIds.length ? '请选择至少一个薄弱点'
    : effectiveCount < selectedNodeIds.length ? '请增加题量，确保每个薄弱点至少有一道题'
    : pointQuery.error ? '无法核对薄弱点，请刷新学情'
    : !pointQuery.data ? '正在核对薄弱点…'
    : selectedNodeIds.some((nid) => !pointQuery.data?.some((p) => p.knowledge_node_id === nid))
      ? '已选薄弱点发生变化，请重新选择'
      : ''
  const planTicketRef = useRef(0)
  const selectedIdsKey = selectedNodeIds.join(',')
  useLayoutEffect(() => {
    const ticket = ++planTicketRef.current
    setPlanData(null)
    setPlanError('')
    setPlanDirty(false)
    setPlanLoading(false)
    setCreateError('')
    if (!teacher || onlyTasks || !stage || !catalog?.length || practiceIssue) return
    if (effectiveCount < 1 || effectiveCount > 30) return
    if (paperFormat === 'exam_mix' && !blueprint) return
    if (!draft && (single ? !id : !cid)) return
    setPlanLoading(true)
    const timer = window.setTimeout(() => {
      const payload: Record<string, unknown> = {
        stage,
        ...(draft ? { mode: 'single' } : { student_id: id, classroom_id: cid, mode }),
        subject,
        count: effectiveCount,
        target,
        book_from: bookFrom,
        book,
        node_id: selectedNodeIds.length === 1 ? selectedNodeIds[0] : null,
        node_ids: selectedNodeIds.length ? selectedNodeIds : null,
        choice: paperFormat === 'all_choice',
        total: total || null,
        blueprint: blueprint || null,
        paper_format: paperFormat,
        include_innovation: includeInnovation,
        innovation_ratio: includeInnovation ? Number((innovationRatio / 100).toFixed(2)) : 0,
        plan_seed: planSeed,
        weak_practice: weakPractice,
      }
      if (paperFormat === 'exam_mix' || paperFormat === 'custom_mix') {
        payload.choice_count = choiceCount
        payload.blank_count = blankCount
        payload.essay_count = essayCount
      }
      action<PaperPlanResponse>('/papers/plan', payload)
        .then((res) => {
          if (ticket !== planTicketRef.current) return
          setPlanData(res)
          setPlanDirty(false)
          setPlanError('')
        })
        .catch((e) => {
          if (ticket !== planTicketRef.current) return
          setPlanData(null)
          setPlanError((e as Error).message)
        })
        .finally(() => {
          if (ticket === planTicketRef.current) setPlanLoading(false)
        })
    }, 180)
    return () => {
      ++planTicketRef.current
      window.clearTimeout(timer)
    }
  }, [
    teacher,
    onlyTasks,
    stage,
    subject,
    draft,
    single,
    mode,
    id,
    cid,
    effectiveCount,
    target,
    bookFrom,
    book,
    selectedIdsKey,
    weakPractice,
    practicePurpose,
    setPracticePurpose,
    practiceIssue,
    total,
    blueprint,
    paperFormat,
    choiceCount,
    blankCount,
    essayCount,
    includeInnovation,
    innovationRatio,
    catalog?.length,
    planSeed,
  ])

  const updatePlanSlotNode = (slotIndex: number, newNodeId: number) => {
    if (!planData || !catalog) return
    const kp = catalog.find((k) => k.id === newNodeId)
    if (!kp) return
    setPlanData((prev) => {
      if (!prev) return prev
      const nextSlots = prev.slots.map((sl, i) =>
        i === slotIndex
          ? {
              ...sl,
              node_id: kp.id,
              code: kp.code,
              name: kp.name,
              module: kp.module || kp.chapter,
              book: kp.book,
              book_title: kp.book_title || bookTitleOf(prev.stage, prev.subject, kp.book),
              locked: true,
              locked_fields: Array.from(new Set([...(sl.locked_fields || []), 'node'])),
            }
          : sl,
      )
      return { ...prev, slots: nextSlots }
    })
    setPlanDirty(true)
  }

  const sortPlanSlots = () => {
    if (!planData || !catalog) return
    const diffById = new Map(catalog.map((k) => [k.id, k.difficulty ?? 3]))
    setPlanData((prev) => {
      if (!prev) return prev
      const slots = [...prev.slots]
      let i = 0
      while (i < slots.length) {
        const secKey = `${slots[i].section}::${slots[i].slot_kind}::${slots[i].question_kind || ''}`
        let j = i + 1
        while (j < slots.length && `${slots[j].section}::${slots[j].slot_kind}::${slots[j].question_kind || ''}` === secKey) j++
        const slice = slots.slice(i, j)
        const sortedMeta = [...slice].sort(
          (a, b) =>
            a.book - b.book ||
            (diffById.get(a.node_id) ?? 3) - (diffById.get(b.node_id) ?? 3) ||
            a.code.localeCompare(b.code),
        )
        const sortedBands = [...slice.map((s) => s.band)].sort((a, b) => b - a)
        for (let k = 0; k < slice.length; k++) {
          const band = sortedBands[k]
          slots[i + k] = {
            ...sortedMeta[k],
            index: i + k,
            band,
            tier: band >= 73 ? 'basic' : band <= 52 ? 'hard' : 'medium',
            points: slice[k].points,
          }
        }
        i = j
      }
      return { ...prev, slots }
    })
    setPlanDirty(false)
  }

  const refreshPlan = () => setPlanSeed((n) => n + 1)

  const planMatches = Boolean(planData && planData.slots.length === effectiveCount &&
    (!weakPractice || selectedNodeIds.every((nid) => planData.slots.some((s) => s.node_id === nid))))
  const canCreate = !teacher || (planMatches && !planLoading && !planError && !practiceIssue)
  async function create(opts?: { allowUnreviewedDispatch?: boolean }) {
    if (busy || !canCreate) return
    wait(true)
    setCreateError('')
    notify('')
    try {
      const payload: Record<string, unknown> = {
        ...(draft ? { stage } : { student_id: id, classroom_id: cid, mode }),
        subject,
        count: effectiveCount,
        target,
        book_from: bookFrom,
        book,
        node_id: selectedNodeIds.length === 1 ? selectedNodeIds[0] : node || null,
        node_ids: selectedNodeIds.length ? selectedNodeIds : null,
      }
      if (teacher) {
        payload.weak_practice = weakPractice
        payload.practice_purpose = practicePurpose
        payload.choice = paperFormat === 'all_choice'
        payload.total = total || null
        payload.blueprint = blueprint || null
        payload.paper_format = paperFormat
        payload.use_ai_variants = useAiVariants
        payload.use_teacher_bank = useTeacherBank
        payload.use_open_bank = useOpenBank
        if (opts?.allowUnreviewedDispatch) {
          payload.allow_unreviewed_dispatch = true
        }
        payload.include_innovation = includeInnovation
        payload.innovation_ratio = includeInnovation ? Number((innovationRatio / 100).toFixed(2)) : 0
        if (paperFormat === 'exam_mix' || paperFormat === 'custom_mix') {
          payload.choice_count = choiceCount
          payload.blank_count = blankCount
          payload.essay_count = essayCount
        }
        // In class 'personal' mode, keep per-student weak-point auto-planning UNLESS teacher explicitly locked nodes or edited slots.
        const useFixedSlots = mode !== 'personal' || planDirty || selectedNodeIds.length > 0
        if (useFixedSlots && planData?.slots?.length) {
          payload.planned_slots = planData.slots.map((sl) => ({
            slot_id: sl.slot_id || null,
            node_id: sl.node_id,
            slot_kind: sl.slot_kind,
            question_kind: sl.question_kind || null,
            min_parts: sl.min_parts ?? null,
            tier: sl.tier,
            band: sl.band,
            points: sl.points,
            section: sl.section || null,
            section_note: sl.section_note || null,
            is_innovation: sl.is_innovation,
            locked: Boolean(sl.locked),
            locked_fields: sl.locked_fields || [],
          }))
        }
      }
      const list = draft
        ? [await action<Paper>('/paper-drafts', payload)]
        : await action<Paper[]>('/papers', payload)
      if (!list.length) throw new Error('没有生成试卷，请检查出卷对象和范围。')
      task(list[0])
      reload(v + 1)
      if (teacher && !draft) setSentCount(list.length)
      if (teacher) {
        const allItems = list.flatMap((paper) => paper.items)
        const tbCount = allItems.filter((it) => it.provider?.startsWith('teacher-bank:')).length
        const obCount = allItems.filter((it) => it.provider?.startsWith('open-bank:')).length
        const aiCount = payload.use_ai_variants
          ? allItems.filter((it) => it.provider?.startsWith('ai-verified:')).length
          : 0
        const parts: string[] = []
        if (tbCount > 0) parts.push(`校本题库 ${tbCount} 题`)
        if (obCount > 0) parts.push(`本地 10.7 万题包 ${obCount} 题（带解析，建议核对）`)
        if (payload.use_ai_variants) {
          const agentNotice = list[0]?.ai_variant_notice
          if (agentNotice) {
            parts.push(agentNotice)
          } else {
            parts.push(aiCount ? `AI 验算变式 ${aiCount} 题` : 'AI 变式未触发/已保留原题')
          }
        }
        if (parts.length > 0) notify(`本次组卷已自动检索联动：${parts.join(' · ')}。`)
        if (list[0]?.queued_agent_jobs && list[0].queued_agent_jobs.length > 0) {
          window.dispatchEvent(new CustomEvent('lixi:agent-job-created'))
        }
      }
      if (!teacher && !student) notify('已派发 ' + list.length + ' 份练习，学生登录后可在任务中查看。')
    } catch (e) {
      setCreateError((e as Error).message)
    } finally {
      wait(false)
    }
  }
  async function submit(hintsUsed?: boolean[]) {
    if (!opened) return
    wait(true)
    const versionMeta = {
      ...(hintsUsed?.length ? { hints_used: hintsUsed } : {}),
      ...(opened.revision != null ? { expected_revision: opened.revision } : {}),
      ...(opened.manifest_version ? { manifest_version: opened.manifest_version } : {}),
      slot_ids: opened.items.map((it, idx) => it.slot_id || `s${idx + 1}`),
    }
    try {
      const res = attachments.length
        ? await submitEntry(opened.id, answers, attachments, versionMeta)
        : await action<SubmissionDetail>('/papers/' + opened.id + '/submit', {
            answers,
            ...versionMeta,
          })
      show(res)
      reload(v + 1)
      notify(res.status === 'confirmed' ? '已提交，掌握度已更新。' : '已提交，等待老师按步骤评分。')
    } catch (e) {
      notify((e as Error).message)
    } finally {
      wait(false)
    }
  }
  const files = (p: Paper, kind: string, layout?: string, expectedRevision?: string) => {
    const meta = { kind, layout, paperId: p.id, paperMode: p.mode, paperTitle: p.title }
    if (kind === 'spec') {
      return download(paperPath(p) + '/spec.xlsx', p.title + '-' + p.id + '-双向细目表.xlsx', meta).catch(
        (e) => notify(e.message),
      )
    }
    const qs = new URLSearchParams()
    if (layout && ['student', 'key', 'word', 'answers', 'sheet', 'zip'].includes(kind)) qs.set('layout', layout)
    if (expectedRevision && ['student', 'key', 'sheet'].includes(kind)) qs.set('expected_revision', expectedRevision)
    const suffix = qs.toString() ? '?' + qs.toString() : ''
    const ext = kind === 'zip' ? '.zip' : ['word', 'answers'].includes(kind) ? '.docx' : '.pdf'
    return download(
      paperPath(p) + '/pdf/' + kind + suffix,
      p.title + '-' + p.id + '-' + kind + (layout ? '-' + layout : '') + ext,
      meta,
    ).catch((e) => notify(e.message))
  }

  async function editPaper(
    path: string,
    data: Record<string, unknown>,
    method: 'PUT' | 'POST',
    okMsg: string,
    propagate = false,
    options?: { recordUndo?: boolean },
  ) {
    if (!opened) return
    const prevItemsSnapshot = opened.items.map((it) => ({ ...it }))
    const payload =
      opened.revision != null && data.expected_revision === undefined
        ? { ...data, expected_revision: opened.revision }
        : data
    const exec = async (mustSucceed: boolean) => {
      setBusySync(true)
      setConflictMsg('')
      updateSaveStatus({ state: 'saving', detail: '正在保存修改…' })
      try {
        const res = await action<Paper>(path, payload, method)
        if (options?.recordUndo !== false && opened.mode === 'draft') {
          setUndoStack((prev) => [...prev.slice(-29), prevItemsSnapshot])
          setRedoStack([])
        }
        open(res)
        onPaperOpened?.(res)
        fill(res.items.map(() => ''))
        reload((n) => n + 1)
        const hhmm = new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
        updateSaveStatus({ state: 'saved', detail: `已保存 ${hhmm}${res.revision ? ` · v${res.revision}` : ''}` })
        notify(okMsg)
      } catch (e) {
        const errMsg = (e as Error).message || '保存失败'
        if (path.endsWith('/replace') && e instanceof ApiError && e.status === 422) {
          // The server rejected the candidate without editing the paper. Never retry an AI request on exit.
          lastEditRef.current = null
          updateSaveStatus({ state: 'saved', detail: '原题未改动' })
          notify(errMsg)
          return
        }
        if (errMsg.includes('版本已更新') || errMsg.includes('409')) {
          setConflictMsg(errMsg)
          setUndoStack([])
          setRedoStack([])
        }
        updateSaveStatus({ state: 'error', detail: '保存失败，可点击重试' })
        if (mustSucceed) throw e
        notify(errMsg)
      } finally {
        setBusySync(false)
      }
    }
    lastEditRef.current = exec
    return exec(propagate)
  }

  useEffect(() => {
    if (!teacher) return
    let alive = true
    const loadBridge = () => {
      api
        .getAgentBridgeConfig()
        .then((cfg) => {
          if (!alive) return
          setAgentBridge({
            ai_execution_mode: cfg.ai_execution_mode,
            preferred_agent: cfg.reasoning_agent_effective || cfg.preferred_agent,
            preferred_agent_name: cfg.reasoning_agent_name || cfg.preferred_agent_name,
            raw_preferred_agent: cfg.preferred_agent,
            reasoning_agent: cfg.reasoning_agent || '',
            agent_catalog: cfg.agent_catalog.map((a) => ({ id: a.id, name: a.name })),
          })
        })
        .catch(() => {})
    }
    loadBridge()
    window.addEventListener('lixi:agent-config-changed', loadBridge)
    return () => {
      alive = false
      window.removeEventListener('lixi:agent-config-changed', loadBridge)
    }
  }, [teacher])

  const refreshPaperAgentJobs = useCallback(async () => {
    if (!teacher || !opened) {
      setPaperAgentJobs([])
      return
    }
    const rKind = opened.mode === 'draft' ? 'draft' : 'paper'
    try {
      const list = await api.listAgentJobs('all', 25)
      const mine = list.filter((j) => j.resource_kind === rKind && j.resource_id === opened.id)
      setPaperAgentJobs(mine)
      // Detect any previously active job that just completed and auto-sync the paper
      const justCompleted = mine.find(
        (j) => j.status === 'completed' && trackedActiveJobIdsRef.current.has(j.id),
      )
      trackedActiveJobIdsRef.current = new Set(
        mine.filter((j) => j.status === 'pending' || j.status === 'claimed').map((j) => j.id),
      )
      if (justCompleted) {
        const resObj = (justCompleted.result || {}) as Record<string, unknown>
        const slotLabel =
          justCompleted.slot_index != null ? `第 ${justCompleted.slot_index + 1} 题` : '当前试卷'
        if (resObj.applied_directly === false && resObj.candidate_item) {
          notify(
            `${justCompleted.claimed_by_agent || justCompleted.target_agent_name} 已提交${slotLabel}变式候选，请在上方候选栏核对题干建模与答案后点击「核准并应用」。`,
          )
        } else {
          const latest =
            opened.mode === 'draft' ? await api.getPaperDraft(opened.id) : await api.getPaper(opened.id)
          open(latest)
          onPaperOpened?.(latest)
          reload((n) => n + 1)
          setSaveStatus({
            state: 'saved',
            detail: `Agent 已回写 · v${latest.revision || 1}`,
          })
          notify(
            `${justCompleted.claimed_by_agent || justCompleted.target_agent_name} 提交的${slotLabel}新变式已同步到工作台。`,
          )
        }
      }
    } catch {
      // ignore transient polling errors
    }
  }, [teacher, opened?.id, opened?.mode, onPaperOpened])

  useEffect(() => {
    trackedActiveJobIdsRef.current = new Set()
    void refreshPaperAgentJobs()
  }, [teacher, opened?.id, opened?.mode, refreshPaperAgentJobs])

  const hasActiveAgentJob = paperAgentJobs.some((j) => j.status === 'pending' || j.status === 'claimed')
  useEffect(() => {
    if (!teacher || !opened || !hasActiveAgentJob) return
    const timer = window.setInterval(() => {
      void refreshPaperAgentJobs()
    }, 2500)
    return () => window.clearInterval(timer)
  }, [teacher, opened?.id, opened?.mode, hasActiveAgentJob, refreshPaperAgentJobs])

  const switchPreferredAgent = useCallback(
    async (nextAgent: string) => {
      try {
        const hasSplit = Boolean(agentBridge.reasoning_agent)
        const updated = await api.updateAgentBridgeConfig(
          hasSplit
            ? {
                ai_execution_mode: agentBridge.ai_execution_mode,
                preferred_agent: agentBridge.raw_preferred_agent,
                reasoning_agent: nextAgent,
              }
            : {
                ai_execution_mode: agentBridge.ai_execution_mode,
                preferred_agent: nextAgent,
              },
        )
        setAgentBridge((prev) => ({
          ...prev,
          preferred_agent: updated.reasoning_agent_effective || updated.preferred_agent,
          preferred_agent_name: updated.reasoning_agent_name || updated.preferred_agent_name,
          raw_preferred_agent: updated.preferred_agent,
          reasoning_agent: updated.reasoning_agent || '',
        }))
        window.dispatchEvent(new CustomEvent('lixi:agent-config-changed'))
        notify(
          hasSplit
            ? `已将推理与命题类 Agent 切换为 ${updated.reasoning_agent_name}。`
            : `已将默认承接 Agent 切换为 ${updated.preferred_agent_name}。`,
        )
      } catch (e) {
        notify((e as Error).message || '切换默认 Agent 失败')
      }
    },
    [agentBridge.ai_execution_mode, agentBridge.raw_preferred_agent, agentBridge.reasoning_agent],
  )

  const requestAgentVariant = useCallback(
    async (idx: number, targetAgentOverride?: string) => {
      if (!opened) return
      wait(true)
      try {
        const job = await api.createAgentJob({
          job_type: 'ai_variant',
          target_agent: targetAgentOverride || agentBridge.preferred_agent,
          resource_kind: opened.mode === 'draft' ? 'draft' : 'paper',
          resource_id: opened.id,
          slot_index: idx,
          expected_revision: opened.revision,
        })
        trackedActiveJobIdsRef.current.add(job.id)
        setPaperAgentJobs((prev) => [job, ...prev.filter((j) => j.id !== job.id)])
        window.dispatchEvent(new CustomEvent('lixi:agent-job-created'))
        notify(
          `已向 ${job.target_agent_name} 派发第 ${idx + 1} 题变式任务 #${job.id}（免 API Key），通过本地验算后工作台将自动刷新。`,
        )
      } catch (e) {
        notify((e as Error).message || '创建 Agent 变式任务失败')
      } finally {
        wait(false)
      }
    },
    [opened, agentBridge.preferred_agent],
  )

  const cancelAgentJob = useCallback(
    async (jobId: number) => {
      try {
        await api.cancelAgentJob(jobId)
        trackedActiveJobIdsRef.current.delete(jobId)
        await refreshPaperAgentJobs()
        notify(`已取消 Agent 任务 #${jobId}。`)
      } catch (e) {
        notify((e as Error).message || '取消任务失败')
      }
    },
    [refreshPaperAgentJobs],
  )

  const approveAgentJob = useCallback(
    async (jobId: number) => {
      if (!opened) return
      wait(true)
      try {
        const res = await api.approveAgentJob(jobId, opened.revision)
        open(res.paper)
        onPaperOpened?.(res.paper)
        reload((n) => n + 1)
        await refreshPaperAgentJobs()
        setSaveStatus({ state: 'saved', detail: `教师已核准应用 · v${res.paper.revision || 1}` })
        notify(`已核准并将 Agent 变式候选 #${jobId} 应用到试卷。`)
      } catch (e) {
        notify((e as Error).message || '核准应用候选失败')
      } finally {
        wait(false)
      }
    },
    [opened, onPaperOpened, refreshPaperAgentJobs],
  )

  const approveItemReview = useCallback(
    async (idx: number) => {
      if (!opened) return
      wait(true)
      try {
        const itemRef = opened.items[idx]?.slot_id || String(idx)
        const updated = await api.approvePaperItemReview(paperPath(opened), itemRef, opened.revision)
        open(updated)
        onPaperOpened?.(updated)
        reload((n) => n + 1)
        setSaveStatus({ state: 'saved', detail: `已核准第 ${idx + 1} 题 · v${updated.revision || 1}` })
        notify(`已核准第 ${idx + 1} 题，可用于自动判分。`)
      } catch (e) {
        notify((e as Error).message || '核准题目失败')
      } finally {
        wait(false)
      }
    },
    [opened, onPaperOpened],
  )

  const reloadLatest = useCallback(async () => {
    if (!opened) return
    wait(true)
    try {
      const latest =
        opened.mode === 'draft' ? await api.getPaperDraft(opened.id) : await api.getPaper(opened.id)
      open(latest)
      onPaperOpened?.(latest)
      setUndoStack([])
      setRedoStack([])
      setConflictMsg('')
      setSaveStatus({ state: 'saved', detail: `已同步最新版 v${latest.revision || 1}` })
      notify('已重新加载最新试卷版本。')
    } catch (e) {
      notify((e as Error).message)
    } finally {
      wait(false)
    }
  }, [opened, onPaperOpened])

  const cloneCurrentToDraft = useCallback(async () => {
    if (!opened) return
    wait(true)
    try {
      const cloned = await api.clonePaperToDraft(opened.id, opened.mode === 'draft')
      pick(0)
      modeSet('draft')
      task(cloned)
      reload((n) => n + 1)
      notify('已另存为新的私有草稿，可继续编辑。')
    } catch (e) {
      notify((e as Error).message)
    } finally {
      wait(false)
    }
  }, [opened])

  const canUndo = Boolean(opened && opened.mode === 'draft' && undoStack.length > 0 && !busy)
  const canRedo = Boolean(opened && opened.mode === 'draft' && redoStack.length > 0 && !busy)

  const undo = useCallback(async () => {
    if (!opened || opened.mode !== 'draft' || undoStack.length === 0 || busy) return
    const prevSnapshot = undoStack[undoStack.length - 1]
    const currentSnapshot = opened.items.map((it) => ({ ...it }))
    setUndoStack((s) => s.slice(0, -1))
    setRedoStack((s) => [...s.slice(-29), currentSnapshot])
    await editPaper(
      paperPath(opened) + '/items',
      { items: prevSnapshot },
      'PUT',
      '已撤销上一步修改（原题面与解析已恢复）。',
      false,
      { recordUndo: false },
    )
  }, [opened, undoStack, busy])

  const redo = useCallback(async () => {
    if (!opened || opened.mode !== 'draft' || redoStack.length === 0 || busy) return
    const nextSnapshot = redoStack[redoStack.length - 1]
    const currentSnapshot = opened.items.map((it) => ({ ...it }))
    setRedoStack((s) => s.slice(0, -1))
    setUndoStack((s) => [...s.slice(-29), currentSnapshot])
    await editPaper(
      paperPath(opened) + '/items',
      { items: nextSnapshot },
      'PUT',
      '已重做修改。',
      false,
      { recordUndo: false },
    )
  }, [opened, redoStack, busy])

  const retryLastEdit = useCallback(() => {
    if (lastEditRef.current) void lastEditRef.current(false)
  }, [])
  function replaceItem(idx: number, mode: ReplaceMode, tier?: string) {
    if (!opened) return
    return editPaper(
      paperPath(opened) + '/items/' + idx + '/replace',
      { mode, include_open_bank: useOpenBank, ...(tier ? { tier } : {}) },
      'POST',
      {
        same_node: '已换成同一考点的另一道题。',
        renumber: '已保留问法并更换数据，答案和解析已同步更新。',
        ai_variant: 'AI 已生成新题并通过验算，请核对题意和解析。',
        same_module: '已换成同一模块的另一道题。',
      }[mode],
    )
  }
  async function previewCandidates(
    idx: number,
    mode: ReplaceMode,
    opts?: { tier?: string; allow_seen?: boolean; allow_cross_tier?: boolean; include_open_bank?: boolean; limit?: number },
  ): Promise<import('./models').CandidatePreviewResponse> {
    if (!opened) throw new Error('请先打开试卷')
    const itemRef = opened.items[idx]?.slot_id || String(idx)
    return action<import('./models').CandidatePreviewResponse>(
      paperPath(opened) + '/items/' + encodeURIComponent(itemRef) + '/candidates',
      {
        mode,
        limit: opts?.limit ?? 3,
        allow_seen: Boolean(opts?.allow_seen),
        allow_cross_tier: Boolean(opts?.allow_cross_tier),
        include_open_bank: opts?.include_open_bank ?? false,
        ...(opts?.tier ? { tier: opts.tier } : {}),
        ...(opened.revision != null ? { expected_revision: opened.revision } : {}),
      },
      'POST',
    )
  }
  async function applyCandidate(idx: number, candidateId: string, expectedRevision: number) {
    if (!opened) return
    const itemRef = opened.items[idx]?.slot_id || String(idx)
    const operationId = `op_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`
    return editPaper(
      paperPath(opened) + '/items/' + encodeURIComponent(itemRef) + '/apply-candidate',
      {
        candidate_id: candidateId,
        expected_revision: expectedRevision,
        operation_id: operationId,
      },
      'POST',
      '已应用选定候选题目并同步卷面版本。',
      true,
    )
  }
  function moveItem(idx: number, delta: -1 | 1) {
    if (!opened) return
    const j = idx + delta
    if (j < 0 || j >= opened.items.length) return
    const order = opened.items.map((_, i) => i)
    ;[order[idx], order[j]] = [order[j], order[idx]]
    return editPaper(paperPath(opened) + '/items', { order }, 'PUT', '已调整题目顺序。')
  }
  function changePoints(idx: number, points: number) {
    if (!opened) return
    return editPaper(
      paperPath(opened) + '/items',
      { points: { [String(idx)]: points } },
      'PUT',
      '已更新题目分值并同步卷面总分。',
    )
  }
  function deleteItem(idx: number) {
    if (!opened || opened.items.length <= 1) return
    return editPaper(paperPath(opened) + '/items', { remove: [idx] }, 'PUT', '已删除该题。')
  }
  function addItem(nodeId: number, points: number) {
    if (!opened) return
    return editPaper(
      paperPath(opened) + '/items',
      {
        add: [
          {
            node_id: nodeId,
            tier: 'medium',
            points,
            kind: opened.items[opened.items.length - 1]?.kind === 'manual' ? 'manual' : undefined,
            section: opened.items[opened.items.length - 1]?.section || '四、解答题',
          },
        ],
      },
      'PUT',
      '已从知识库插入新题。',
    )
  }

  function insertCustomItem(item: PaperItem) {
    if (!opened) return Promise.resolve()
    const nextItem: PaperItem = {
      ...item,
      section: item.section || opened.items[opened.items.length - 1]?.section || '四、创新探究题',
      points: item.points || (item.kind === 'manual' ? 12 : 5),
    }
    return editPaper(
      paperPath(opened) + '/items',
      { items: [...opened.items, nextItem] },
      'PUT',
      '已插入创新题/校本题库题目并同步总分。',
      true,
    )
  }

  return {
    teacher,
    student,
    students,
    classes,
    mode,
    draft,
    createError,
    sentCount,
    previewSequence,
    modeSet: (next: string) => {
      if (next === mode) return
      setCreateError('')
      open(undefined)
      modeSet(next)
    },
    setDraftStage: (next: StageType) => {
      setCreateError('')
      open(undefined)
      setDraftStage(next)
    },
    id,
    select: (next: number) => {
      if (next === id) return
      if (teacher && opened && opened.student_id !== next) {
        ++current.current
        open(undefined)
        show(undefined)
        onClearPreview?.()
      }
      setSentCount(0)
      setCreateError('')
      select(next)
      setSelectedNodeIds([])
    },
    recipient,
    weakPractice,
    practicePurpose,
    setPracticePurpose,
    pointQuery,
    practiceIssue,
    chooseWeakPoints,
    refreshPoints: () => refreshPoints((n) => n + 1),
    planMatches,
    canCreate,
    cid,
    setClass,
    count,
    size,
    target,
    setTarget,
    bookFrom,
    setBookFrom,
    book,
    progress,
    availableBooks,
    node,
    pick,
    selectedNodeIds,
    addNodeId,
    removeNodeId,
    clearNodeIds,
    planData,
    planLoading,
    planError,
    planDirty,
    updatePlanSlotNode,
    sortPlanSlots,
    refreshPlan,
    paperFormat,
    setPaperFormat,
    choiceCount,
    setChoiceCount,
    blankCount,
    setBlankCount,
    essayCount,
    setEssayCount,
    total,
    points,
    blueprint,
    setBlueprint,
    useAiVariants,
    setUseAiVariants,
    useTeacherBank,
    setUseTeacherBank,
    useOpenBank,
    setUseOpenBank,
    includeInnovation,
    setIncludeInnovation,
    innovationRatio,
    setInnovationRatio,
    preflight,
    stepChecks,
    setStepChecks,
    busy,
    msg,
    opened,
    open,
    answers,
    fill,
    attachments,
    attach,
    result,
    single,
    catalog,
    error,
    blueprints,
    blueprintError,
    tasks: showTaskList ? tasks : null,
    selected,
    current,
    task,
    mixTotal,
    effectiveCount,
    create,
    submit,
    files,
    replaceItem,
    previewCandidates,
    applyCandidate,
    moveItem,
    changePoints,
    deleteItem,
    addItem,
    insertCustomItem,
    insertReviewed: (entry: Record<string, unknown>) =>
      opened ? editPaper(paperPath(opened) + '/items', { add: [entry] }, 'PUT', '已加入试卷并更新总分。', true) : Promise.reject(new Error('请先打开试卷')),
    onlyTasks,
    subject,
    stage,
    saveStatus,
    conflictMsg,
    reloadLatest,
    cloneCurrentToDraft,
    canUndo,
    canRedo,
    undo,
    redo,
    undoCount: undoStack.length,
    redoCount: redoStack.length,
    retryLastEdit,
    agentBridge,
    paperAgentJobs,
    requestAgentVariant,
    approveAgentJob,
    approveItemReview,
    cancelAgentJob,
    switchPreferredAgent,
    refreshPaperAgentJobs,
  }
}
