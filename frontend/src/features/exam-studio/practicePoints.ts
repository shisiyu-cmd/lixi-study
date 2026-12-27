import type { StudentDiagnosisReport } from '../../types'

export type PracticePoint = Pick<
  StudentDiagnosisReport['weak_points'][number],
  'knowledge_node_id' | 'code' | 'name' | 'mastery_score' | 'attempt_count' | 'correct_count' | 'top_error_type'
> & {
  recently_correct?: boolean
  distinct_families_correct?: number
  independent_correct_count?: number
  assisted_correct_count?: number
  same_family_repeat_correct?: boolean
  transfer_verified?: boolean
  retest_due?: boolean
  next_retest_date?: string | null
  last_evidence_date?: string | null
  evidence_status?: 'focus' | 'observe' | 'retest_due'
  recommended_purpose?: 'consolidation' | 'transfer' | 'error_retest'
  reason_text?: string
}

export function recommendedPoints(data: PracticePoint[] = []) {
  return data.filter((p) => p.retest_due || !p.recently_correct).slice(0, 3).map((p) => p.knowledge_node_id)
}
