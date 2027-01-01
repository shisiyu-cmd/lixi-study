import { type Kind } from '../../components/Answers'
import { type Classroom, type StageType, type Student, type SubjectType } from '../../types'

export type WorkedExample = {
  id: string
  tier: string
  title: string
  stem: string
  thought_process: string[]
  solution_primary: string
  solution_fast: string
  key_takeaway: string
  answer?: string
}
export type ConfusionRow = {
  concept_a: string
  concept_b: string
  difference: string
  exam_cue: string
}
export type ConceptCheck = {
  topic: string
  stem: string
  choices: string[]
  key: string
  solution: string
}
export type KnowledgeCardData = {
  concept_check?: ConceptCheck | null
  textbook_book: string
  section_title: string
  core_concepts: string[]
  applicable_conditions: string[]
  problem_models: string[]
  common_pitfalls: string[]
  exam_frequency: number
  source_note: string
  textbook_tree_path?: string
  worked_examples?: WorkedExample[]
  confusion_table?: ConfusionRow[]
}
export type KP = {
  id: number
  code: string
  chapter: string
  module?: string
  name: string
  book: number
  book_title?: string
  difficulty?: number
  rule: string
  tiers?: string[]
  card?: KnowledgeCardData | null
  prereqs: string[]
  prereq_items?: { id: number; code: string; name: string }[]
  figure_svg?: string | null
  figure_caption?: string | null
  matched_in?: string[]
  score?: number
}
export type ExamBlueprint = {
  id: string
  name: string
  exam_tag?: string
  stage: string
  subject: string
  count: number
  total_score: number
  duration_min?: number
  target_p: number
  paper_format?: string
  choice_count?: number
  blank_count?: number
  essay_count?: number
  choice: boolean
  tier_mix?: Record<string, number>
  sections?: { title: string; slot: string; count: number; points: number[]; note: string }[]
  module_weights?: Record<string, number>
  innovation_only?: boolean
  desc: string
}
export type PaperFormat = 'all_choice' | 'all_blank' | 'all_essay' | 'exam_mix' | 'custom_mix'
export type SubQuestion = {
  label: string
  prompt: string
  points: number
  blank_count?: number
  kind?: string
  answer?: string
  unit?: string
  rubric?: { name: string; points: number }[]
}
export type ReplaceMode = 'same_node' | 'same_module' | 'renumber' | 'ai_variant'

export type PaperItem = {
  slot_id?: string
  family_id?: string
  provider?: string
  external_id?: string
  source_note?: string
  kind?: Kind
  tier?: string
  template_tier?: string
  section?: string
  section_note?: string
  points?: number
  unit?: string
  node: number
  code?: string
  module?: string
  book?: number
  book_title?: string
  name: string
  stem: string
  key?: string
  solution?: string
  rubric?: { name: string; points: number }[]
  figure_svg?: string
  figure_caption?: string
  figure_spec?: {
    type: string
    params?: Record<string, unknown>
    strict_match?: boolean
    size?: 'compact' | 'standard' | 'detailed'
    tier?: 'compact' | 'standard' | 'detailed'
  }
  choices: string[]
  question_kind?: string
  sub_questions?: SubQuestion[]
  partial_credit?: boolean
  competency_tags?: string[]
  difficulty_p?: number
  p?: number
  verified?: boolean
  arithmetic_verified?: boolean
  teacher_approved?: boolean
  verify_expr?: string
  needs_teacher_review?: boolean
  is_innovation?: boolean
  innovation_type?: string
  innovation_label?: string
  context_carrier?: string
  scaffolding_hints?: string[]
  open_constraints?: Record<string, unknown>
}
export type PlannedSlotItem = {
  index: number
  slot_id?: string
  section: string
  section_note?: string
  slot_kind: 'choice' | 'blank' | 'essay'
  question_kind?: 'single_choice' | 'multi_choice' | 'blank' | 'experiment' | 'essay_multi_part'
  grading_kind?: string
  min_parts?: number
  node_id: number
  code: string
  name: string
  module: string
  book: number
  book_title: string
  tier: 'basic' | 'medium' | 'hard'
  band: number
  points: number
  is_innovation: boolean
  has_innovation_template?: boolean
  has_compatible_innovation?: boolean
  locked?: boolean
  locked_fields?: string[]
}
export type PaperPlanResponse = {
  title: string
  stage: StageType
  subject: SubjectType
  count: number
  total: number
  book_from: number
  book: number
  available_books: { book: number; title: string }[]
  slots: PlannedSlotItem[]
  module_summary?: {
    module: string
    count: number
    points: number
    count_ratio: number
    score_ratio: number
  }[]
  plan_warnings?: string[]
  personal_auto?: boolean
  student_plans?: {
    student_id: number
    student_name: string
    weak_count: number
    consolidation_count?: number
    personalized: boolean
    nodes: { node_id: number; code: string; name: string; count: number }[]
  }[]
}
export const PEP_BOOK_TITLES: Record<string, Record<number, string>> = {
  'junior:math': { 1: '七年级上册', 2: '七年级下册', 3: '八年级上册', 4: '八年级下册', 5: '九年级上册', 6: '九年级下册' },
  'senior:math': { 1: '必修第一册', 2: '必修第二册', 3: '选择性必修一', 4: '选择性必修二', 5: '选择性必修三' },
  'junior:physics': { 1: '八年级上册', 2: '八年级下册', 3: '九年级全一册' },
  'senior:physics': { 1: '必修第一册', 2: '必修第二册', 3: '必修第三册', 4: '选择性必修一', 5: '选择性必修二', 6: '选择性必修三' },
  'junior:chemistry': { 1: '九年级上册', 2: '九年级下册' },
  'senior:chemistry': { 1: '必修第一册', 2: '必修第二册', 3: '选择性必修1(原理)', 4: '选择性必修2(结构)', 5: '选择性必修3(有机)' },
  'junior:biology': { 1: '七年级上册', 2: '七年级下册', 3: '八年级上册', 4: '八年级下册' },
  'senior:biology': { 1: '必修1(分子与细胞)', 2: '必修2(遗传与进化)', 3: '选必1(稳态与调节)', 4: '选必2(生物与环境)', 5: '选必3(生物技术与工程)' },
}
export function bookTitleOf(stage?: StageType, subject?: SubjectType, book?: number): string {
  if (!book) return ''
  const map = stage && subject ? PEP_BOOK_TITLES[`${stage}:${subject}`] : undefined
  return map?.[book] || `第 ${book} 册`
}
export type CandidateCard = {
  candidate_id: string
  family_id: string
  source_label: string
  actual_tier: 'basic' | 'medium' | 'hard'
  requested_tier: 'basic' | 'medium' | 'hard'
  tier_matched: boolean
  focus: string
  change_summary: string
  reused_seen: boolean
  expires_at: string
  item: PaperItem
}
export type CandidatePreviewResponse = {
  resource: string
  slot_index: number
  slot_id: string
  base_revision: number
  mode: ReplaceMode
  current: {
    code: string
    name: string
    module: string
    family_id: string
    focus: string
    tier: string
    template_tier?: string
    effective_tier?: string
    tier_mismatch_note?: string | null
    points: number
    question_kind: string
  }
  candidates: CandidateCard[]
  exhausted: boolean
  seen_available_count: number
  cross_tier_available_count?: number
  open_bank_available_count?: number
  open_bank_status?: {
    status: 'ready' | 'partial' | 'empty' | 'missing' | 'corrupt'
    available: boolean
    reason_code?: string | null
    message?: string | null
  }
  include_open_bank?: boolean
  reason_code?: string | null
  message?: string | null
}
export type Paper = {
  count?: number
  subject?: SubjectType
  stage?: StageType
  status: string
  ai_variant_notice?: string
  queued_agent_jobs?: Record<string, unknown>[]
  due: string | null
  total: number
  revision?: number
  manifest_version?: string | null
  id: number
  mode: string
  exam: number
  title: string
  exam_tag?: string
  name: string
  student_id: number | null
  choice: boolean
  omr_available?: boolean
  submission: number | null
  items: PaperItem[]
}
export type Role = 'teacher' | 'parent' | 'student'
export type PaperViewportState = {
  layout?: 'a4_single' | 'a4_double' | 'a3_double'
  spacing?: 'writing' | 'compact'
  viewMode?: 'student' | 'key' | 'sheet' | 'spec'
  previewMode?: 'edit' | 'proof'
  selectedIndex?: number
  pageIndex?: number
  zoom?: 'page' | 'width' | number
}
export type StudioProps = {
  role: Role
  subject: SubjectType
  students: Student[]
  classes?: Classroom[]
  focus?: number
  focusStage?: StageType
  focusStudent?: { id: number; weak: boolean }
  initialPaper?: Paper
  onlyTasks?: boolean
  onAddStudent?: () => void
  entry?: number
  activeTabKey?: string
  initialViewport?: PaperViewportState
  onViewportChange?: (vp: PaperViewportState) => void
  onPaperOpened?: (paper: Paper) => void
  onClearPreview?: () => void
  onDraftDeleted?: (draftId: number) => void
  onStartPresentation?: (paper: Paper, startIndex?: number, externalWindow?: boolean) => void
  onStudioActionRegister?: (actions: {
    openPreflight?: () => void
    undo?: () => Promise<void>
    redo?: () => Promise<void>
    canUndo?: boolean
    canRedo?: boolean
    hasPaper?: boolean
    saveStatus?: { state: 'saved' | 'dirty' | 'saving' | 'error'; detail: string }
    retrySave?: () => void
  }) => void
}
