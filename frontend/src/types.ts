export type StageType = 'junior' | 'senior'
export type SubjectType = 'math' | 'physics' | 'chemistry' | 'biology'

export const SUBJECT_META: Record<
  SubjectType,
  { label: string; color: string; bgSoft: string; border: string; text: string }
> = {
  math: {
    label: '数学',
    color: '#2563EB',
    bgSoft: 'bg-blue-50',
    border: 'border-blue-200',
    text: 'text-blue-700',
  },
  physics: {
    label: '物理',
    color: '#0F766E',
    bgSoft: 'bg-teal-50',
    border: 'border-teal-200',
    text: 'text-teal-700',
  },
  chemistry: {
    label: '化学',
    color: '#4F46E5',
    bgSoft: 'bg-indigo-50',
    border: 'border-indigo-200',
    text: 'text-indigo-700',
  },
  biology: {
    label: '生物',
    color: '#059669',
    bgSoft: 'bg-emerald-50',
    border: 'border-emerald-200',
    text: 'text-emerald-700',
  },
}

export const STAGE_LABELS: Record<StageType, string> = {
  junior: '初中',
  senior: '高中',
}

export interface TenantSummary {
  id: number
  name: string
  tenant_type: 'tutor' | 'school'
  role: string
  subjects: SubjectType[]
  vision_base_url?: string | null
  vision_model?: string | null
}

export interface UserProfile {
  id: number
  phone_or_email: string
  full_name: string
  default_portal: 'teacher' | 'parent' | 'student'
  tenants: TenantSummary[]
}

export interface Classroom {
  id: number
  tenant_id: number
  name: string
  stage: StageType
  grade_label: string
  mode: 'tutor_group' | 'school_class'
  student_count: number
}

export interface Student {
  id: number
  tenant_id: number
  classroom_id: number | null
  classroom_name?: string | null
  name: string
  student_no?: string | null
  stage: StageType
  grade_label: string
  sid: string
  subjects: SubjectType[]
  status: string
  login_enabled: boolean
  primary: boolean
  bind_code: string
  notes?: string | null
  parent_count: number
  submission_count: number
}

export interface KnowledgeNode {
  id: number
  code: string
  stage: StageType
  subject: SubjectType
  module: string
  chapter: string
  name: string
  difficulty: number
  curriculum_ref?: string | null
  book?: number
  book_title?: string
  textbook_tree_path?: string
}

export interface TextbookExperiment {
  id: number
  stage: StageType
  subject: SubjectType
  node_id?: number | null
  node_code: string
  title: string
  principle: string
  apparatus: string[]
  steps: string[]
  data_formula: string
  error_tips: string
  figure_spec?: Record<string, unknown> | null
  figure_svg?: string | null
  figure_caption?: string
}

export interface KnowledgeGraph {
  stage: StageType
  subject: SubjectType
  nodes: KnowledgeNode[]
  edges: { source_node_id: number; target_node_id: number; relation_type: string }[]
  error_types: string[]
}

export interface QuestionRecord {
  id: number
  order_index: number
  question_no: string
  question_type: string
  stem_latex: string
  figure_desc?: string | null
  student_answer_summary: string
  max_score: number
  obtained_score: number
  is_correct: boolean
  error_type?: string | null
  ai_analysis?: string | null
  confidence: number
  teacher_verified: boolean
  appeal?: string
  appeal_id?: number | null
  crop?: boolean
  page?: number | null
  box?: number[] | null
  figure_svg?: string | null
  figure_caption?: string | null
  rubric?: {
    name: string
    prompt?: string
    status: string
    points: number
    score: number
    evidence: string
    evidence_source?: 'auto' | 'teacher'
  }[]
  knowledge_node_ids: number[]
  knowledge_node_names: string[]
  audit_flags?: { code: string; severity: string; message: string }[]
  feedback_state?: 'pending_key_review' | 'pending_review' | 'appealed' | 'confirmed' | 'corrected' | string
  counts_for_mastery?: boolean
  answer_state?: 'usable' | 'withheld' | 'corrected' | string
  display_analysis?: string | null
  display_parts?: {
    index: number
    label: string
    prompt: string
    student_answer: string
    status: string
    score?: number | null
    max_score?: number | null
    evidence?: string
  }[]
  grading_meta?: {
    rule_version?: string
    assessment?: 'normal' | 'suspect' | 'resolved' | string
    reason_code?: string | null
    reason_detail?: string | null
    answer_state?: string
    effective_feedback?: string | null
    original_score?: number | null
    recomputed_score?: number | null
    recomputed_correct?: boolean | null
    recomputed_needs_review?: boolean | null
    original_analysis?: string | null
    resolution_action?: 'corrected' | 'confirmed_original' | string | null
    resolution_reason?: string | null
    resolved_by?: number | null
    resolved_at?: string | null
    audit_batch_id?: string | null
  } | null
  teacher_note?: string | null
  resolution_action?: 'corrected' | 'confirmed_original' | null
  resolution_reason?: string | null
}

export interface SubmissionDetail {
  review_version: string
  can_withdraw?: boolean
  id: number
  exam_id: number
  exam_title: string
  stage: StageType
  subject: SubjectType
  exam_date: string
  student_id: number
  student_name: string
  uploader_role: 'teacher' | 'parent'
  status: string
  raw_images: string[]
  total_obtained: number
  total_max: number
  parsed_max?: number
  exam_total_max?: number
  score_gap?: number
  has_score_gap?: boolean
  ai_summary?: string | null
  parser_provider?: string | null
  agent_job_id?: number | null
  agent_job_status?: string | null
  agent_job_error?: string | null
  agent_target_name?: string | null
  created_at: string
  questions: QuestionRecord[]
  audit_summary?: {
    passed: boolean
    flagged_questions: number
    paper_flags: { code: string; severity: string; message: string }[]
    sum_obtained: number
    sum_max: number
  }
}

export interface SubmissionListItem {
  rubric_mismatch?: boolean
  suspect_question_count?: number
  id: number
  exam_id: number
  exam_title: string
  stage: StageType
  subject: SubjectType
  exam_date: string
  student_id: number
  student_name: string
  classroom_name?: string | null
  uploader_role: 'teacher' | 'parent'
  status: string
  total_obtained: number
  total_max: number
  parsed_max?: number
  has_score_gap?: boolean
  question_count: number
  low_confidence_count: number
  agent_job_id?: number | null
  agent_job_status?: string | null
  agent_job_error?: string | null
  agent_target_name?: string | null
  created_at: string
}

export interface StudentDiagnosisReport {
  student_id: number
  student_name: string
  stage: StageType
  grade_label: string
  subject: SubjectType
  submission_count: number
  average_score_rate: number
  overall_mastery: number
  module_mastery: {
    module: string
    mastery_score: number
    attempt_count: number
    weak_count: number
  }[]
  consolidation_points?: StudentDiagnosisReport['weak_points']
  weak_points: {
    knowledge_node_id: number
    code: string
    module: string
    chapter: string
    name: string
    difficulty: number
    mastery_score: number
    attempt_count: number
    correct_count: number
    score_rate: number
    top_error_type?: string | null
    bkt_mastery?: number | null
    bkt_confidence?: number | null
    effective_mastery?: number | null
    mastery_status?: string | null
    conquered?: boolean
  }[]
  strong_points: {
    knowledge_node_id: number
    code: string
    module: string
    chapter: string
    name: string
    difficulty: number
    mastery_score: number
    attempt_count: number
    correct_count: number
    score_rate: number
    top_error_type?: string | null
    bkt_mastery?: number | null
    bkt_confidence?: number | null
    effective_mastery?: number | null
    mastery_status?: string | null
    conquered?: boolean
  }[]
  error_type_distribution: Record<string, number>
  root_causes: {
    target_node_id: number
    target_node_name: string
    target_mastery: number
    root_node_id: number
    root_node_name: string
    root_module: string
    root_mastery: number | null
    suggestion: string
  }[]
  score_trend: {
    submission_id: number
    exam_title: string
    exam_date: string
    obtained_score: number
    max_score: number
    score_rate: number
  }[]
  actionable_advice: string[]
  abilities: Record<string, number>
  roi_roadmap?: {
    knowledge_node_id: number
    code: string
    name: string
    module: string
    current_mastery: number
    target_mastery: number
    exam_full_score: number
    expected_point_gain: number
    effort_hours: number
    roi_score: number
    effort_level: string
    reason?: string
  }[]
  growth_timeline?: {
    submission_id: number
    exam_title: string
    exam_date: string
    obtained_score: number
    max_score: number
    score_rate: number
    delta_vs_prev: number | null
    weak_nodes_count: number
    top_error: string | null
  }[]
  evidence: { exam: string; number: string; lost: number; tip: string; error: string; nodes: string[] }[]
  cognitive_summary?: {
    irt_theta: number
    irt_model?: string
    ability_score: number
    predicted_score_rate: number
    ability_level: string
    potential_gain: number
    bkt_tracked_nodes: number
    innovation_gap_alert?: boolean
  }
  narratives?: {
    parent?: {
      headline: string
      core_loss_detail: string
      root_cause_plain: string
      habit_alert: string
      tonight_plan: string[]
    }
    student?: {
      headline: string
      conquered_count: number
      next_target: string
      badge_level: string
    }
    teacher?: {
      headline: string
      intervention_order: string[]
      teaching_focus: string
    }
  }
  show_ranking?: boolean
}

export interface StudentPanorama {
  student_id: number
  student_name: string
  stage: StageType
  grade_label: string
  authorized_subjects: SubjectType[]
  priority_subject: SubjectType | null
  overall_avg_mastery: number
  subjects: {
    subject: SubjectType
    label: string
    submission_count: number
    average_score_rate: number
    overall_mastery: number
    ability_score: number
    ability_level: string
    potential_gain: number
    weak_count: number
    strong_count: number
    top_weak_points: {
      id: number
      code: string
      name: string
      mastery_score: number
      top_error_type?: string | null
    }[]
    abilities: Record<string, number>
  }[]
}

export interface TeacherDashboard {
  tenant_name: string
  tenant_type: 'tutor' | 'school'
  subject: SubjectType
  stage?: StageType | null
  classroom_id?: number | null
  total_students: number
  total_submissions: number
  pending_review_submissions: number
  avg_mastery: number
  class_weak_points: {
    knowledge_node_id: number
    module: string
    name: string
    avg_mastery: number
    affected_student_count: number
    total_attempts: number
    top_error_type?: string | null
  }[]
  error_type_distribution: Record<string, number>
  matrix: Record<number, Record<number, number>>
  student_rows: {
    student_id: number
    student_name: string
    grade_label: string
    classroom_name?: string | null
    submission_count: number
    latest_score_rate?: number | null
    overall_mastery?: number | null
    top_weak_point?: string | null
    pending_review_count: number
  }[]
}
