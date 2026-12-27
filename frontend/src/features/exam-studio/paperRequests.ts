import type { StageType, SubjectType } from '../../types'
import type { PaperFormat, PlannedSlotItem } from './models'

type Options = {
  subject: SubjectType
  stage?: StageType
  teacher: boolean
  draft: boolean
  mode: string
  id?: number
  cid?: number
  target: number
  bookFrom: number
  book: number
  effectiveCount: number
  selectedNodeIds: number[]
  weakPractice: boolean
  practicePurpose: string
  paperFormat: PaperFormat
  total: number
  blueprint: string
  includeInnovation: boolean
  innovationRatio: number
  choiceCount: number
  blankCount: number
  essayCount: number
}

function blueprintFields(o: Options) {
  return {
    ...(o.draft ? { stage: o.stage } : { student_id: o.id, classroom_id: o.cid, mode: o.mode }),
    subject: o.subject, count: o.effectiveCount, target: o.target, book_from: o.bookFrom, book: o.book,
    node_id: o.selectedNodeIds.length === 1 ? o.selectedNodeIds[0] : null,
    node_ids: o.selectedNodeIds.length ? o.selectedNodeIds : null,
    ...(o.teacher && {
      weak_practice: o.weakPractice,
      practice_purpose: o.practicePurpose,
      choice: o.paperFormat === 'all_choice',
      total: o.total || null,
      blueprint: o.blueprint || null,
      paper_format: o.paperFormat,
      include_innovation: o.includeInnovation,
      innovation_ratio: o.includeInnovation ? Number((o.innovationRatio / 100).toFixed(2)) : 0,
      ...((o.paperFormat === 'exam_mix' || o.paperFormat === 'custom_mix') && {
        choice_count: o.choiceCount, blank_count: o.blankCount, essay_count: o.essayCount,
      }),
    }),
  }
}

export function planRequest(o: Options, seed: number) {
  return { ...blueprintFields(o), stage: o.stage, ...(o.draft && { mode: 'single' }), plan_seed: seed }
}

type Sources = {
  useAiVariants: boolean
  useTeacherBank: boolean
  useOpenBank: boolean
  allowUnreviewedDispatch?: boolean
}

export function createRequest(o: Options, source: Sources, dirty: boolean, slots?: PlannedSlotItem[]) {
  // Each student needs a separate plan unless the teacher pinned a point or edited the plan.
  const fixed = o.mode !== 'personal' || dirty || o.selectedNodeIds.length > 0
  return {
    ...blueprintFields(o),
    ...(o.teacher && {
      use_ai_variants: source.useAiVariants,
      use_teacher_bank: source.useTeacherBank,
      use_open_bank: source.useOpenBank,
      ...(source.allowUnreviewedDispatch && { allow_unreviewed_dispatch: true }),
      ...(fixed && slots?.length && {
        planned_slots: slots.map(s => ({
          slot_id: s.slot_id || null, node_id: s.node_id, slot_kind: s.slot_kind,
          question_kind: s.question_kind || null, min_parts: s.min_parts ?? null,
          tier: s.tier, band: s.band, points: s.points, section: s.section || null,
          section_note: s.section_note || null, is_innovation: s.is_innovation,
          locked: Boolean(s.locked), locked_fields: s.locked_fields || [],
        })),
      }),
    }),
  }
}
