import { Check, ChevronLeft, ChevronRight, Loader2, Save, X } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Button, Pressable } from '../../components/ui'
import { marks } from '../../components/Answers'
import {
  STAGE_LABELS,
  SUBJECT_META,
  type QuestionRecord,
  type StageType,
  type SubmissionDetail,
  type SubmissionListItem,
  type SubjectType,
} from '../../types'
import { api } from '../../lib/api'
import { notifyDirtyChange, registerDirtySource } from '../../desktop/leaveGuard'
import { isHardAnomaly, needsAttention } from './reviewFlags'
import { StudentQuestionCard } from './StudentQuestionCard'

import { restoreQuestion, type ReviewRestorePayload } from './reviewDraft'

type Props = {
  open: boolean
  onClose: () => void
  examId: number
  examTitle: string
  subject: SubjectType
  stage: StageType
  currentDetail: SubmissionDetail
  submissions: SubmissionListItem[]
  onOpenSubmission: (id: number) => void
  onChanged: (submission: SubmissionDetail, questionId: number) => void
  pendingRestore?: ReviewRestorePayload | null
  onRestoreApplied?: () => void
}

function naturalCompare(a: string, b: string) {
  const na = parseInt(a, 10)
  const nb = parseInt(b, 10)
  if (!Number.isNaN(na) && !Number.isNaN(nb) && na !== nb) return na - nb
  return a.localeCompare(b, 'zh-CN')
}

export function CrossStudentQuestionReview({
  open,
  onClose,
  examId,
  examTitle,
  subject,
  stage,
  currentDetail,
  submissions,
  onOpenSubmission,
  onChanged,
  pendingRestore,
  onRestoreApplied,
}: Props) {
  const [details, setDetails] = useState<Record<number, SubmissionDetail>>({})
  const detailsRef = useRef<Record<number, SubmissionDetail>>({})
  const [failedStudents, setFailedStudents] = useState<{ id: number; name: string; error: string }[]>([])
  const failedCountRef = useRef(0)
  const [retryingFailed, setRetryingFailed] = useState(false)
  const [loadedClassKey, setLoadedClassKey] = useState('')
  const [loading, setLoading] = useState(false)
  const [loadError, setLoadError] = useState('')
  const [activeQNo, setActiveQNo] = useState('')
  const [activeStudentId, setActiveStudentId] = useState<number | null>(null)
  const [dirty, setDirty] = useState<Set<string>>(new Set())
  const dirtyRef = useRef<Set<string>>(new Set())
  const [savingKey, setSavingKey] = useState('')
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const loadGenRef = useRef(0)

  const updateDetails = useCallback(
    (updater: (prev: Record<number, SubmissionDetail>) => Record<number, SubmissionDetail>) => {
      // Eagerly compute against latest ref so synchronous callers (e.g. fast 2->Enter, findNextTarget)
      // see the merged map immediately, while functional setDetails merges cleanly against queued updates.
      const eager = updater(detailsRef.current)
      detailsRef.current = eager
      setDetails((prev) => {
        const next = updater(prev)
        detailsRef.current = next
        return next
      })
      return eager
    },
    [],
  )

  useEffect(() => {
    detailsRef.current = details
  }, [details])
  useEffect(() => {
    dirtyRef.current = dirty
    notifyDirtyChange()
  }, [dirty])
  useEffect(() => {
    if (!open) return
    return registerDirtySource({
      id: 'cross-review-' + examId,
      label: `同题复核《${examTitle}》`,
      isDirty: () => dirtyRef.current.size > 0,
      isBusy: () => Boolean(savingKey),
      discard: () => {
        dirtyRef.current = new Set()
        setDirty(new Set())
        void api.deleteCheckpoint('review_draft', 'exam-' + examId).catch(() => {})
      },
    })
  }, [open, examId, examTitle, savingKey])
  // Auto-stage unsaved score drafts into controlled local checkpoint (NEVER touches formal grades/analytics).
  useEffect(() => {
    if (!open || dirty.size === 0 || pendingRestore) return
    const timer = window.setTimeout(() => {
      const staged: ReviewRestorePayload['staged'] = {}
      dirtyRef.current.forEach((key) => {
        const [sidStr, qidStr] = key.split(':')
        const det = detailsRef.current[Number(sidStr)]
        const q = det?.questions.find((x) => x.id === Number(qidStr))
        if (q) staged[key] = {
          score: q.obtained_score,
          question_no: q.question_no,
          max_score: q.max_score,
          rubric: det.parser_provider === 'rubric' ? q.rubric : undefined,
        }
      })
      if (Object.keys(staged).length === 0) return
      void api
        .saveCheckpoint('review_draft', 'exam-' + examId, {
          subject,
          stage,
          title: `同题复核 · ${examTitle}`,
          payload: { exam_id: examId, activeQNo, activeStudentId, staged },
        })
        .catch(() => setError('暂存失败，请在关闭前确认评分或重试。'))
    }, 2000)
    return () => window.clearTimeout(timer)
  }, [open, pendingRestore, dirty, examId, examTitle, subject, stage, activeQNo, activeStudentId])
  useEffect(() => {
    failedCountRef.current = failedStudents.length
  }, [failedStudents.length])

  const classIds = useMemo(() => {
    const ids = new Set<number>([currentDetail.id])
    for (const s of submissions) {
      if (s.subject !== subject || s.stage !== stage) continue
      if (s.exam_id === examId) ids.add(s.id)
    }
    return Array.from(ids)
  }, [submissions, examId, subject, stage, currentDetail.id])

  const classKey = classIds.join(',')
  useEffect(() => {
    setLoadedClassKey('')
    if (!open) {
      setActiveQNo('')
      setActiveStudentId(null)
      return
    }
    let cancelled = false
    const gen = ++loadGenRef.current
    didInitialFocus.current = false
    setLoading(true)
    setLoadError('')
    setFailedStudents([])
    setError('')
    setNotice('')
    dirtyRef.current = new Set()
    setDirty(new Set())
    ;(async () => {
      const ids = classKey
        .split(',')
        .map((x) => Number(x))
        .filter((x) => Number.isFinite(x) && x > 0)
      const fetched = await Promise.all(
        ids.map(async (id) => {
          if (id === currentDetail.id) return { id, detail: currentDetail, err: '' }
          try {
            const det = await api.getSubmissionDetail(id)
            return { id, detail: det, err: '' }
          } catch (e) {
            return { id, detail: null, err: e instanceof Error ? e.message : '加载答卷失败' }
          }
        }),
      )
      if (cancelled || gen !== loadGenRef.current) return
      const map: Record<number, SubmissionDetail> = {}
      const failed: { id: number; name: string; error: string }[] = []
      for (const row of fetched) {
        if (row.detail) {
          map[row.detail.id] = row.detail
        } else {
          const meta = submissions.find((s) => s.id === row.id)
          failed.push({
            id: row.id,
            name: meta?.student_name || `答卷 #${row.id}`,
            error: row.err || '加载失败',
          })
        }
      }
      if (Object.keys(map).length === 0) map[currentDetail.id] = currentDetail
      detailsRef.current = map
      setDetails(map)
      failedCountRef.current = failed.length
      setFailedStudents(failed)
      setLoadedClassKey(classKey)
      setLoading(false)
    })()
    return () => {
      cancelled = true
    }
  }, [open, classKey, currentDetail.id])

  // Wait for this class, including any failed requests needed by the draft.
  useEffect(() => {
    if (!open || loading || loadedClassKey !== classKey || pendingRestore?.examId !== examId) return
    const entries = Object.entries(pendingRestore.staged || {})
    const needed = new Set(entries.map(([key]) => Number(key.split(':')[0])))
    if (failedStudents.some(({ id }) => needed.has(id))) {
      setError('部分暂存答卷尚未载入，请重试加载后恢复评分。')
      return
    }
    const next = { ...detailsRef.current }
    const nextDirty = new Set(dirtyRef.current)
    let applied = 0
    let legacy = 0
    for (const [key, item] of entries) {
      const [sid, qid] = key.split(':').map(Number)
      const det = next[sid]
      const q = det?.questions.find((x) => x.id === qid)
      if (!q || det.exam_id !== examId || det.status === 'confirmed' || nextDirty.has(key)) continue
      const restored = restoreQuestion(q, item, det.parser_provider === 'rubric')
      if (!restored) continue
      if (det.parser_provider === 'rubric' && q.rubric?.length && !item.rubric) legacy++
      next[sid] = { ...det, questions: det.questions.map((x) => x.id === qid ? restored : x) }
      nextDirty.add(key)
      applied++
    }
    detailsRef.current = next
    setDetails(next)
    dirtyRef.current = nextDirty
    setDirty(nextDirty)
    if (pendingRestore.activeQNo) setActiveQNo(pendingRestore.activeQNo)
    if (pendingRestore.activeStudentId != null) setActiveStudentId(pendingRestore.activeStudentId)
    const skipped = entries.length - applied
    setNotice(
      '已恢复 ' + applied + ' 项未提交的阅卷评分草稿，确认前不计入学情。' +
      (legacy ? '旧草稿只记录了总分，请重新评定采分点。' : '') +
      (skipped ? '已跳过 ' + skipped + ' 项已确认、已变更或不可用的记录。' : ''),
    )
    onRestoreApplied?.()
  }, [open, loading, classKey, loadedClassKey, failedStudents, pendingRestore, examId, onRestoreApplied])

  const retryFailed = useCallback(async () => {
    if (retryingFailed || failedStudents.length === 0) return
    const gen = loadGenRef.current
    setRetryingFailed(true)
    setError('')
    const stillFailed: { id: number; name: string; error: string }[] = []
    const recovered: Record<number, SubmissionDetail> = {}
    await Promise.all(
      failedStudents.map(async (st) => {
        try {
          const det = await api.getSubmissionDetail(st.id)
          recovered[det.id] = det
        } catch (e) {
          stillFailed.push({ ...st, error: e instanceof Error ? e.message : '加载答卷失败' })
        }
      }),
    )
    if (gen !== loadGenRef.current) return
    if (Object.keys(recovered).length > 0) {
      updateDetails((prev) => ({ ...prev, ...recovered }))
    }
    failedCountRef.current = stillFailed.length
    setFailedStudents(stillFailed)
    if (stillFailed.length === 0) {
      setNotice('所有失败答卷已重新加载完成。')
    } else {
      setError(`仍有 ${stillFailed.length} 名学生答卷加载失败，请稍后重试。`)
    }
    setRetryingFailed(false)
  }, [retryingFailed, failedStudents, updateDetails])

  const orderedDetails = useMemo(
    () =>
      classIds
        .map((id) => details[id])
        .filter((d): d is SubmissionDetail => Boolean(d))
        .sort((a, b) => a.student_name.localeCompare(b.student_name, 'zh-CN')),
    [classIds, details],
  )

  const questionNos = useMemo(() => {
    const set = new Set<string>()
    for (const d of orderedDetails) for (const q of d.questions) set.add(q.question_no)
    return Array.from(set).sort(naturalCompare)
  }, [orderedDetails])

  const questionAnomalyCounts = useMemo(() => {
    const counts: Record<string, { hard: number; attention: number; total: number }> = {}
    for (const qno of questionNos) {
      let hard = 0
      let attention = 0
      let total = 0
      for (const d of orderedDetails) {
        const q = d.questions.find((x) => x.question_no === qno)
        if (!q) continue
        total += 1
        if (isHardAnomaly(q)) hard += 1
        if (needsAttention(q)) attention += 1
      }
      counts[qno] = { hard, attention, total }
    }
    return counts
  }, [orderedDetails, questionNos])

  const findNextTarget = useCallback(
    (map: Record<number, SubmissionDetail>, afterStudentId: number | null, afterQNo: string) => {
      // Derive ordered students & questionNos directly from `map` so concurrently retried students are included
      const mapDetails = classIds
        .map((id) => map[id])
        .filter((d): d is SubmissionDetail => Boolean(d))
        .sort((a, b) => a.student_name.localeCompare(b.student_name, 'zh-CN'))
      const qSet = new Set<string>()
      for (const d of mapDetails) for (const q of d.questions) qSet.add(q.question_no)
      const qNos = Array.from(qSet).sort(naturalCompare)
      const flat: { studentId: number; qNo: string }[] = []
      for (const qno of qNos) {
        for (const d of mapDetails) {
          const q = d.questions.find((x) => x.question_no === qno)
          if (q && needsAttention(q)) flat.push({ studentId: d.id, qNo: qno })
        }
      }
      if (flat.length === 0) return null
      const idx = flat.findIndex((x) => x.studentId === afterStudentId && x.qNo === afterQNo)
      return flat[(idx + 1) % flat.length]
    },
    [classIds],
  )

  const findFirstTargetForQuestion = useCallback(
    (map: Record<number, SubmissionDetail>, qno: string) => {
      for (const d of orderedDetails) {
        const q = map[d.id]?.questions.find((x) => x.question_no === qno)
        if (q && needsAttention(q)) return d.id
      }
      for (const d of orderedDetails) {
        if (map[d.id]?.questions.some((x) => x.question_no === qno)) return d.id
      }
      return null
    },
    [orderedDetails],
  )

  // Pick initial question & student as soon as class details load.
  useEffect(() => {
    if (!open || loading || orderedDetails.length === 0) return
    if (activeQNo && questionNos.includes(activeQNo)) {
      if (activeStudentId == null || !details[activeStudentId]) {
        setActiveStudentId(findFirstTargetForQuestion(details, activeQNo))
      }
      return
    }
    let pickQ = questionNos[0] || ''
    let pickedStudent: number | null = null
    outer: for (const qno of questionNos) {
      for (const d of orderedDetails) {
        const q = d.questions.find((x) => x.question_no === qno)
        if (q && needsAttention(q)) {
          pickQ = qno
          pickedStudent = d.id
          break outer
        }
      }
    }
    if (!pickQ) return
    setActiveQNo(pickQ)
    setActiveStudentId(pickedStudent ?? orderedDetails[0]?.id ?? null)
  }, [
    open,
    loading,
    orderedDetails,
    questionNos,
    activeQNo,
    activeStudentId,
    details,
    findFirstTargetForQuestion,
  ])

  const activeQuestion = useMemo(() => {
    if (!activeStudentId || !activeQNo) return null
    return details[activeStudentId]?.questions.find((q) => q.question_no === activeQNo) || null
  }, [details, activeStudentId, activeQNo])

  const selectQuestion = useCallback(
    (qno: string) => {
      setActiveQNo(qno)
      setNotice('')
      setError('')
      setActiveStudentId(findFirstTargetForQuestion(details, qno))
    },
    [details, findFirstTargetForQuestion],
  )

  const editCard = useCallback((studentId: number, qId: number, patch: Partial<QuestionRecord>) => {
    if (savingKey) return
    updateDetails((prev) => {
      const det = prev[studentId]
      if (det?.status !== 'review_needed') return prev
      return {
        ...prev,
        [studentId]: {
          ...det,
          questions: det.questions.map((q) => {
            if (q.id !== qId) return q
            const updated = { ...q, ...patch }
            return { ...updated, is_correct: updated.obtained_score >= updated.max_score }
          }),
        },
      }
    })
    dirtyRef.current = new Set(dirtyRef.current).add(`${studentId}:${qId}`)
    setDirty((prev) => new Set(prev).add(`${studentId}:${qId}`))
    setNotice('')
    setError('')
  }, [savingKey, updateDetails])

  const clearConfirmedDraft = useCallback((key: string) => {
    const next = new Set(dirtyRef.current)
    if (!next.delete(key)) return
    dirtyRef.current = next
    setDirty(next)
    if (next.size === 0) void api.deleteCheckpoint('review_draft', 'exam-' + examId).catch(() => {})
  }, [examId])

  const confirmCard = useCallback(
    async (studentId: number, qId: number) => {
      const det = detailsRef.current[studentId]
      const q = det?.questions.find((x) => x.id === qId)
      if (!det || !q || det.status !== 'review_needed' || savingKey) return
      const gen = loadGenRef.current
      const key = `${studentId}:${qId}`
      setSavingKey(key)
      setError('')
      setNotice('')
      try {
        const updated = await api.reviewSubmission(det.id, {
          expected_review_version: det.review_version,
          confirm: true,
          confirm_question_ids: [qId],
          questions: [{
            id: q.id,
            appeal_id: q.appeal_id,
            marks: marks(q, det),
            obtained_score: Number(q.obtained_score),
            max_score: Number(q.max_score),
            is_correct: q.obtained_score >= q.max_score,
            error_type: q.is_correct ? null : q.error_type || null,
            ai_analysis: q.ai_analysis,
            knowledge_node_ids: q.knowledge_node_ids,
            teacher_verified: true,
          }],
        })
        if (gen !== loadGenRef.current) return
        // Merge ONLY the confirmed student into the latest details map so concurrent retries are never overwritten
        const mergedMap = updateDetails((prev) => {
          const curDet = prev[studentId] || det
          return {
            ...prev,
            [studentId]: {
              ...updated,
              questions: updated.questions.map((row) =>
                dirtyRef.current.has(`${studentId}:${row.id}`) && row.id !== qId
                  ? curDet.questions.find((draft) => draft.id === row.id) || row
                  : row,
              ),
            },
          }
        })
        clearConfirmedDraft(key)
        onChanged(updated, qId)
        const next = findNextTarget(mergedMap, studentId, activeQNo)
        if (next) {
          setActiveQNo(next.qNo)
          setActiveStudentId(next.studentId)
          setNotice(
            `已确认 ${updated.student_name} 第 ${q.question_no} 题，自动跳转：${mergedMap[next.studentId]?.student_name || ''} · 第 ${next.qNo} 题`,
          )
        } else {
          setNotice(
            failedCountRef.current > 0
              ? `已确认 ${updated.student_name} 第 ${q.question_no} 题；已载入答卷暂无异常卡，但仍有 ${failedCountRef.current} 名学生答卷加载失败待重试。`
              : `已确认 ${updated.student_name} 第 ${q.question_no} 题，全部异常卡复核完成。`,
          )
        }
      } catch (e) {
        setError(e instanceof Error ? e.message : '保存确认失败')
      } finally {
        setSavingKey('')
      }
    },
    [savingKey, activeQNo, findNextTarget, onChanged, updateDetails, clearConfirmedDraft],
  )

  const cleanTargetsForActiveQ = useMemo(() => {
    if (!activeQNo) return []
    const out: { studentId: number; q: QuestionRecord; det: SubmissionDetail }[] = []
    for (const d of orderedDetails) {
      const det = details[d.id]
      const q = det?.questions.find((x) => x.question_no === activeQNo)
      if (!det || !q || det.status !== 'review_needed') continue
      if (q.teacher_verified || isHardAnomaly(q) || needsAttention(q)) continue
      out.push({ studentId: d.id, q, det })
    }
    return out
  }, [activeQNo, orderedDetails, details])

  const bulkConfirmClean = useCallback(async () => {
    if (!activeQNo || savingKey || cleanTargetsForActiveQ.length === 0) return
    const gen = loadGenRef.current
    setSavingKey('bulk')
    setError('')
    setNotice('')
    let done = 0
    try {
      for (const target of cleanTargetsForActiveQ) {
        const updated = await api.reviewSubmission(target.det.id, {
          expected_review_version: target.det.review_version,
          confirm: true,
          confirm_question_ids: [target.q.id],
          questions: [{
            id: target.q.id,
            appeal_id: target.q.appeal_id,
            marks: marks(target.q, target.det),
            obtained_score: Number(target.q.obtained_score),
            max_score: Number(target.q.max_score),
            is_correct: target.q.obtained_score >= target.q.max_score,
            error_type: target.q.is_correct ? null : target.q.error_type || null,
            ai_analysis: target.q.ai_analysis,
            knowledge_node_ids: target.q.knowledge_node_ids,
            teacher_verified: true,
          }],
        })
        if (gen !== loadGenRef.current) return
        updateDetails((prev) => {
          const curDet = prev[target.studentId] || target.det
          return {
            ...prev,
            [target.studentId]: {
              ...updated,
              questions: updated.questions.map((row) =>
                dirtyRef.current.has(`${target.studentId}:${row.id}`) && row.id !== target.q.id
                  ? curDet.questions.find((draft) => draft.id === row.id) || row
                  : row,
              ),
            },
          }
        })
        const key = `${target.studentId}:${target.q.id}`
        clearConfirmedDraft(key)
        onChanged(updated, target.q.id)
        done += 1
      }
      setNotice(`已批量确认第 ${activeQNo} 题 ${done} 份无异常作答，异常卡均已保留待复核。`)
    } catch (e) {
      setError(`批量确认已完成 ${done} 份后中断：${e instanceof Error ? e.message : '保存失败'}`)
    } finally {
      setSavingKey('')
    }
  }, [activeQNo, savingKey, cleanTargetsForActiveQ, onChanged, updateDetails, clearConfirmedDraft])

  // Keyboard fast review: 0-9 score, Enter confirm + auto jump, ←/→ or J/K student, A/D question, Esc close.
  useEffect(() => {
    if (!open) return
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null
      const tag = target?.tagName
      if (
        tag === 'INPUT' ||
        tag === 'TEXTAREA' ||
        tag === 'SELECT' ||
        target?.isContentEditable ||
        e.isComposing ||
        e.ctrlKey ||
        e.metaKey ||
        e.altKey
      ) {
        return
      }
      if (e.key === 'Escape') {
        e.preventDefault()
        onClose()
        return
      }
      if (!activeQuestion || activeStudentId == null) return
      const interactive = target?.closest('button, a, summary, input, textarea, select, [role="button"]')
      if (e.key === 'Enter') {
        // Never hijack Enter on native buttons/links (e.g. Close button); only confirm when focused inside card workspace
        if (interactive || !target?.closest('[data-review-workspace="true"]')) {
          return
        }
        e.preventDefault()
        if (!savingKey) void confirmCard(activeStudentId, activeQuestion.id)
        return
      }
      if (interactive) return
      if (/^[0-9]$/.test(e.key)) {
        e.preventDefault()
        const num = Math.min(activeQuestion.max_score, Number(e.key))
        if (details[activeStudentId]?.parser_provider === 'rubric' && activeQuestion.rubric?.length) {
          setError('请逐项评定当前题的采分点')
          return
        }
        editCard(activeStudentId, activeQuestion.id, { obtained_score: num })
        return
      }
      if (e.key === 'a' || e.key === 'A' || e.key === 'd' || e.key === 'D') {
        e.preventDefault()
        if (!questionNos.length) return
        const qi = questionNos.indexOf(activeQNo)
        const step = e.key.toLowerCase() === 'd' ? 1 : -1
        const nextQ = questionNos[(qi + step + questionNos.length) % questionNos.length]
        if (nextQ) selectQuestion(nextQ)
        return
      }
      if (e.key === 'ArrowRight' || e.key === 'ArrowLeft' || e.key === 'j' || e.key === 'J' || e.key === 'k' || e.key === 'K') {
        e.preventDefault()
        const idx = orderedDetails.findIndex((d) => d.id === activeStudentId)
        if (idx < 0) return
        const step = e.key === 'ArrowRight' || e.key.toLowerCase() === 'j' ? 1 : -1
        const next = orderedDetails[(idx + step + orderedDetails.length) % orderedDetails.length]
        if (next) setActiveStudentId(next.id)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [open, activeQuestion, activeStudentId, activeQNo, questionNos, selectQuestion, orderedDetails, details, editCard, confirmCard, savingKey, onClose])

  const jumpAnomaly = (direction: 1 | -1) => {
    const flat: { studentId: number; qNo: string }[] = []
    for (const qno of questionNos) {
      for (const d of orderedDetails) {
        const q = details[d.id]?.questions.find((x) => x.question_no === qno)
        if (q && needsAttention(q)) flat.push({ studentId: d.id, qNo: qno })
      }
    }
    if (flat.length === 0) {
      setNotice(
        failedStudents.length > 0
          ? `已载入答卷暂无异常卡，但仍有 ${failedStudents.length} 名学生答卷加载失败，请先重试加载。`
          : '当前全部题卡均已复核，无异常卡。',
      )
      return
    }
    const idx = flat.findIndex((x) => x.studentId === activeStudentId && x.qNo === activeQNo)
    const base = idx < 0 ? (direction > 0 ? -1 : 0) : idx
    const next = flat[(base + direction + flat.length) % flat.length]
    setActiveQNo(next.qNo)
    setActiveStudentId(next.studentId)
    setNotice('')
    setError('')
  }

  const panel = useRef<HTMLDialogElement>(null)
  const didInitialFocus = useRef(false)
  useEffect(() => {
    const el = panel.current
    if (!open || !el) {
      didInitialFocus.current = false
      return
    }
    el.showModal()
    return () => {
      didInitialFocus.current = false
      el.close()
    }
  }, [open])
  useEffect(() => {
    if (!open || loading) return
    const focusedCard = panel.current?.querySelector<HTMLElement>('[data-focused="true"]')
    focusedCard?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
    panel.current?.querySelector('button[aria-pressed="true"]')?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
    // Place initial focus on the active review card (not the Close button) so 0-9 + Enter fast review works immediately
    if (!didInitialFocus.current && activeStudentId != null && activeQNo && focusedCard) {
      didInitialFocus.current = true
      focusedCard.focus({ preventScroll: true })
    } else if (
      focusedCard &&
      document.activeElement instanceof HTMLElement &&
      document.activeElement.closest('[data-review-workspace="true"]') &&
      !focusedCard.contains(document.activeElement)
    ) {
      focusedCard.focus({ preventScroll: true })
    }
  }, [activeStudentId, activeQNo, loading, open, orderedDetails.length])
  if (!open) return null

  const activeIndex = orderedDetails.findIndex((d) => d.id === activeStudentId)
  const totalAttention = Object.values(questionAnomalyCounts).reduce((sum, c) => sum + c.attention, 0)
  const hardTotal = Object.values(questionAnomalyCounts).reduce((sum, c) => sum + c.hard, 0)
  const sm = SUBJECT_META[subject]

  return (
    <dialog ref={panel} aria-label="整班同题横向复核台" onCancel={e => { e.preventDefault(); onClose() }}
      className="m-auto w-full max-w-none max-h-none bg-transparent backdrop:bg-slate-900/55 backdrop:backdrop-blur-sm p-2 sm:p-4">
      <div
        className="mx-auto w-full max-w-[1440px] h-[94dvh] bg-slate-50 rounded-2xl shadow-2xl border border-slate-200 overflow-hidden flex flex-col"
      >
        <div className="ui-glass-bar px-4 sm:px-5 py-3 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2 shrink-0">
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <h2 className="text-sm sm:text-base font-bold text-slate-900">整班同题横向平铺复核台</h2>
              <span className={`text-[11px] px-2.5 py-0.5 rounded-full font-semibold ${sm.bgSoft} ${sm.text}`}>
                {STAGE_LABELS[stage]} · {sm.label}
              </span>
              <span className="text-[11px] text-slate-500 truncate max-w-[280px]">{examTitle}</span>
            </div>
            <div className="text-[11px] text-slate-500 mt-0.5 flex flex-wrap items-center gap-2">
              <span>
                已载入 {orderedDetails.length} / {classIds.length} 名学生
              </span>
              {failedStudents.length > 0 && (
                <span className="px-2 py-0.5 rounded-full bg-rose-50 border border-rose-200 text-rose-700 font-semibold">
                  {failedStudents.length} 份加载失败
                </span>
              )}
              <span className="text-slate-500" aria-hidden="true">·</span>
              <span>{questionNos.length} 道题</span>
              <span className="text-slate-500" aria-hidden="true">·</span>
              <span className="text-rose-700 font-semibold">异常 {hardTotal} 处</span>
              <span className="text-slate-400">待复核 {totalAttention} 卡</span>
            </div>
          </div>
          <div className="flex items-center gap-2">
            {activeStudentId != null && (
              <Button variant="glass" size="sm"
                type="button"
                onClick={() => {
                  onClose()
                  onOpenSubmission(activeStudentId)
                }}
              >
                打开该生单份工作台
              </Button>
            )}
            <Button variant="glass" size="sm"
              type="button"
              aria-label="关闭整班同题复核台"
              onClick={onClose}
            >
              <X className="w-4 h-4" />
            </Button>
          </div>
        </div>

        {/* Question pill strip with anomaly red dots */}
        <div className="bg-slate-50/90 px-4 sm:px-5 py-2.5 border-b border-slate-200 flex items-center gap-2 overflow-x-auto shrink-0">
          <span className="text-[11px] font-semibold text-slate-500 shrink-0">题号：</span>
          {questionNos.map((qno) => {
            const c = questionAnomalyCounts[qno] || { hard: 0, attention: 0, total: 0 }
            const isActive = activeQNo === qno
            return (
              <Pressable aria-pressed={isActive}
                key={qno}
                type="button"
                onClick={() => selectQuestion(qno)}
                className={`relative shrink-0 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full border text-xs font-semibold transition-all ${
                  isActive
                    ? 'bg-slate-900 text-white border-slate-900 shadow-xs'
                    : c.hard > 0
                      ? 'bg-rose-50 text-rose-800 border-rose-200 hover:bg-rose-100'
                      : c.attention > 0
                        ? 'bg-sky-50 text-sky-800 border-sky-200 hover:bg-sky-100'
                        : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
                }`}
              >
                第 {qno} 题
                {c.hard > 0 ? (
                  <span className="inline-flex items-center gap-0.5">
                    <i className="w-2 h-2 rounded-full bg-rose-500 inline-block" />
                    <span className="text-[10px]">{c.hard}</span>
                  </span>
                ) : c.attention > 0 ? (
                  <i className="w-1.5 h-1.5 rounded-full bg-sky-500 inline-block" />
                ) : (
                  <Check className="w-3 h-3 text-emerald-600" />
                )}
              </Pressable>
            )
          })}
          {questionNos.length === 0 && !loading && <span className="text-xs text-slate-400">暂无题目</span>}
        </div>

        {/* Main horizontal cards workspace */}
        <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-3">
          {loading ? (
            <div className="h-full flex items-center justify-center text-xs text-slate-500 gap-2">
              <Loader2 className="w-4 h-4 animate-spin" /> 正在加载整班同题答卷…
            </div>
          ) : loadError ? (
            <div
              role="alert"
              className="rounded-xl bg-rose-50 border border-rose-200 p-3 text-xs text-rose-700"
            >
              {loadError}
            </div>
          ) : orderedDetails.length === 0 || !activeQNo ? (
            <div className="h-full flex items-center justify-center text-xs text-slate-400">
              当前试卷暂无同班学生答卷，请先完成整班上传或批量导入。
            </div>
          ) : (
            <>
              <div className="bg-slate-50/90 rounded-xl border border-slate-200 px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2">
                <div className="text-xs text-slate-700 min-w-0">
                  <span className="font-bold text-slate-900 mr-2">第 {activeQNo} 题</span>
                  <span className="text-slate-500">
                    {orderedDetails.length} 份作答横向对比 · 当前焦点：
                    <b className="text-teal-800">{orderedDetails[activeIndex]?.student_name || '未选择'}</b>
                    {activeQuestion && `（${activeQuestion.obtained_score}/${activeQuestion.max_score} 分）`}
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <Button variant="glass" size="sm"
                    type="button"
                    onClick={() => jumpAnomaly(-1)}
                  >
                    <ChevronLeft className="w-3.5 h-3.5" /> 上一异常
                  </Button>
                  <Button variant="glass" size="sm"
                    type="button"
                    onClick={() => jumpAnomaly(1)}
                  >
                    下一异常 <ChevronRight className="w-3.5 h-3.5" />
                  </Button>
                  {cleanTargetsForActiveQ.length > 0 && (
                    <Button variant="glass" size="sm"
                      type="button"
                      loading={savingKey === 'bulk'}
                      disabled={Boolean(savingKey && savingKey !== 'bulk')}
                      onClick={() => void bulkConfirmClean()}
                    >
                      批量确认无异常 ({cleanTargetsForActiveQ.length})
                    </Button>
                  )}
                  <Button variant="primary" size="sm"
                    type="button"
                    loading={Boolean(savingKey)}
                    disabled={!activeQuestion || activeStudentId == null || details[activeStudentId]?.status !== 'review_needed'}
                    onClick={() =>
                      activeQuestion &&
                      activeStudentId != null &&
                      void confirmCard(activeStudentId, activeQuestion.id)
                    }
                  >
                    {!savingKey && <Save className="w-3.5 h-3.5" />}
                    确认本题<span className="hidden sm:inline"> (Enter)</span>
                  </Button>
                </div>
              </div>

              {failedStudents.length > 0 && (
                <div
                  role="alert"
                  className="rounded-xl bg-rose-50 border border-rose-200 px-3.5 py-2.5 text-xs text-rose-800 flex flex-wrap items-center justify-between gap-2"
                >
                  <span>
                    有 {failedStudents.length} 名学生答卷未能加载（
                    {failedStudents.map((f) => f.name).join('、')}
                    ），请先重试加载，避免遗漏阅卷。
                  </span>
                  <Button
                    variant="glass"
                    size="sm"
                    type="button"
                    loading={retryingFailed}
                    onClick={() => void retryFailed()}
                  >
                    重试加载失败答卷
                  </Button>
                </div>
              )}

              {(notice || error) && (
                <div
                  role={error ? 'alert' : 'status'}
                  className={`rounded-xl px-3.5 py-2 text-xs border ${
                    error
                      ? 'bg-rose-50 border-rose-200 text-rose-700'
                      : 'bg-emerald-50 border-emerald-200 text-emerald-800'
                  }`}
                >
                  {error || notice}
                </div>
              )}

              <div
                data-review-workspace="true"
                tabIndex={-1}
                className="flex gap-3 overflow-x-auto pb-2 pt-1 outline-none"
              >
                {orderedDetails.map((d) => {
                  const q = d.questions.find((x) => x.question_no === activeQNo)
                  if (!q) {
                    return (
                      <div
                        key={d.id}
                        className="shrink-0 w-[240px] rounded-2xl border border-dashed border-slate-200 bg-white/70 p-5 text-center text-xs text-slate-400 self-stretch"
                      >
                        {d.student_name}
                        <div className="mt-1">未识别到第 {activeQNo} 题</div>
                      </div>
                    )
                  }
                  const key = `${d.id}:${q.id}`
                  return (
                    <StudentQuestionCard
                      key={d.id}
                      detail={d}
                      q={q}
                      isFocused={activeStudentId === d.id}
                      dirty={dirty.has(key)}
                      saving={savingKey === key}
                      onFocus={() => setActiveStudentId(d.id)}
                      change={patch => editCard(d.id, q.id, patch)}
                    />
                  )
                })}
                {failedStudents.map((st) => (
                  <div
                    key={`failed-${st.id}`}
                    className="shrink-0 w-[240px] rounded-2xl border border-rose-200 bg-rose-50/60 p-4 flex flex-col justify-between gap-3 text-xs text-rose-800"
                  >
                    <div className="space-y-1">
                      <div className="font-semibold text-rose-900">{st.name}</div>
                      <div className="text-[11px] text-rose-700">答卷加载失败：{st.error}</div>
                    </div>
                    <Button
                      variant="glass"
                      size="sm"
                      type="button"
                      loading={retryingFailed}
                      onClick={() => void retryFailed()}
                    >
                      重试加载
                    </Button>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>

        <div className="bg-white border-t border-slate-200 px-4 sm:px-5 py-2.5 text-[11px] text-slate-500 hidden sm:flex flex-wrap items-center justify-between gap-2 shrink-0">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <span>
              <kbd className="px-1.5 py-0.5 bg-slate-100 border border-slate-300 rounded font-mono text-slate-700">
                0-9
              </kbd>{' '}
              改分
            </span>
            <span>
              <kbd className="px-1.5 py-0.5 bg-slate-100 border border-slate-300 rounded font-mono text-slate-700">
                Enter
              </kbd>{' '}
              确认当前卡并自动跳下一异常卡
            </span>
            <span>
              <kbd className="px-1.5 py-0.5 bg-slate-100 border border-slate-300 rounded font-mono text-slate-700">
                ←/→
              </kbd>{' '}
              切换学生
            </span>
            <span>
              <kbd className="px-1.5 py-0.5 bg-slate-100 border border-slate-300 rounded font-mono text-slate-700">
                Esc
              </kbd>{' '}
              关闭
            </span>
          </div>
          <div className="flex items-center gap-2 text-[10.5px]">
            <span className="inline-flex items-center gap-1">
              <i className="w-2.5 h-2.5 rounded-sm border-2 border-emerald-500 inline-block" /> 命中
            </span>
            <span className="inline-flex items-center gap-1">
              <i className="w-2.5 h-2.5 rounded-sm border-2 border-sky-500 inline-block" /> 部分/待阅
            </span>
            <span className="inline-flex items-center gap-1">
              <i className="w-2.5 h-2.5 rounded-sm border-2 border-rose-500 inline-block" /> 未中
            </span>
            <span className="text-slate-400">采分点标记</span>
          </div>
        </div>
      </div>
    </dialog>
  )
}
