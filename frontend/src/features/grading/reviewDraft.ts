import type { QuestionRecord, SubmissionDetail } from '../../types'

export type ReviewRestorePayload = {
  examId: number
  checkpointVersion?: number
  conflictId?: number
  activeQNo?: string
  activeStudentId?: number | null
  staged: Record<string, {
    score: number
    review_version?: string
    question_no?: string
    max_score?: number
    rubric?: QuestionRecord['rubric']
  }>
}

export function restoreQuestion(q: QuestionRecord, item: ReviewRestorePayload['staged'][string], manual: boolean) {
  if (q.teacher_verified || !Number.isFinite(item?.score) || item.score < 0 || item.score > q.max_score ||
      (item.question_no != null && item.question_no !== q.question_no) ||
      (item.max_score != null && item.max_score !== q.max_score)) return null

  let rubric = q.rubric
  if (item.rubric != null) {
    const saved = item.rubric
    if (!manual || !Array.isArray(saved) || saved.length !== rubric?.length) return null
    let sum = 0
    for (const [i, row] of rubric.entries()) {
      const mark = saved[i]
      if (mark?.name !== row.name || mark.points !== row.points || typeof mark.evidence !== 'string' ||
          !['pending', 'miss', 'partial', 'hit'].includes(mark.status)) return null
      const expected = mark.status === 'hit' ? row.points : mark.status === 'partial' ? row.points / 2 : 0
      if (mark.score !== expected) return null
      sum += expected
    }
    if (Math.abs(sum - item.score) > 1e-6) return null
    rubric = saved
  }
  return { ...q, rubric, obtained_score: item.score, is_correct: item.score >= q.max_score }
}

export type Staged = ReviewRestorePayload['staged']

export function readStaged(cp: { exists: boolean; is_deleted: boolean; payload: Record<string, unknown> | null }, examId: number): Staged {
  if (cp.is_deleted || !cp.exists) return {}
  const staged = cp.payload?.staged
  if (cp.payload?.exam_id !== examId || !staged || typeof staged !== 'object' || Array.isArray(staged)) {
    throw new Error('暂存内容与当前考试不匹配，请先从最近文档核对。')
  }
  return staged as Staged
}

// Always start from formal details. Never reuse a locally edited question as a fallback.
export function applyStaged(formal: Record<number, SubmissionDetail>, examId: number, staged: Staged) {
  const next = { ...formal }
  const keys = new Set<string>()
  for (const [key, item] of Object.entries(staged)) {
    const [sid, qid] = key.split(':').map(Number)
    const det = next[sid]
    const q = det?.questions.find((row) => row.id === qid)
    if (!q || key !== `${sid}:${qid}` || det.exam_id !== examId) {
      throw new Error('暂存包含未载入或不可见的答卷，已暂停写入。请核对权限后重试。')
    }
    if (q.teacher_verified || det.status === 'confirmed') continue
    const restored = restoreQuestion(q, item, det.parser_provider === 'rubric')
    if (det.status !== 'review_needed' || !restored ||
        (item.review_version && item.review_version !== det.review_version)) {
      throw new Error(`${det.student_name} 第 ${q.question_no} 题已变更或评分规则不匹配。已保留暂存，请核对正式记录后在最近文档中清理旧稿。`)
    }
    next[sid] = { ...det, questions: det.questions.map((row) => row.id === qid ? restored : row) }
    keys.add(key)
  }
  return { next, keys }
}
