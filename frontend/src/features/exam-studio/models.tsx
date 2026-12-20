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
export type PaperItem = {
  external_id?: string
  source_note?: string
  kind?: Kind
  tier?: string
  section?: string
  section_note?: string
  points?: number
  unit?: string
  node: number
  code?: string
  module?: string
  name: string
  stem: string
  key?: string
  solution?: string
  rubric?: { name: string; points: number }[]
  figure_svg?: string
  figure_caption?: string
  figure_spec?: { type: string; params?: Record<string, unknown>; strict_match?: boolean }
  choices: string[]
  question_kind?: string
  sub_questions?: SubQuestion[]
  partial_credit?: boolean
  competency_tags?: string[]
  difficulty_p?: number
  verified?: boolean
  is_innovation?: boolean
  innovation_type?: string
  innovation_label?: string
  context_carrier?: string
  scaffolding_hints?: string[]
  open_constraints?: Record<string, unknown>
}
export type Paper = {
  subject?: SubjectType
  stage?: StageType
  status: string
  due: string | null
  total: number
  id: number
  mode: string
  exam: number
  title: string
  name: string
  student_id: number | null
  choice: boolean
  submission: number | null
  items: PaperItem[]
}
export type Role = 'teacher' | 'parent' | 'student'
export type StudioProps = {
  role: Role
  subject: SubjectType
  students: Student[]
  classes?: Classroom[]
  focus?: number
  focusStage?: StageType
  initialPaper?: Paper
  onlyTasks?: boolean
  onAddStudent?: () => void
  entry?: number
}
