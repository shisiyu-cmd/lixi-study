import { Check, ChevronLeft, ChevronRight, Loader2, Save, X } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Button, Pressable } from '../../components/ui'
import { applyScoreShortcut, buildQuestionReviewPayload } from '../../components/Answers'
import {
  STAGE_LABELS,
  SUBJECT_META,
  type QuestionRecord,
  type StageType,
  type SubmissionDetail,
  type SubmissionListItem,
  type SubjectType,
} from '../../types'
import { ApiError, api } from '../../lib/api'
import { notifyDirtyChange, registerDirtySource } from '../../desktop/leaveGuard'
import { isHardAnomaly, needsAttention } from './reviewFlags'
import { StudentQuestionCard } from './StudentQuestionCard'

import { applyStaged, readStaged, type Staged, type ReviewRestorePayload } from './reviewDraft'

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
  const checkpointVersionRef = useRef(0)
  const editedKeys = useRef(new Set<string>())
  const needsSave = useRef(false)
  const [writing, setWriting] = useState(false)
  const [checkpointReady, setCheckpointReady] = useState(false)
  const [saveFailed, setSaveFailed] = useState(false)
  const [leaving, setLeaving] = useState<'close' | number | null>(null)
  const [deferred, setDeferred] = useState(false)
  const [selectedKeys, setSelectedKeys] = useState(new Set<string>())
  const [checkpointConflict, setCheckpointConflict] = useState<{
    message: string
    serverVersion: number
    isDeleted: boolean
    conflictId?: number
    localStaged: Staged
    serverStaged: ReviewRestorePayload['staged']
    diffs: { key: string; studentName: string; qNo: string; localScore: number | null; serverScore: number | null }[]
  } | null>(null)
  const checkpointConflictRef = useRef(false)
  const [resolvingConflict, setResolvingConflict] = useState(false)

  const blocked = !checkpointReady || !!checkpointConflict || resolvingConflict || writing || saveFailed

  const nextOpId = useCallback((prefix: string) => {
    const rnd = typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
    return `${prefix}-${examId}-${rnd}`.slice(0, 78)
  }, [examId])

  const buildStagedMap = useCallback((): ReviewRestorePayload['staged'] => {
    const staged: ReviewRestorePayload['staged'] = {}
    dirtyRef.current.forEach((key) => {
      const [sidStr, qidStr] = key.split(':')
      const det = detailsRef.current[Number(sidStr)]
      const q = det?.questions.find((x) => x.id === Number(qidStr))
      if (q) {
        staged[key] = {
          score: q.obtained_score,
          review_version: det.review_version,
          question_no: q.question_no,
          max_score: q.max_score,
          rubric: det.parser_provider === 'rubric' ? q.rubric : undefined,
        }
      }
    })
    return staged
  }, [])

  const computeConflictDiffs = useCallback(
    (localStaged: ReviewRestorePayload['staged'], serverStaged: ReviewRestorePayload['staged']) => {
      const keys = new Set<string>([...Object.keys(localStaged), ...Object.keys(serverStaged)])
      const diffs: { key: string; studentName: string; qNo: string; localScore: number | null; serverScore: number | null }[] = []
      keys.forEach((k) => {
        const loc = localStaged[k]
        const srv = serverStaged[k]
        if (loc && srv && loc.score === srv.score && JSON.stringify(loc.rubric) === JSON.stringify(srv.rubric)) return
        const [sidStr] = k.split(':')
        const det = detailsRef.current[Number(sidStr)]
        diffs.push({
          key: k,
          studentName: det?.student_name || `答卷 #${sidStr}`,
          qNo: loc?.question_no || srv?.question_no || '?',
          localScore: loc ? loc.score : null,
          serverScore: srv ? srv.score : null,
        })
      })
      return diffs
    },
    [],
  )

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
    checkpointConflictRef.current = checkpointConflict !== null
    notifyDirtyChange()
  }, [checkpointConflict])
  const showComparison = useCallback((local: Staged, server: Staged, version: number, deleted: boolean,
                                      conflictId: number | undefined, message: string) => {
    setSelectedKeys(new Set())
    setDeferred(false)
    setNotice('')
    setCheckpointConflict({
      localStaged: local, serverStaged: server, serverVersion: version, isDeleted: deleted,
      conflictId, message, diffs: computeConflictDiffs(local, server),
    })
  }, [computeConflictDiffs])

  const showSaveConflict = useCallback(async (err: ApiError, local: Staged, gen: number) => {
    const conflictId = typeof err.data?.conflict_id === 'number' ? err.data.conflict_id : undefined
    try {
      const latest = await api.getCheckpoint('review_draft', 'exam-' + examId)
      if (gen !== loadGenRef.current) return
      showComparison(local, readStaged(latest, examId), latest.checkpoint_version, latest.is_deleted,
        conflictId, err.message || '主暂存已变更，已暂停自动保存。')
    } catch {
      if (gen !== loadGenRef.current) return
      showComparison(local, {}, -1, false, conflictId, '无法读取主暂存，已暂停写入。请重试加载最新暂存。')
    }
  }, [examId, showComparison])

  useEffect(() => {
    if (!open) return
    return registerDirtySource({
      id: 'cross-review-' + examId,
      label: `同题复核《${examTitle}》`,
      isDirty: () => needsSave.current || checkpointConflictRef.current,
      isBusy: () => Boolean(savingKey) || resolvingConflict || writing,
      // Leaving a comparison must never delete another window's saved work.
      discard: () => {
        needsSave.current = false
        checkpointConflictRef.current = false
        setCheckpointConflict(null)
      },
    })
  }, [open, examId, examTitle, savingKey, resolvingConflict, writing])

  // Closing within the debounce window must flush the last keystroke first.
  const requestLeave = useCallback((destination: 'close' | number) => {
    if (savingKey || resolvingConflict) return
    if (saveFailed && !window.confirm('本次修改暂存失败。确定放弃未保存的修改并关闭吗？')) return
    if (!saveFailed && (writing || needsSave.current)) {
      setLeaving(destination)
      return
    }
    onClose()
    if (typeof destination === 'number') onOpenSubmission(destination)
  }, [savingKey, resolvingConflict, saveFailed, writing, onClose, onOpenSubmission])

  useEffect(() => {
    if (!open || leaving == null || writing) return
    if (checkpointConflict || saveFailed) setLeaving(null)
    else if (!needsSave.current) {
      setLeaving(null)
      requestLeave(leaving)
    }
  }, [open, leaving, writing, checkpointConflict, saveFailed, requestLeave])

  // Restores and focus changes never schedule writes. Serialize confirmation, saving and cleanup.
  useEffect(() => {
    if (!open || blocked || savingKey || !needsSave.current) return
    const timer = window.setTimeout(async () => {
      if (!needsSave.current || checkpointConflictRef.current) return
      const gen = loadGenRef.current
      const staged = buildStagedMap()
      const changed = Object.fromEntries(Object.entries(staged).filter(([key]) => editedKeys.current.has(key)))
      const opts = { expected_checkpoint_version: checkpointVersionRef.current, operation_id: nextOpId('cp') }
      setWriting(true)
      needsSave.current = false
      try {
        const result = dirtyRef.current.size
          ? await api.saveCheckpoint('review_draft', 'exam-' + examId, {
              ...opts, subject, stage, title: `同题复核 · ${examTitle}`,
              payload: { exam_id: examId, activeQNo, activeStudentId, staged },
            })
          : await api.deleteCheckpoint('review_draft', 'exam-' + examId, opts)
        if (gen !== loadGenRef.current) return
        checkpointVersionRef.current = result.checkpoint_version ?? opts.expected_checkpoint_version
        editedKeys.current.clear()
        notifyDirtyChange()
      } catch (err) {
        if (gen !== loadGenRef.current) return
        if (err instanceof ApiError && err.status === 409) {
          await showSaveConflict(err, changed, gen)
        } else {
          setSaveFailed(true)
          needsSave.current = true
          setError(err instanceof Error ? err.message : '暂存失败，请重试。')
        }
      } finally {
        if (gen === loadGenRef.current) setWriting(false)
      }
    }, dirty.size === 0 || leaving != null ? 0 : 2000)
    return () => window.clearTimeout(timer)
  }, [open, blocked, dirty, savingKey, examId, examTitle, subject, stage, activeQNo, activeStudentId,
      buildStagedMap, showSaveConflict, nextOpId, leaving])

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
    checkpointVersionRef.current = 0
    editedKeys.current.clear()
    needsSave.current = false
    setCheckpointReady(false)
    setLeaving(null)
    setCheckpointConflict(null)
    setResolvingConflict(false)
    setSaveFailed(false)
    setWriting(false)
    setSavingKey('')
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
      if (!Object.keys(map).length) setLoadError('无法读取正式答卷，请重试。')
      detailsRef.current = map
      setDetails(map)
      failedCountRef.current = failed.length
      setFailedStudents(failed)
      setLoadedClassKey(classKey)
      setLoading(false)
    })()
    return () => {
      cancelled = true
      loadGenRef.current++
    }
  }, [open, classKey, currentDetail.id, examId])

  const installCheckpoint = useCallback((snapshot: ReturnType<typeof applyStaged>, version: number) => {
    checkpointVersionRef.current = version
    editedKeys.current.clear()
    needsSave.current = false
    detailsRef.current = snapshot.next
    setDetails(snapshot.next)
    dirtyRef.current = snapshot.keys
    setDirty(snapshot.keys)
    setCheckpointConflict(null)
    setDeferred(false)
    setSelectedKeys(new Set())
    setCheckpointReady(true)
  }, [])

  // Version and staged data must come from one GET, even on a direct open.
  useEffect(() => {
    if (!open || loading || loadedClassKey !== classKey || checkpointReady || loadError) return
    let cancelled = false
    const gen = loadGenRef.current
    const restore = pendingRestore?.examId === examId ? pendingRestore : null
    void api.getCheckpoint('review_draft', 'exam-' + examId).then((cp) => {
      if (cancelled || gen !== loadGenRef.current) return
      const version = cp.checkpoint_version
      const server = readStaged(cp, examId)
      const snapshot = applyStaged(detailsRef.current, examId, server)
      installCheckpoint(snapshot, version)
      if (restore && (restore.conflictId != null || restore.checkpointVersion !== version)) {
        showComparison(restore.staged, server, version, cp.is_deleted, restore.conflictId,
          '正在只读核对副本。下方题卡显示主暂存，选中差异后才能合并。')
      } else if (snapshot.keys.size) {
        setNotice(`已恢复 ${snapshot.keys.size} 项未提交的评分，确认前不计入学情。`)
      }
      if (restore) {
        if (restore.activeQNo) setActiveQNo(restore.activeQNo)
        if (restore.activeStudentId != null) setActiveStudentId(restore.activeStudentId)
        onRestoreApplied?.()
      }
    }).catch((e) => {
      if (!cancelled && gen === loadGenRef.current) setLoadError(e instanceof Error ? e.message : '暂存读取失败')
    })
    return () => { cancelled = true }
  }, [open, loading, loadedClassKey, classKey, checkpointReady, loadError, examId, pendingRestore,
      installCheckpoint, showComparison, onRestoreApplied])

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
    if (savingKey || blocked || detailsRef.current[studentId]?.status !== 'review_needed') return
    needsSave.current = true
    editedKeys.current.add(`${studentId}:${qId}`)
    updateDetails((prev) => {
      const det = prev[studentId]
      if (det?.status !== 'review_needed') return prev
      return {
        ...prev,
        [studentId]: {
          ...det,
          questions: det.questions.map((q) => {
            if (q.id !== qId) return q
            const updated = { ...q, ...patch, teacher_verified: q.teacher_verified }
            return { ...updated, is_correct: updated.obtained_score >= updated.max_score }
          }),
        },
      }
    })
    dirtyRef.current = new Set(dirtyRef.current).add(`${studentId}:${qId}`)
    setDirty((prev) => new Set(prev).add(`${studentId}:${qId}`))
    setNotice('')
    setError('')
  }, [savingKey, blocked, updateDetails])

  const clearConfirmedDraft = useCallback((key: string) => {
    const next = new Set(dirtyRef.current)
    const removed = next.delete(key)
    // A successful confirmation also advances review_version for other rows of this submission.
    if (!removed && !Array.from(next).some(k => k.split(':')[0] === key.split(':')[0])) return
    needsSave.current = true
    editedKeys.current.delete(key)
    dirtyRef.current = next
    setDirty(next)
  }, [])

  const resolveConflict = useCallback(async (merge: boolean) => {
    if (!checkpointConflict || resolvingConflict || (merge && !selectedKeys.size)) return
    const gen = loadGenRef.current
    setResolvingConflict(true)
    setError('')
    const local = checkpointConflict.localStaged
    try {
      const latest = await api.getCheckpoint('review_draft', 'exam-' + examId)
      if (gen !== loadGenRef.current) return
      const staged = { ...readStaged(latest, examId) }
      if (merge && latest.checkpoint_version !== checkpointConflict.serverVersion) {
        showComparison(local, staged, latest.checkpoint_version, latest.is_deleted,
          checkpointConflict.conflictId, '主暂存再次更新，请核对最新差异。')
        return
      }
      if (merge) selectedKeys.forEach(key => { staged[key] = local[key] })

      // Reload even the rows completely removed on the server before discarding edits.
      const affected = new Set([...dirtyRef.current, ...Object.keys(staged), ...Object.keys(local)])
      const ids = new Set(Array.from(affected, key => Number(key.split(':')[0])))
      const formal = { ...detailsRef.current }
      const fresh = await Promise.all(Array.from(ids, async id => {
        if (!formal[id]) throw new Error('当前班级未载入副本中的答卷。')
        const detail = await api.getSubmissionDetail(id)
        if (detail.exam_id !== examId || detail.id !== id) throw new Error('答卷归属已变更。')
        return detail
      }))
      if (gen !== loadGenRef.current) return
      for (const det of fresh) formal[det.id] = det
      const snapshot = applyStaged(formal, examId, staged)
      let version = latest.checkpoint_version
      if (merge) {
        if (Array.from(selectedKeys).some(k => !snapshot.keys.has(k))) {
          throw new Error('所选题目已被确认，请加载最新暂存。')
        }
        const res = await api.saveCheckpoint('review_draft', 'exam-' + examId, {
          subject, stage, title: `同题复核 · ${examTitle}`,
          expected_checkpoint_version: version, operation_id: nextOpId('cp-merge'),
          payload: { exam_id: examId, activeQNo, activeStudentId, staged },
        })
        if (gen !== loadGenRef.current) return
        version = res.checkpoint_version
      }
      installCheckpoint(snapshot, version)
      setNotice(`已${merge ? '合并所选评分' : '加载最新暂存'}（v${version}），共 ${snapshot.keys.size} 项未提交评分。`)
    } catch (err) {
      if (gen !== loadGenRef.current) return
      if (err instanceof ApiError && err.status === 409) await showSaveConflict(err, local, gen)
      else setError(err instanceof Error ? err.message : '同步失败，当前修改已保留。')
    } finally {
      if (gen === loadGenRef.current) setResolvingConflict(false)
    }
  }, [checkpointConflict, resolvingConflict, selectedKeys, examId, subject, stage, examTitle, activeQNo,
      activeStudentId, nextOpId, installCheckpoint, showComparison, showSaveConflict])

  const confirmCard = useCallback(
    async (studentId: number, qId: number) => {
      const det = detailsRef.current[studentId]
      const q = det?.questions.find((x) => x.id === qId)
      if (blocked || !det || !q || det.status !== 'review_needed' || savingKey) return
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
          questions: [buildQuestionReviewPayload(q, det, { confirm: true })],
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
    [blocked, savingKey, activeQNo, findNextTarget, onChanged, updateDetails, clearConfirmedDraft],
  )

  const cleanTargetsForActiveQ = useMemo(() => {
    if (!activeQNo) return []
    const out: { studentId: number; q: QuestionRecord; det: SubmissionDetail }[] = []
    for (const d of orderedDetails) {
      const det = details[d.id]
      const q = det?.questions.find((x) => x.question_no === activeQNo)
      if (!det || !q || det.status !== 'review_needed') continue
      if (q.teacher_verified || q.grading_meta?.assessment === 'suspect' || isHardAnomaly(q) || needsAttention(q)) continue
      out.push({ studentId: d.id, q, det })
    }
    return out
  }, [activeQNo, orderedDetails, details])

  const bulkConfirmClean = useCallback(async () => {
    if (blocked || !activeQNo || savingKey || cleanTargetsForActiveQ.length === 0) return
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
          questions: [buildQuestionReviewPayload(target.q, target.det, { confirm: true })],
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
  }, [blocked, activeQNo, savingKey, cleanTargetsForActiveQ, onChanged, updateDetails, clearConfirmedDraft])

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
        requestLeave('close')
        return
      }
      if (blocked || !activeQuestion || activeStudentId == null) return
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
      if (e.key === 'f' || e.key === 'F' || e.key === 'z' || e.key === 'Z' || /^[0-9]$/.test(e.key)) {
        e.preventDefault()
        const det = details[activeStudentId]
        if (!det) return
        const action: 'full' | 'zero' | number =
          e.key === 'f' || e.key === 'F' ? 'full' : e.key === 'z' || e.key === 'Z' ? 'zero' : Number(e.key)
        const res = applyScoreShortcut(activeQuestion, det, action)
        if (!res.ok) {
          setError(res.message)
          return
        }
        setError('')
        editCard(activeStudentId, activeQuestion.id, res.patch)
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
  }, [open, blocked, activeQuestion, activeStudentId, activeQNo, questionNos, selectQuestion, orderedDetails, details, editCard, confirmCard, savingKey, requestLeave])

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
    if (!open || loading || !checkpointReady || checkpointConflict) return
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
  }, [activeStudentId, activeQNo, loading, open, orderedDetails.length, checkpointReady, checkpointConflict])
  if (!open) return null

  const activeIndex = orderedDetails.findIndex((d) => d.id === activeStudentId)
  const totalAttention = Object.values(questionAnomalyCounts).reduce((sum, c) => sum + c.attention, 0)
  const hardTotal = Object.values(questionAnomalyCounts).reduce((sum, c) => sum + c.hard, 0)
  const sm = SUBJECT_META[subject]

  return (
    <dialog ref={panel} aria-label="整班同题横向复核台" onCancel={e => { e.preventDefault(); requestLeave('close') }}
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
                onClick={() => requestLeave(activeStudentId)}
              >
                打开该生单份工作台
              </Button>
            )}
            <Button variant="glass" size="sm"
              type="button"
              aria-label="关闭整班同题复核台"
              onClick={() => requestLeave('close')}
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

        {checkpointConflict && (
          <div role="alert" data-testid="checkpoint-conflict-banner"
            className="shrink-0 max-h-[35vh] overflow-y-auto bg-amber-50 border-b border-amber-300 px-4 sm:px-5 py-3 text-xs text-amber-950 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-semibold">
                {deferred ? '已暂停自动保存和确认评分，副本保留在最近文档中。' : <>
                  暂存版本冲突{checkpointConflict.serverVersion >= 0 ? `（主暂存 v${checkpointConflict.serverVersion}）` : ''}
                  {checkpointConflict.message}
                </>}
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                {deferred ? (
                  <Button size="sm" type="button" onClick={() => setDeferred(false)}>继续核对</Button>
                ) : <>
                  <Button variant="primary" size="sm" type="button" disabled={resolvingConflict}
                    onClick={() => void resolveConflict(false)}>加载最新暂存</Button>
                  <Button variant="glass" size="sm" type="button"
                    disabled={resolvingConflict || !selectedKeys.size || checkpointConflict.serverVersion < 0}
                    onClick={() => void resolveConflict(true)}>合并所选评分（{selectedKeys.size}）</Button>
                  {checkpointConflict.conflictId != null && (
                    <Button variant="ghost" size="sm" type="button" disabled={resolvingConflict}
                      onClick={() => setDeferred(true)}>保留冲突副本稍后处理</Button>
                  )}
                </>}
              </div>
            </div>
            {!deferred && checkpointConflict.serverVersion >= 0 && (
              <div className="flex flex-wrap gap-1.5">
                {checkpointConflict.diffs.map(d => (
                  <label key={d.key} className="inline-flex gap-1 items-center px-2 py-1 rounded-lg bg-white border border-amber-200 tabular-nums">
                    {d.localScore != null && <input type="checkbox" disabled={resolvingConflict}
                      checked={selectedKeys.has(d.key)} onChange={e => {
                        const keys = new Set(selectedKeys)
                        if (e.target.checked) keys.add(d.key)
                        else keys.delete(d.key)
                        setSelectedKeys(keys)
                      }} />}
                    {d.studentName} 第{d.qNo}题 · {d.localScore != null ? `采用副本 ${d.localScore} 分，` : '保留'}
                    主暂存 {d.serverScore == null ? '未评分' : `${d.serverScore} 分`}
                    {d.localScore != null && d.localScore === d.serverScore && '（采分点记录不同）'}
                  </label>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Main horizontal cards workspace */}
        <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-3">
          {loading || (!checkpointReady && !loadError) ? (
            <div className="h-full flex items-center justify-center text-xs text-slate-500 gap-2">
              <Loader2 className="w-4 h-4 animate-spin" /> 正在加载整班同题答卷…
            </div>
          ) : loadError ? (
            <div
              role="alert"
              className="rounded-xl bg-rose-50 border border-rose-200 p-3 text-xs text-rose-700"
            >
              {loadError}
              <Button size="sm" type="button" onClick={() => {
                if (failedCountRef.current === 0) setLoadError('')
                else void retryFailed().then(() => {
                  if (Object.keys(detailsRef.current).length) setLoadError('')
                })
              }}>重试加载</Button>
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
                      disabled={blocked || Boolean(savingKey && savingKey !== 'bulk')}
                      onClick={() => void bulkConfirmClean()}
                    >
                      批量确认无异常 ({cleanTargetsForActiveQ.length})
                    </Button>
                  )}
                  <Button variant="primary" size="sm"
                    type="button"
                    loading={Boolean(savingKey)}
                    disabled={blocked || !activeQuestion || activeStudentId == null || details[activeStudentId]?.status !== 'review_needed'}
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
                  {saveFailed && <Button size="sm" type="button" onClick={() => {
                    setError('')
                    setSaveFailed(false)
                  }}>重试暂存</Button>}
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
                      locked={!!checkpointConflict || resolvingConflict || saveFailed}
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
