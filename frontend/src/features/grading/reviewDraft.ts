import type { QuestionRecord } from '../../types'

export type ReviewRestorePayload = {
  examId: number
  activeQNo?: string
  activeStudentId?: number | null
  staged: Record<string, {
    score: number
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
