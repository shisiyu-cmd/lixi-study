import { useEffect, useRef, useState } from 'react'
import { marks } from '../../components/Answers'
import { notifyDirtyChange, registerDirtySource } from '../../desktop/leaveGuard'
import { api, authorized } from '../../lib/api'
import {
  type KnowledgeGraph,
  type Student,
  type SubjectType,
  type SubmissionDetail,
  type SubmissionListItem,
} from '../../types'

export interface Props {
  initialId?: number
  students: Student[]
  defaultSubject: SubjectType
  onDataChanged: () => void
  onOpenStudentReport?: (studentId: number, subject: SubjectType) => void
}

export function useGrading({
  initialId,
  students,
  defaultSubject,
  onDataChanged,
  onOpenStudentReport,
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
    setBatchBusy(true)
    setUploadError(null)
    setBatchEvents([])
    const studentMap = new Map(students.map((s) => [s.id, s]))
    const taskItems = batchSelectedIds.map((sid, idx) => ({
      key: `st-${sid}`,
      label: `${studentMap.get(sid)?.name || `学生 #${sid}`}${!batchDemo && batchFiles[idx] ? ` · ${batchFiles[idx].name}` : ''}`,
      student_id: sid,
      submission_id: null as number | null,
      status: 'running' as 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled' | 'needs_check',
      error: '',
      attempts: 1,
    }))
    let taskId: number | null = null
    try {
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
          subject,
          title: `整班批改 · ${title.trim()}`,
          operation_id: `batch-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
          provider_id: providerId,
          model_name: modelName,
          items: taskItems,
        })
        taskId = createdTask.id
      } catch {
        // Best-effort task tracking; never block upload
      }
      const fd = new FormData()
      fd.append('subject', subject)
      fd.append('title', title.trim())
      fd.append('student_ids', JSON.stringify(batchSelectedIds))
      fd.append('exam_date_str', examDate)
      fd.append('total_score', totalScore || '100')
      fd.append('demo_mode', String(batchDemo))
      if (!batchDemo) {
        for (const f of batchFiles) fd.append('files', f)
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
          const matched = taskItems.find((it) => it.student_id === ev.student_id)
          if (matched) {
            matched.status = ev.error ? 'failed' : 'succeeded'
            matched.error = ev.error ? String(ev.error).slice(0, 200) : ''
            matched.submission_id = ev.submission_id || null
          }
        }
      }
      for (const it of taskItems) {
        if (it.status === 'running') {
          it.status = 'needs_check'
          it.error = '未收到回执，请先核对提交记录，避免重复调用'
        }
      }
      if (taskId !== null) {
        void api.updateTask(taskId, { items: taskItems }).catch(() => {})
      }
      await loadList()
      onDataChanged()
      if (received !== batchSelectedIds.length) setUploadError('部分答卷未返回结果，请核对提交记录后再试。')
    } catch (err) {
      for (const it of taskItems) {
        if (it.status === 'running') {
          it.status = 'needs_check'
          it.error = err instanceof Error ? err.message : '连接中断，请核对结果'
        }
      }
      if (taskId !== null) {
        void api
          .updateTask(taskId, {
            items: taskItems,
            error_summary: err instanceof Error ? err.message : '整班并发解析失败',
          })
          .catch(() => {})
      }
      setUploadError(err instanceof Error ? err.message : '整班并发解析失败')
    } finally {
      setBatchBusy(false)
    }
  }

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
  }
}
