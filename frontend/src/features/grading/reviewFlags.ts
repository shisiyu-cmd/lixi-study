import type { QuestionRecord } from '../../types'

export function auditFlags(q: QuestionRecord | undefined) {
  if (!q) return [] as NonNullable<QuestionRecord['audit_flags']>
  return (q.audit_flags || []).filter(
    (f) => f.severity === 'high' || f.code === 'low_confidence' || f.code === 'dual_channel_mismatch',
  )
}

export function isHardAnomaly(q: QuestionRecord | undefined) {
  if (!q) return false
  return auditFlags(q).length > 0 || q.confidence < 0.8 || Boolean(q.appeal)
}

export function needsAttention(q: QuestionRecord | undefined) {
  if (!q) return false
  return isHardAnomaly(q) || !q.teacher_verified
}
