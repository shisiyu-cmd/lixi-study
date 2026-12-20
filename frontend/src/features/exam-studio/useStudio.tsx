import { useEffect, useRef, useState } from 'react'
import { submitEntry } from '../../components/Answers'
import { action, api, download } from '../../lib/api'
import { type StageType, type SubmissionDetail } from '../../types'

import type { ExamBlueprint, KP, Paper, PaperFormat, PaperItem, StudioProps } from '../exam-studio/models'
import { useData } from '../shared/useData'
function paperPath(p: Paper) {
  return (p.mode === 'draft' ? '/paper-drafts/' : '/papers/') + p.id
}

export function useStudio({
  role,
  subject,
  students,
  classes = [],
  focus,
  focusStage,
  onlyTasks,
  initialPaper,
}: StudioProps) {
  const teacher = role === 'teacher',
    student = role === 'student'
  const [draftStage, setDraftStage] = useState<StageType>(focusStage || 'senior')
  const [mode, modeSet] = useState(
    teacher && !students.some((s) => !focusStage || s.stage === focusStage) ? 'draft' : 'single',
  ),
    [id, select] = useState(
      (focusStage ? students.find((s) => s.stage === focusStage)?.id : undefined) || students[0]?.id,
    ),
    [cid, setClass] = useState(
      (focusStage ? classes.find((c) => c.stage === focusStage)?.id : undefined) || classes[0]?.id,
    )
  const [count, size] = useState(student ? 3 : 5),
    [target, setTarget] = useState(65),
    [book, progress] = useState(6)
  const [node, pick] = useState(focus || 0),
    [paperFormat, setPaperFormat] = useState<PaperFormat>(focus ? 'all_blank' : 'exam_mix'),
    [choiceCount, setChoiceCount] = useState(7),
    [blankCount, setBlankCount] = useState(2),
    [essayCount, setEssayCount] = useState(3),
    [total, points] = useState(100),
    [blueprint, setBlueprint] = useState(''),
    [useAiVariants, setUseAiVariants] = useState(false),
    [includeInnovation, setIncludeInnovation] = useState(true),
    [innovationRatio, setInnovationRatio] = useState(20),
    [preflight, setPreflight] = useState<{
      paper_id: number
      item_count: number
      duplicate_count: number
      duplicate_indices: number[]
      innovation_count: number
      innovation_ratio: number
      figure_count: number
      avg_reading_chars: number
      health_score: number
      warnings: string[]
    } | null>(null),
    [stepChecks, setStepChecks] = useState<
      Record<
        number,
        {
          busy?: boolean
          error?: string
          earned_score?: number
          max_score?: number
          student_steps_summary?: string
          coaching_tip?: string
          hits?: { name: string; points: number; status: 'hit' | 'partial' | 'miss'; evidence: string }[]
        }
      >
    >({})
  useEffect(() => {
    if (focusStage) {
      const matchStudent = students.find((s) => s.stage === focusStage)
      if (matchStudent) select(matchStudent.id)
      const matchClass = classes.find((c) => c.stage === focusStage)
      if (matchClass) setClass(matchClass.id)
    }
    if (focus) {
      pick(focus)
      setBlueprint('')
    }
  }, [focus, focusStage, students, classes])
  const [v, reload] = useState(0),
    [msg, notify] = useState(''),
    [busy, wait] = useState(false)
  const [opened, open] = useState<Paper | undefined>(initialPaper),
    [answers, fill] = useState<string[]>(initialPaper?.items.map(() => '') || []),
    [attachments, attach] = useState<File[]>([]),
    [result, show] = useState<SubmissionDetail>()
  const draft = teacher && mode === 'draft'
  const single = mode === 'single'
  const stage = draft ? draftStage : single ? students.find((s) => s.id === id)?.stage : classes.find((c) => c.id === cid)?.stage
  const [sentCount, setSentCount] = useState(0)
  const [createError, setCreateError] = useState('')
  const [previewSequence, showPreview] = useState(0)
  const { data: catalog, error } = useData<KP[]>(
    onlyTasks ? null : '/catalog?stage=' + (stage || 'senior') + '&subject=' + subject + '&book=' + book,
  )
  const { data: blueprints, error: blueprintError } = useData<ExamBlueprint[]>(
    teacher ? '/blueprints?stage=' + (stage || 'senior') + '&subject=' + subject : null,
  )
  useEffect(() => {
    if (teacher && paperFormat === 'exam_mix' && !blueprint && blueprints?.length) {
      const defBp =
        blueprints.find((b) => b.stage !== 'all' && b.paper_format === 'exam_mix') || blueprints[0]
      if (defBp) {
        setBlueprint(defBp.id)
        size(defBp.count)
        setTarget(defBp.target_p)
        points(defBp.total_score)
        setChoiceCount(defBp.choice_count ?? 6)
        setBlankCount(defBp.blank_count ?? 3)
        setEssayCount(defBp.essay_count ?? 3)
      }
    }
  }, [teacher, paperFormat, blueprint, focus, blueprints])
  useEffect(() => {
    setBlueprint('')
    if (!focus || (focusStage && stage !== focusStage)) pick(0)
  }, [stage, subject])
  const showTaskList = !student || onlyTasks
  const taskPath = draft
    ? '/paper-drafts?subject=' + subject + '&stage=' + stage
    : '/papers?subject=' + subject + (teacher ? '' : '&student_id=' + id)
  const tasks = useData<Paper[]>(
    showTaskList ? taskPath : null,
    v,
  )
  useEffect(() => {
    if (!teacher || !opened?.id || opened.mode === 'draft') {
      setPreflight(null)
      return
    }
    let alive = true
    api
      .preflightCheckPaper(opened.id)
      .then((res) => {
        if (alive) setPreflight(res)
      })
      .catch(() => {
        if (alive) setPreflight(null)
      })
    return () => {
      alive = false
    }
  }, [teacher, opened?.mode, opened?.id, opened?.items.length, opened?.total])

  const selected = catalog?.find((k) => k.id === node)
  const current = useRef(0)
  const task = (p: Paper) => {
    const ticket = ++current.current
    open(p)
    setSentCount(0)
    showPreview((n) => n + 1)
    setCreateError('')
    setStepChecks({})
    attach([])
    fill(p.items.map(() => ''))
    show(undefined)
    notify('')
    if (p.submission)
      api
        .getSubmissionDetail(p.submission)
        .then((res) => {
          if (ticket === current.current) show(res)
        })
        .catch((e) => {
          if (ticket === current.current) notify(e.message)
        })
  }
  const mixTotal = choiceCount + blankCount + essayCount
  const effectiveCount =
    teacher && (paperFormat === 'exam_mix' || paperFormat === 'custom_mix') ? mixTotal : count

  async function create() {
    if (busy) return
    wait(true)
    setCreateError('')
    notify('')
    try {
      const payload: Record<string, unknown> = {
        ...(draft ? { stage } : { student_id: id, classroom_id: cid, mode }),
        subject,
        count: effectiveCount,
        target,
        book,
        node_id: node || null,
      }
      if (teacher) {
        payload.choice = paperFormat === 'all_choice'
        payload.total = total || null
        payload.blueprint = blueprint || null
        payload.paper_format = paperFormat
        payload.use_ai_variants = useAiVariants
        payload.include_innovation = includeInnovation
        payload.innovation_ratio = includeInnovation ? Number((innovationRatio / 100).toFixed(2)) : 0
        if (paperFormat === 'exam_mix' || paperFormat === 'custom_mix') {
          payload.choice_count = choiceCount
          payload.blank_count = blankCount
          payload.essay_count = essayCount
        }
      }
      const list = draft
        ? [await action<Paper>('/paper-drafts', payload)]
        : await action<Paper[]>('/papers', payload)
      if (!list.length) throw new Error('没有生成试卷，请检查出卷对象和范围。')
      task(list[0])
      reload(v + 1)
      if (teacher && !draft) setSentCount(list.length)
      if (!teacher && !student) notify('已派发 ' + list.length + ' 份练习，学生登录后可在任务中查看。')
    } catch (e) {
      setCreateError((e as Error).message)
    } finally {
      wait(false)
    }
  }
  async function submit() {
    if (!opened) return
    wait(true)
    try {
      const res = attachments.length
        ? await submitEntry(opened.id, answers, attachments)
        : await action<SubmissionDetail>('/papers/' + opened.id + '/submit', { answers })
      show(res)
      reload(v + 1)
      notify(res.status === 'confirmed' ? '已提交，掌握度已更新。' : '已提交，等待老师按步骤评分。')
    } catch (e) {
      notify((e as Error).message)
    } finally {
      wait(false)
    }
  }
  const files = (p: Paper, kind: string, layout?: string) => {
    if (kind === 'spec') {
      return download(paperPath(p) + '/spec.xlsx', p.title + '-' + p.id + '-双向细目表.xlsx').catch(
        (e) => notify(e.message),
      )
    }
    const suffix = layout && ['student', 'key', 'word', 'answers'].includes(kind) ? '?layout=' + layout : ''
    const ext = kind === 'zip' ? '.zip' : ['word', 'answers'].includes(kind) ? '.docx' : '.pdf'
    return download(
      paperPath(p) + '/pdf/' + kind + suffix,
      p.title + '-' + p.id + '-' + kind + (layout ? '-' + layout : '') + ext,
    ).catch((e) => notify(e.message))
  }

  async function editPaper(path: string, data: unknown, method: 'PUT' | 'POST', okMsg: string, propagate = false) {
    if (!opened) return
    wait(true)
    try {
      const res = await action<Paper>(path, data, method)
      open(res)
      fill(res.items.map(() => ''))
      reload(v + 1)
      notify(okMsg)
    } catch (e) {
      if (propagate) throw e
      notify((e as Error).message)
    } finally {
      wait(false)
    }
  }
  function replaceItem(idx: number, mode: 'same_node' | 'same_module' | 'ai_variant', tier?: string) {
    if (!opened) return
    return editPaper(
      paperPath(opened) + '/items/' + idx + '/replace',
      { mode, ...(tier ? { tier } : {}) },
      'POST',
      mode === 'ai_variant' ? '已生成 AI 情境变式并验算保存。' : '已替换该题并重新验算。',
    )
  }
  function moveItem(idx: number, delta: -1 | 1) {
    if (!opened) return
    const j = idx + delta
    if (j < 0 || j >= opened.items.length) return
    const order = opened.items.map((_, i) => i)
    ;[order[idx], order[j]] = [order[j], order[idx]]
    return editPaper(paperPath(opened) + '/items', { order }, 'PUT', '已调整题目顺序。')
  }
  function changePoints(idx: number, points: number) {
    if (!opened) return
    return editPaper(
      paperPath(opened) + '/items',
      { points: { [String(idx)]: points } },
      'PUT',
      '已更新题目分值并同步卷面总分。',
    )
  }
  function deleteItem(idx: number) {
    if (!opened || opened.items.length <= 1) return
    return editPaper(paperPath(opened) + '/items', { remove: [idx] }, 'PUT', '已删除该题。')
  }
  function addItem(nodeId: number, points: number) {
    if (!opened) return
    return editPaper(
      paperPath(opened) + '/items',
      {
        add: [
          {
            node_id: nodeId,
            tier: 'medium',
            points,
            kind: opened.items[opened.items.length - 1]?.kind === 'manual' ? 'manual' : undefined,
            section: opened.items[opened.items.length - 1]?.section || '四、解答题',
          },
        ],
      },
      'PUT',
      '已从知识库插入新题。',
    )
  }

  function insertCustomItem(item: PaperItem) {
    if (!opened) return Promise.resolve()
    const nextItem: PaperItem = {
      ...item,
      section: item.section || opened.items[opened.items.length - 1]?.section || '四、创新探究题',
      points: item.points || (item.kind === 'manual' ? 12 : 5),
    }
    return editPaper(
      paperPath(opened) + '/items',
      { items: [...opened.items, nextItem] },
      'PUT',
      '已插入创新题/校本题库题目并同步总分。',
      true,
    )
  }

  return {
    teacher,
    student,
    students,
    classes,
    mode,
    draft,
    createError,
    sentCount,
    previewSequence,
    modeSet: (next: string) => {
      if (next === mode) return
      setCreateError('')
      open(undefined)
      modeSet(next)
    },
    setDraftStage: (next: StageType) => {
      setCreateError('')
      open(undefined)
      setDraftStage(next)
    },
    id,
    select,
    cid,
    setClass,
    count,
    size,
    target,
    setTarget,
    book,
    progress,
    node,
    pick,
    paperFormat,
    setPaperFormat,
    choiceCount,
    setChoiceCount,
    blankCount,
    setBlankCount,
    essayCount,
    setEssayCount,
    total,
    points,
    blueprint,
    setBlueprint,
    useAiVariants,
    setUseAiVariants,
    includeInnovation,
    setIncludeInnovation,
    innovationRatio,
    setInnovationRatio,
    preflight,
    stepChecks,
    setStepChecks,
    busy,
    msg,
    opened,
    open,
    answers,
    fill,
    attachments,
    attach,
    result,
    single,
    catalog,
    error,
    blueprints,
    blueprintError,
    tasks: showTaskList ? tasks : null,
    selected,
    current,
    task,
    mixTotal,
    effectiveCount,
    create,
    submit,
    files,
    replaceItem,
    moveItem,
    changePoints,
    deleteItem,
    addItem,
    insertCustomItem,
    insertReviewed: (entry: Record<string, unknown>) =>
      opened ? editPaper(paperPath(opened) + '/items', { add: [entry] }, 'PUT', '已加入试卷并更新总分。', true) : Promise.reject(new Error('请先打开试卷')),
    onlyTasks,
    subject,
    stage,
  }
}
