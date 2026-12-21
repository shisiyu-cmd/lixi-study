import { useCallback, useEffect, useRef, useState } from 'react'
import { marks } from '../../components/Answers'
import type { CheckpointRow } from '../../desktop/RecentDocsModal'
import type { DesktopTaskRecord } from '../../desktop/TaskCenterModal'
import { notifyDirtyChange, registerDirtySource } from '../../desktop/leaveGuard'
import { api, authorized } from '../../lib/api'
import {
  type KnowledgeGraph,
  type Student,
  type SubjectType,
  type SubmissionDetail,
  type SubmissionListItem,
} from '../../types'
import type { ReviewRestorePayload } from './CrossStudentQuestionReview'

type CachedBatchContext = {
  title: string
  subject: SubjectType
  examDate: string
  totalScore: string
  demoMode: boolean
  filesByStudentId: Map<number, File>
}

export type RetryTaskContext = {
  taskId: number
  taskTitle: string
  allItems: DesktopTaskRecord['items']
  failedStudentIds: number[]
  needsReattach: boolean
  missingLabels: string[]
}

const batchRetryFileCache = new Map<number, CachedBatchContext>()

export interface Props {
  initialId?: number
  students: Student[]
  defaultSubject: SubjectType
  onDataChanged: () => void
  onOpenStudentReport?: (studentId: number, subject: SubjectType) => void
  pendingCheckpoint?: CheckpointRow | null
  onCheckpointConsumed?: () => void
  pendingRetryTask?: { task: DesktopTaskRecord; retriedKeys: string[] } | null
  onRetryTaskConsumed?: () => void
}

export function useGrading({
  initialId,
  students,
  defaultSubject,
  onDataChanged,
  onOpenStudentReport,
  pendingCheckpoint,
  onCheckpointConsumed,
  pendingRetryTask,
  onRetryTaskConsumed,
}: Props) {
  const [studentId, setStudentId] = useState<number>(students[0]?.id || 0)
  const [subject, setSubject] = useState<SubjectType>(defaultSubject)
  const [title, setTitle] = useState('')
  const [examDate, setExamDate] = useState(() => new Date().toISOString().slice(0, 10))
  const [totalScore, setTotalScore] = useState('100')
  const [files, setFiles] = useState<File[]>([])
  const [demoMode, setDemoMode] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [uploadError, setUploadError] = useState<string | null>(null)
  const [uploadTab, setUploadTab] = useState<'single' | 'batch' | 'omr'>('single')
  const [batchSelectedIds, setBatchSelectedIds] = useState<number[]>([])
  const [batchFiles, setBatchFiles] = useState<File[]>([])
  const [batchDemo, setBatchDemo] = useState(false)
  const [batchBusy, setBatchBusy] = useState(false)
  const [batchEvents, setBatchEvents] = useState<
    {
      student_id: number
      student_name?: string
      submission_id?: number
      score?: string
      status?: string
      cache_reused?: boolean
      error?: string
    }[]
  >([])
  const batchBusyRef = useRef(false)
  const uploadingRef = useRef(false)
  batchBusyRef.current = batchBusy
  uploadingRef.current = uploading
  useEffect(() => {
    notifyDirtyChange()
  }, [batchBusy, uploading])
  useEffect(() => {
    return registerDirtySource({
      id: 'grading-upload',
      label: '试卷识别与批量批改任务',
      isDirty: () => false,
      isBusy: () => batchBusyRef.current || uploadingRef.current,
    })
  }, [])

  const [historyLoading, setHistoryLoading] = useState(true)
  const [historyError, setHistoryError] = useState('')
  const detailRequest = useRef(0)
  const listRequest = useRef(0)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState('')
  const [submissions, setSubmissions] = useState<SubmissionListItem[]>([])
  const [selectedSub, setSelectedSub] = useState<SubmissionDetail | null>(null)
  const [kg, setKg] = useState<KnowledgeGraph | null>(null)
  const [saving, setSaving] = useState(false)
  const [saveMessage, setSaveMessage] = useState<string | null>(null)
  const [activeQId, setActiveQId] = useState<number | null>(null)
  const [pendingReviewRestore, setPendingReviewRestore] = useState<ReviewRestorePayload | null>(null)
  const [retryTaskCtx, setRetryTaskCtx] = useState<RetryTaskContext | null>(null)
  const clearPendingReviewRestore = useCallback(() => setPendingReviewRestore(null), [])
  const cancelRetryMode = useCallback(() => {
    setRetryTaskCtx(null)
    setUploadError(null)
  }, [])

  useEffect(() => {
    if (!selectedSub || selectedSub.questions.length === 0) {
      setActiveQId(null)
      return
    }
    const firstFlagged = selectedSub.questions.find(
      (q) => (q.audit_flags && q.audit_flags.length > 0) || (q.confidence < 0.8 && !q.teacher_verified),
    )
    setActiveQId((prev) =>
      prev && selectedSub.questions.some((q) => q.id === prev)
        ? prev
        : (firstFlagged || selectedSub.questions[0]).id,
    )
  }, [selectedSub?.id])

  useEffect(() => {
    if (!selectedSub) return
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return
      if (
        !activeQId ||
        document.querySelector('dialog[open], [role=dialog][aria-modal=true]') ||
        tag === 'BUTTON' ||
        e.isComposing ||
        e.ctrlKey ||
        e.metaKey ||
        e.altKey
      )
        return
      const idx = selectedSub.questions.findIndex((q) => q.id === activeQId)
      if (idx < 0) return
      const cur = selectedSub.questions[idx]
      if (/^[0-9]$/.test(e.key) && !(selectedSub.parser_provider === 'rubric' && cur.rubric?.length)) {
        e.preventDefault()
        const num = Math.min(cur.max_score, Number(e.key))
        setSelectedSub((prev) =>
          prev
            ? {
                ...prev,
                questions: prev.questions.map((q) =>
                  q.id === cur.id
                    ? {
                        ...q,
                        obtained_score: num,
                        is_correct: num >= q.max_score * 0.99,
                        teacher_verified: true,
                      }
                    : q,
                ),
              }
            : prev,
        )
      } else if (e.key === 'Enter' && !e.ctrlKey && !e.metaKey) {
        e.preventDefault()
        setSelectedSub((prev) =>
          prev
            ? {
                ...prev,
                questions: prev.questions.map((q) =>
                  q.id === cur.id ? { ...q, teacher_verified: true } : q,
                ),
              }
            : prev,
        )
        const nextQ = selectedSub.questions[idx + 1]
        if (nextQ) setActiveQId(nextQ.id)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [selectedSub, activeQId])
  const [cropTarget, setCropTarget] = useState<SubmissionDetail['questions'][number] | null>(null)
  const [cropVersion, setCropVersion] = useState(0)

  useEffect(() => {
    if (!studentId && students.length > 0) {
      setStudentId(students[0].id)
    }
  }, [students, studentId])

  useEffect(() => {
    const available = students.find((s) => s.id === studentId)?.subjects
    if (available?.length && !available.includes(subject)) setSubject(available[0])
  }, [students, studentId, subject])
  const loadList = async () => {
    const request = ++listRequest.current
    setHistoryError('')
    try {
      const list = await api.listSubmissions()
      if (request === listRequest.current) setSubmissions(list)
    } catch (e) {
      if (request === listRequest.current) setHistoryError((e as Error).message)
    } finally {
      if (request === listRequest.current) setHistoryLoading(false)
    }
  }

  useEffect(() => {
    loadList()
    if (initialId) void openDetail(initialId)
    return () => {
      detailRequest.current++
      listRequest.current++
    }
  }, [initialId])

  const openDetail = async (id: number) => {
    if (saving) return
    const request = ++detailRequest.current
    setSaveMessage(null)
    setDetailLoading(true)
    setDetailError('')
    setSelectedSub(null)
    setKg(null)
    setCropTarget(null)
    try {
      const detail = await api.getSubmissionDetail(id)
      if (request !== detailRequest.current) return
      const graph = await api.getKnowledgeGraph(detail.stage, detail.subject)
      if (request !== detailRequest.current) return
      setSelectedSub(detail)
      setKg(graph)
    } catch (e) {
      if (request === detailRequest.current) setDetailError((e as Error).message)
    } finally {
      if (request === detailRequest.current) {
        setDetailLoading(false)
        requestAnimationFrame(() => {
          if (request === detailRequest.current) document.getElementById('active-review')?.scrollIntoView()
        })
      }
    }
  }

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!studentId) {
      setUploadError('请先在“学生与班级”中添加学生')
      return
    }
    if (!title.trim()) {
      setUploadError('请填写试卷名称（如：高二物理月考卷）')
      return
    }
    if (!demoMode && files.length === 0) {
      setUploadError(
        import.meta.env.DEV
          ? '请至少上传 1 张试卷照片/PDF，或勾选“无图演示解析”体验流程'
          : '请至少上传 1 张试卷照片或 1 份 PDF',
      )
      return
    }

    setUploading(true)
    setUploadError(null)
    try {
      const fd = new FormData()
      fd.append('student_id', String(studentId))
      fd.append('subject', subject)
      fd.append('title', title.trim())
      fd.append('exam_date_str', examDate)
      fd.append('total_score', totalScore || '100')
      fd.append('demo_mode', String(demoMode))
      for (const f of files) {
        fd.append('files', f)
      }
      const created = await api.uploadSubmission(fd)
      setTitle('')
      setFiles([])
      await loadList()
      onDataChanged()
      await openDetail(created.id)
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : '上传解析失败')
    } finally {
      setUploading(false)
    }
  }

  const batchEligible = students.filter((s) => !s.subjects?.length || s.subjects.includes(subject))
  const batchFirstStage =
    batchSelectedIds.length > 0 ? students.find((s) => s.id === batchSelectedIds[0])?.stage : undefined

  const toggleBatchStudent = (sid: number) => {
    setBatchSelectedIds((prev) => (prev.includes(sid) ? prev.filter((x) => x !== sid) : [...prev, sid]))
  }

  const executeBatchGrading = async (opts: {
    studentIds: number[]
    files: File[]
    examTitle: string
    examSubject: SubjectType
    date: string
    total: string
    demo: boolean
    existingTask?: RetryTaskContext | null
  }) => {
    const { studentIds, files: upFiles, examTitle, examSubject, date, total, demo, existingTask } = opts
    setBatchBusy(true)
    setUploadError(null)
    setBatchEvents([])
    const studentMap = new Map(students.map((s) => [s.id, s]))

    const runItems = studentIds.map((sid, idx) => ({
      key: `st-${sid}`,
      label: `${studentMap.get(sid)?.name || `学生 #${sid}`}${!demo && upFiles[idx] ? ` · ${upFiles[idx].name}` : ''}`,
      student_id: sid,
      submission_id: null as number | null,
      status: 'running' as 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled' | 'needs_check',
      error: '',
      attempts: 1,
    }))

    const buildMergedItems = (currentRun: typeof runItems) => {
      if (!existingTask) return currentRun
      const bySid = new Map(currentRun.map((it) => [it.student_id, it]))
      const byKey = new Map(currentRun.map((it) => [it.key, it]))
      return existingTask.allItems.map((orig) => {
        const sid = orig.student_id ?? Number(String(orig.key || '').replace(/^st-/, ''))
        const matched = (Number.isFinite(sid) ? bySid.get(sid) : undefined) || byKey.get(orig.key)
        if (!matched) return orig
        return {
          ...orig,
          student_id: orig.student_id ?? matched.student_id,
          status: matched.status,
          error: matched.error,
          submission_id: matched.submission_id ?? orig.submission_id ?? null,
          attempts: Math.max(Number(orig.attempts || 1), matched.attempts),
        }
      })
    }

    let taskId: number | null = existingTask ? existingTask.taskId : null
    try {
      if (existingTask) {
        try {
          await api.updateTask(existingTask.taskId, { items: buildMergedItems(runItems), status: 'running' })
        } catch {
          // best-effort status sync
        }
      } else {
        let providerId = ''
        let modelName = ''
        try {
          const aiCfg = await api.getAISettings()
          providerId = aiCfg.provider_id || ''
          modelName = aiCfg.effective_model || ''
        } catch {
          // non-owner teachers or offline mode
        }
        try {
          const createdTask = await api.createTask({
            task_type: 'batch_grading',
            subject: examSubject,
            title: `整班批改 · ${examTitle}`,
            operation_id: `batch-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
            provider_id: providerId,
            model_name: modelName,
            items: runItems,
          })
          taskId = createdTask.id
        } catch {
          // Best-effort task tracking; never block upload
        }
      }

      if (taskId !== null) {
        const filesByStudentId = new Map<number, File>(
          batchRetryFileCache.get(taskId)?.filesByStudentId || [],
        )
        if (!demo) {
          studentIds.forEach((sid, idx) => {
            if (upFiles[idx]) filesByStudentId.set(sid, upFiles[idx])
          })
        }
        batchRetryFileCache.set(taskId, {
          title: examTitle,
          subject: examSubject,
          examDate: date,
          totalScore: total,
          demoMode: demo,
          filesByStudentId,
        })
      }

      const fd = new FormData()
      fd.append('subject', examSubject)
      fd.append('title', examTitle)
      fd.append('student_ids', JSON.stringify(studentIds))
      fd.append('exam_date_str', date)
      fd.append('total_score', total || '100')
      fd.append('demo_mode', String(demo))
      if (!demo) {
        for (const f of upFiles) fd.append('files', f)
      }
      const res = await authorized('/api/v1/submissions/batch-free', { method: 'POST', body: fd })
      const reader = res.body!.pipeThrough(new TextDecoderStream()).getReader()
      let buf = ''
      let received = 0
      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buf += value
        const parts = buf.split('\n\n')
        buf = parts.pop() || ''
        for (const p of parts) {
          const line = p.trim()
          if (!line.startsWith('data:')) continue
          const ev = JSON.parse(line.slice(5).trim())
          received++
          setBatchEvents((old) => [...old, ev])
          const matched = runItems.find((it) => it.student_id === ev.student_id)
          if (matched) {
            matched.status = ev.error ? 'failed' : 'succeeded'
            matched.error = ev.error ? String(ev.error).slice(0, 200) : ''
            matched.submission_id = ev.submission_id || null
          }
        }
      }
      for (const it of runItems) {
        if (it.status === 'running') {
          it.status = 'needs_check'
          it.error = '未收到回执，请先核对提交记录，避免重复调用'
        }
      }
      if (taskId !== null) {
        void api.updateTask(taskId, { items: buildMergedItems(runItems) }).catch(() => {})
      }
      setRetryTaskCtx(null)
      await loadList()
      onDataChanged()
      if (received !== studentIds.length) setUploadError('部分答卷未返回结果，请核对提交记录后再试。')
    } catch (err) {
      for (const it of runItems) {
        if (it.status === 'running') {
          it.status = 'needs_check'
          it.error = err instanceof Error ? err.message : '连接中断，请核对结果'
        }
      }
      if (taskId !== null) {
        void api
          .updateTask(taskId, {
            items: buildMergedItems(runItems),
            error_summary: err instanceof Error ? err.message : '整班并发解析失败',
          })
          .catch(() => {})
      }
      setUploadError(err instanceof Error ? err.message : '整班并发解析失败')
    } finally {
      setBatchBusy(false)
    }
  }

  const handleBatchUpload = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!title.trim()) {
      setUploadError('请填写整班试卷名称（同卷缓存将以此作为母版标识）')
      return
    }
    if (batchSelectedIds.length === 0) {
      setUploadError('请至少勾选 1 名同阶段学生')
      return
    }
    if (!batchDemo && batchFiles.length !== batchSelectedIds.length) {
      setUploadError(
        `已勾选 ${batchSelectedIds.length} 名学生，请按顺序选择对应数量的 ${batchSelectedIds.length} 份卷面文件` +
          (import.meta.env.DEV ? '，或开启无图演示批量' : ''),
      )
      return
    }
    await executeBatchGrading({
      studentIds: batchSelectedIds,
      files: batchFiles,
      examTitle: title.trim(),
      examSubject: subject,
      date: examDate,
      total: totalScore || '100',
      demo: batchDemo,
      existingTask: retryTaskCtx,
    })
  }

  // Restore review_draft checkpoints into CrossStudentQuestionReview as local unsubmitted edits.
  useEffect(() => {
    if (!pendingCheckpoint || pendingCheckpoint.doc_type !== 'review_draft' || historyLoading) return
    const targetExamId = Number(pendingCheckpoint.payload?.exam_id || 0)
    const staged = pendingCheckpoint.payload?.staged as Record<string, { score: number; question_no?: string }> | undefined
    const match = submissions.find((s) => s.exam_id === targetExamId)
    if (!match || !staged || Object.keys(staged).length === 0) {
      setUploadError('未找到该复核暂存点对应的答卷或当前无权限访问，已保留正式成绩不变。')
      onCheckpointConsumed?.()
      return
    }
    setPendingReviewRestore({
      examId: targetExamId,
      activeQNo: typeof pendingCheckpoint.payload?.activeQNo === 'string' ? pendingCheckpoint.payload.activeQNo : undefined,
      activeStudentId:
        typeof pendingCheckpoint.payload?.activeStudentId === 'number'
          ? pendingCheckpoint.payload.activeStudentId
          : null,
      staged,
    })
    void openDetail(match.id)
    onCheckpointConsumed?.()
  }, [pendingCheckpoint, historyLoading, submissions])

  // Execute failed-only task retry from TaskCenterModal: auto-runs if files are cached, else locks failed students for re-attachment.
  useEffect(() => {
    if (!pendingRetryTask) return
    const { task, retriedKeys } = pendingRetryTask
    const keySet = new Set(retriedKeys)
    const targetItems = (task.items || []).filter((it) =>
      keySet.size > 0 ? keySet.has(it.key) : it.status === 'queued',
    )
    const failedStudentIds: number[] = []
    const missingLabels: string[] = []
    for (const it of targetItems) {
      const sid = it.student_id ?? Number(String(it.key || '').replace(/^st-/, ''))
      if (Number.isFinite(sid) && sid > 0 && students.some((s) => s.id === sid)) {
        failedStudentIds.push(sid)
        missingLabels.push(it.label || `学生 #${sid}`)
      }
    }
    const taskSubject = (['math', 'physics', 'chemistry', 'biology'].includes(task.subject)
      ? task.subject
      : subject) as SubjectType
    const cleanTitle = (task.title || '').replace(/^整班批改\s*·\s*/, '').trim() || '失败项重传批改'
    setUploadTab('batch')
    setSubject(taskSubject)
    setTitle(cleanTitle)
    setBatchSelectedIds(failedStudentIds)
    setUploadError(null)
    onRetryTaskConsumed?.()

    if (failedStudentIds.length === 0) {
      setUploadError('该任务中的失败学生不在当前可访问名单中，请核对学生授权后再重试。')
      return
    }

    const cached = batchRetryFileCache.get(task.id)
    const hasAllCachedFiles = Boolean(
      cached && (cached.demoMode || failedStudentIds.every((sid) => cached.filesByStudentId.has(sid))),
    )
    const ctx: RetryTaskContext = {
      taskId: task.id,
      taskTitle: task.title,
      allItems: task.items || [],
      failedStudentIds,
      needsReattach: !hasAllCachedFiles,
      missingLabels,
    }
    setRetryTaskCtx(ctx)

    if (cached && hasAllCachedFiles) {
      const cachedFiles = cached.demoMode
        ? []
        : failedStudentIds.map((sid) => cached.filesByStudentId.get(sid)!).filter(Boolean)
      setBatchDemo(cached.demoMode)
      setBatchFiles(cachedFiles)
      setExamDate(cached.examDate)
      setTotalScore(cached.totalScore)
      void executeBatchGrading({
        studentIds: failedStudentIds,
        files: cachedFiles,
        examTitle: cached.title || cleanTitle,
        examSubject: cached.subject || taskSubject,
        date: cached.examDate,
        total: cached.totalScore,
        demo: cached.demoMode,
        existingTask: ctx,
      })
    } else {
      setBatchFiles([])
    }
  }, [pendingRetryTask, students])

  const updateQuestionField = (qId: number, patch: Record<string, unknown>) => {
    if (!selectedSub) return
    setSelectedSub({
      ...selectedSub,
      questions: selectedSub.questions.map((q) => (q.id === qId ? { ...q, ...patch } : q)),
    })
  }

  const toggleKnowledgeNode = (qId: number, nodeId: number) => {
    if (!selectedSub) return
    setSelectedSub({
      ...selectedSub,
      questions: selectedSub.questions.map((q) => {
        if (q.id !== qId) return q
        const exists = q.knowledge_node_ids.includes(nodeId)
        const nextIds = exists
          ? q.knowledge_node_ids.filter((id) => id !== nodeId)
          : [...q.knowledge_node_ids, nodeId]
        return { ...q, knowledge_node_ids: nextIds }
      }),
    })
  }

  const handleConfirmReview = async () => {
    if (!selectedSub) return
    setSaving(true)
    setSaveMessage(null)
    try {
      const updated = await api.reviewSubmission(selectedSub.id, {
        confirm: true,
        questions: selectedSub.questions.map((q) => ({
          id: q.id,
          marks: marks(q, selectedSub),
          obtained_score: Number(q.obtained_score),
          max_score: Number(q.max_score),
          is_correct: q.obtained_score >= q.max_score * 0.99,
          error_type: q.obtained_score >= q.max_score * 0.99 ? null : q.error_type || null,
          ai_analysis: q.ai_analysis,
          knowledge_node_ids: q.knowledge_node_ids,
          teacher_verified: true,
        })),
      })
      setSelectedSub(updated)
      setSaveMessage('已保存复核结果，学情已刷新。')
      await loadList()
      onDataChanged()
    } catch (err) {
      setSaveMessage(err instanceof Error ? err.message : '保存失败')
    } finally {
      setSaving(false)
    }
  }

  return {
    historyLoading,
    historyError,
    detailError,
    detailLoading,
    initialId,
    students,
    defaultSubject,
    onDataChanged,
    onOpenStudentReport,
    studentId,
    setStudentId,
    subject,
    setSubject,
    title,
    setTitle,
    examDate,
    setExamDate,
    totalScore,
    setTotalScore,
    files,
    setFiles,
    demoMode,
    setDemoMode,
    uploading,
    uploadError,
    setUploadError,
    uploadTab,
    setUploadTab,
    batchSelectedIds,
    setBatchSelectedIds,
    batchFiles,
    setBatchFiles,
    batchDemo,
    setBatchDemo,
    batchBusy,
    batchEvents,
    submissions,
    selectedSub,
    setSelectedSub,
    kg,
    saving,
    saveMessage,
    activeQId,
    setActiveQId,
    cropTarget,
    setCropTarget,
    cropVersion,
    setCropVersion,
    loadList,
    openDetail,
    handleUpload,
    batchEligible,
    batchFirstStage,
    toggleBatchStudent,
    handleBatchUpload,
    updateQuestionField,
    toggleKnowledgeNode,
    handleConfirmReview,
    pendingReviewRestore,
    clearPendingReviewRestore,
    retryTaskCtx,
    cancelRetryMode,
  }
}
