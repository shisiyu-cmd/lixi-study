import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Compass,
  GitBranch,
  Loader2,
  Sparkles,
  Users,
} from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import type { KnowledgeCardData } from '../features/exam-studio/models'
import { request } from '../lib/api'
import type { StageType, Student, StudentDiagnosisReport, SubjectType, TeacherDashboard } from '../types'
import { MathText } from './MathText'
import { Button, Card, Modal, Pressable, TierBadge } from './ui'

type CardApiPayload = {
  node_id: number
  code: string
  name: string
  module: string
  chapter: string
  tiers: string[]
  card: KnowledgeCardData | null
}

function useNodeCard(nodeId: number | null) {
  const [data, setData] = useState<CardApiPayload | null>(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (!nodeId) {
      setData(null)
      return
    }
    let active = true
    setLoading(true)
    request<CardApiPayload>(`/api/v1/knowledge/cards/${nodeId}`)
      .then((res) => {
        if (active) setData(res)
      })
      .catch(() => {
        if (active) setData(null)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [nodeId])

  return { data, loading }
}

type NodeItem = StudentDiagnosisReport['weak_points'][number]

function masteryStatusStyle(status?: string | null): string | null {
  if (!status) return null
  if (status === '样本待确认') return 'bg-amber-50 text-amber-800 border-amber-200'
  if (status === '近期连对，待巩固') return 'bg-teal-50 text-teal-800 border-teal-200'
  if (status === '高危优先') return 'bg-rose-50 text-rose-700 border-rose-200'
  if (status === '薄弱优先') return 'bg-sky-50 text-sky-800 border-sky-200'
  if (status === '已攻克') return 'bg-emerald-50 text-emerald-700 border-emerald-200'
  return 'bg-slate-100 text-slate-600 border-slate-200'
}

function masteryStatusTip(status?: string | null): string | undefined {
  if (!status) return undefined
  if (status === '样本待确认')
    return '当前仅考查 1 题，已按贝叶斯先验做平滑防偶发误判，建议再补测 1–2 题确认'
  if (status === '近期连对，待巩固')
    return '最近连续作答正确，但历史累计掌握度尚未完全回升，建议间隔复测巩固'
  if (status === '高危优先' || status === '薄弱优先')
    return '多题失分或稳定低于 75% 掌握线，建议优先安排专项提分练'
  if (status === '已攻克') return '掌握度稳定达标，可适当降低重复刷题频次'
  return undefined
}

export function StudentKnowledgeWall({
  report,
  onPracticeNode,
  practiceLabel = '针对此知识点靶向出卷 →',
}: {
  report: StudentDiagnosisReport
  onPracticeNode?: (nodeId: number, subject: SubjectType, stage: StageType) => void
  practiceLabel?: string
}) {
  const allNodes = useMemo(() => {
    const map = new Map<number, NodeItem>()
    for (const wp of report.weak_points) map.set(wp.knowledge_node_id, wp)
    for (const sp of report.strong_points) {
      if (!map.has(sp.knowledge_node_id)) map.set(sp.knowledge_node_id, sp)
    }
    return [...map.values()].sort((a, b) => a.mastery_score - b.mastery_score)
  }, [report.weak_points, report.strong_points])

  const [filter, setFilter] = useState<'weak' | 'severe' | 'medium' | 'strong' | 'all'>(() =>
    report.weak_points.length > 0 ? 'weak' : 'all',
  )
  const [selected, setSelected] = useState<NodeItem | null>(null)
  const { data: cardPayload, loading: cardLoading } = useNodeCard(selected?.knowledge_node_id ?? null)

  useEffect(() => {
    setFilter(report.weak_points.length > 0 ? 'weak' : 'all')
    setSelected(null)
  }, [report.student_id, report.subject, report.weak_points.length])

  const counts = useMemo(() => {
    let severe = 0
    let medium = 0
    let strong = 0
    for (const n of allNodes) {
      if (n.mastery_score < 60) severe++
      else if (n.mastery_score < 75) medium++
      else strong++
    }
    return { severe, medium, strong, weak: severe + medium, all: allNodes.length }
  }, [allNodes])

  const visibleNodes = useMemo(() => {
    if (filter === 'weak') return allNodes.filter((n) => n.mastery_score < 75)
    if (filter === 'severe') return allNodes.filter((n) => n.mastery_score < 60)
    if (filter === 'medium') return allNodes.filter((n) => n.mastery_score >= 60 && n.mastery_score < 75)
    if (filter === 'strong') return allNodes.filter((n) => n.mastery_score >= 75)
    return allNodes
  }, [allNodes, filter])

  const matchedRootCauses = useMemo(() => {
    if (!selected) return []
    return report.root_causes.filter(
      (rc) => rc.target_node_id === selected.knowledge_node_id || rc.target_node_name === selected.name,
    )
  }, [report.root_causes, selected])

  const matchedEvidence = useMemo(() => {
    if (!selected) return []
    return report.evidence.filter((ev) => ev.nodes.includes(selected.name))
  }, [report.evidence, selected])

  return (
    <section className="bg-white border border-slate-200 rounded-xl p-4 sm:p-5 space-y-4 @container">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-base font-bold text-slate-900 flex flex-wrap items-center gap-2">
            知识点掌握情况
            <span className="text-xs font-normal text-slate-500">选择知识点查看诊断、错题与教材精讲</span>
          </h3>
        </div>
        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          {(
            [
              ['weak', `失分薄弱 (${counts.weak})`],
              ['severe', `高危 <60% (${counts.severe})`],
              ['medium', `待巩固 (${counts.medium})`],
              ['strong', `已掌握 (${counts.strong})`],
              ['all', `全部 (${counts.all})`],
            ] as const
          ).map(([key, label]) => (
            <Button
              key={key}
              type="button"
              size="sm"
              variant={filter === key ? 'primary' : 'glass'}
              onClick={() => setFilter(key)}
            >
              {label}
            </Button>
          ))}
        </div>
      </div>

      {!!report.consolidation_points?.length && (
        <div className="flex flex-wrap items-center gap-2 text-xs text-teal-800">
          <span>近期连对，待巩固</span>
          {report.consolidation_points.map((point) => (
            <Button type="button" size="sm" variant="glass" key={point.knowledge_node_id}
              onClick={() => setSelected(point)}>
              {point.name} · {point.mastery_score}%
            </Button>
          ))}
        </div>
      )}
      {visibleNodes.length === 0 ? (
        <div className="flex items-center gap-2 text-sm text-emerald-700 bg-emerald-50 border border-emerald-200/70 p-4 rounded-xl">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          当前筛选分类下暂无知识点，可切换查看「全部」了解已掌握项。
        </div>
      ) : (
        <div className="grid grid-cols-2 @min-[520px]:grid-cols-3 @min-[720px]:grid-cols-4 gap-3">
          {visibleNodes.map((wp) => {
            const severe = wp.mastery_score < 60
            const medium = wp.mastery_score >= 60 && wp.mastery_score < 75
            const wrongCount = Math.max(0, wp.attempt_count - wp.correct_count)
            const topColor = severe ? 'bg-rose-500' : medium ? 'bg-sky-500' : 'bg-emerald-500'
            const scoreColor = severe ? 'text-rose-600' : medium ? 'text-sky-700' : 'text-emerald-700'
            const badgeCls =
              wrongCount > 0
                ? severe
                  ? 'bg-rose-50 text-rose-700 border-rose-200'
                  : 'bg-sky-50 text-sky-800 border-sky-200'
                : 'bg-emerald-50 text-emerald-700 border-emerald-200'
            const statusStyle = masteryStatusStyle(wp.mastery_status)
            const showEffective =
              wp.effective_mastery != null && Math.abs(wp.effective_mastery - wp.mastery_score) >= 3

            return (
              <Pressable
                key={wp.knowledge_node_id}
                type="button"
                onClick={() => setSelected(wp)}
                className="wall-tile group relative text-left rounded-xl bg-slate-50 hover:bg-teal-50 transition-all p-3.5 pt-4 flex flex-col justify-between min-h-[124px]"
              >
                <span className={`absolute inset-x-0 top-0 h-[3px] ${topColor}`} />
                <div className="space-y-1">
                  <div className="flex items-center justify-between gap-1 text-[11px] text-slate-400">
                    <span className="font-mono font-semibold">{wp.code}</span>
                    <span className="truncate">{wp.module}</span>
                  </div>
                  <div className="text-sm font-semibold text-slate-900 leading-snug group-hover:text-teal-800">
                    {wp.name}
                  </div>
                  {wp.mastery_status && statusStyle && (
                    <span
                      title={masteryStatusTip(wp.mastery_status)}
                      className={`inline-block text-[10px] font-semibold px-1.5 py-0.5 rounded border ${statusStyle}`}
                    >
                      {wp.mastery_status}
                    </span>
                  )}
                </div>

                <div className="pt-3 mt-2 border-t border-slate-100 flex flex-wrap items-end justify-between gap-2">
                  <div>
                    <div
                      className={`whitespace-nowrap text-xl font-bold tabular-nums leading-tight ${scoreColor}`}
                    >
                      {wp.mastery_score.toFixed(0)}%
                    </div>
                    <div className="text-[10px] text-slate-400 mt-1">
                      考查 {wp.attempt_count} 题
                      {showEffective && (
                        <span
                          title="贝叶斯平滑有效掌握度：结合考查题量修正小样本波动，避免单题偶发失误被过度放大"
                          className="ml-1 text-slate-500 underline decoration-dotted underline-offset-2"
                        >
                          · 有效 {wp.effective_mastery!.toFixed(0)}%
                        </span>
                      )}
                    </div>
                  </div>
                  <span
                    className={`text-[11px] whitespace-nowrap font-semibold px-2 py-0.5 rounded-md border ${badgeCls}`}
                  >
                    {wrongCount > 0 ? `错 ${wrongCount} 题` : '全对'}
                  </span>
                </div>
                <span className="wall-link">查看精讲 →</span>
              </Pressable>
            )
          })}
        </div>
      )}

      {/* Click-to-Inspect Detail Drawer Modal */}
      <Modal
        open={Boolean(selected)}
        title={selected ? `[${selected.code}] ${selected.name}` : '知识点详情'}
        subtitle={selected ? `${selected.module} · ${selected.chapter}` : undefined}
        maxWidth="max-w-2xl"
        onClose={() => setSelected(null)}
      >
        {selected && (
          <div className="space-y-4">
            {/* Mastery & Error Summary */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div className="rounded-xl border border-slate-200 p-3 bg-slate-50/70">
                <div className="flex items-center justify-between gap-1.5">
                  <span className="text-xs text-slate-500">当前掌握度</span>
                  {selected.mastery_status && masteryStatusStyle(selected.mastery_status) && (
                    <span
                      title={masteryStatusTip(selected.mastery_status)}
                      className={`text-[10px] font-semibold px-1.5 py-0.5 rounded border ${masteryStatusStyle(selected.mastery_status)}`}
                    >
                      {selected.mastery_status}
                    </span>
                  )}
                </div>
                <div
                  className={`text-2xl font-bold tabular-nums mt-0.5 ${
                    selected.mastery_score < 60
                      ? 'text-rose-600'
                      : selected.mastery_score < 75
                        ? 'text-sky-700'
                        : 'text-emerald-700'
                  }`}
                >
                  {selected.mastery_score.toFixed(1)}%
                </div>
                {selected.effective_mastery != null && (
                  <div className="text-[10px] text-slate-600 mt-0.5">
                    贝叶斯平滑有效掌握度 {selected.effective_mastery.toFixed(1)}%
                  </div>
                )}
                {selected.bkt_mastery != null && (
                  <div className="text-[10px] text-slate-500 mt-0.5">
                    BKT 掌握概率 {selected.bkt_mastery}%（置信 {selected.bkt_confidence ?? 0}%）
                  </div>
                )}
              </div>
              <div className="rounded-xl border border-slate-200 p-3 bg-slate-50/70">
                <div className="text-xs text-slate-500">做题表现</div>
                <div className="text-sm sm:text-base font-bold text-slate-900 mt-1 tabular-nums whitespace-nowrap">
                  对 {selected.correct_count} / 共 {selected.attempt_count} 题
                </div>
                <div className="text-[11px] text-slate-500">得分率 {selected.score_rate.toFixed(0)}%</div>
              </div>
              <div className="rounded-xl border border-slate-200 p-3 bg-slate-50/70">
                <div className="text-xs text-slate-500">核心主错因</div>
                <div className="text-xs font-semibold text-rose-700 mt-1.5 leading-snug">
                  {selected.top_error_type || '暂无显著错因'}
                </div>
              </div>
            </div>

            {/* Prerequisite Root Causes */}
            {matchedRootCauses.length > 0 && (
              <div className="rounded-xl border border-sky-200 bg-sky-50/60 p-3.5 space-y-2">
                <div className="flex items-center gap-1.5 text-xs font-bold text-sky-900">
                  <GitBranch className="w-3.5 h-3.5 text-sky-700" />
                  先修知识断层溯源
                </div>
                {matchedRootCauses.map((rc, idx) => (
                  <div key={idx} className="space-y-1 text-xs">
                    <div className="flex flex-wrap items-center gap-1.5 font-medium">
                      <span className="px-2 py-0.5 rounded bg-white border border-sky-300 text-sky-900">
                        前置根因：{rc.root_node_name}
                        {rc.root_mastery !== null ? ` (${rc.root_mastery.toFixed(0)}%)` : ' (待摸底)'}
                      </span>
                      <ArrowRight className="w-3.5 h-3.5 text-sky-700" />
                      <span className="px-2 py-0.5 rounded bg-rose-50 border border-rose-200 text-rose-700">
                        {rc.target_node_name}
                      </span>
                    </div>
                    <p className="text-slate-700 leading-relaxed">{rc.suggestion}</p>
                  </div>
                ))}
              </div>
            )}

            {/* Specific Missed Questions for this Node */}
            <div className="space-y-2">
              <div className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
                <AlertTriangle className="w-3.5 h-3.5 text-rose-600" />
                该知识点失分错题实录（{matchedEvidence.length} 题）
              </div>
              {matchedEvidence.length === 0 ? (
                <p className="text-xs text-slate-500 bg-slate-50 rounded-lg px-3 py-2">
                  近期已确认试卷中暂无该知识点的失分明细记录。
                </p>
              ) : (
                <div className="space-y-2">
                  {matchedEvidence.map((ev, i) => (
                    <Card key={i} className="block p-3 text-xs space-y-1">
                      <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-0.5">
                        <span className="font-semibold text-slate-900">
                          《{ev.exam}》第 {ev.number} 题
                        </span>
                        <span className="font-semibold text-rose-600 whitespace-nowrap">
                          失 {ev.lost} 分 · {ev.error}
                        </span>
                      </div>
                      {ev.tip && (
                        <p className="text-slate-600 leading-relaxed">
                          <MathText text={ev.tip} />
                        </p>
                      )}
                    </Card>
                  ))}
                </div>
              )}
            </div>

            {/* Linked PEP Distilled Knowledge Card */}
            <div className="rounded-xl border border-slate-200 bg-slate-50/50 p-4 space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-bold text-slate-800 inline-flex items-center gap-1.5">
                  <BookOpen className="w-3.5 h-3.5 text-teal-600 shrink-0" />
                  人教版精讲知识卡（攻克要点）
                </span>
                <div className="flex flex-wrap items-center gap-1 shrink-0">
                  {cardPayload?.tiers?.map((t) => (
                    <TierBadge key={t} tier={t} />
                  ))}
                </div>
              </div>
              {cardLoading ? (
                <div className="flex items-center gap-2 text-xs text-slate-500 py-2">
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  正在加载人教版教材蒸馏精讲卡...
                </div>
              ) : cardPayload?.card ? (
                <div className="space-y-2 text-xs">
                  <div className="text-slate-500">
                    {cardPayload.card.textbook_book} · {cardPayload.card.section_title}
                  </div>
                  <div>
                    <div className="font-semibold text-slate-800 mb-1">核心概念与公式</div>
                    <ul className="list-disc pl-4 space-y-1 text-slate-700 leading-relaxed break-words">
                      {cardPayload.card.core_concepts.slice(0, 3).map((c, idx) => (
                        <li key={idx}>
                          <MathText text={c} />
                        </li>
                      ))}
                    </ul>
                  </div>
                  <div className="grid sm:grid-cols-2 gap-2.5 pt-1">
                    <div className="bg-white rounded-lg border border-slate-200 p-2.5">
                      <div className="font-semibold text-teal-800 mb-1 inline-flex items-center gap-1">
                        <Compass className="w-3 h-3" />
                        常考模型
                      </div>
                      <ul className="list-disc pl-4 space-y-1 text-slate-600">
                        {cardPayload.card.problem_models.slice(0, 2).map((m, idx) => (
                          <li key={idx}>
                            <MathText text={m} />
                          </li>
                        ))}
                      </ul>
                    </div>
                    <div className="bg-rose-50/70 rounded-lg border border-rose-200/70 p-2.5">
                      <div className="font-semibold text-rose-800 mb-1">易错避坑</div>
                      <ul className="list-disc pl-4 space-y-1 text-rose-900/90">
                        {cardPayload.card.common_pitfalls.slice(0, 2).map((p, idx) => (
                          <li key={idx}>
                            <MathText text={p} />
                          </li>
                        ))}
                      </ul>
                    </div>
                  </div>
                </div>
              ) : (
                <p className="text-xs text-slate-500">
                  该考点暂无人教版精讲卡，可在「教材知识库」一键蒸馏补充。
                </p>
              )}
            </div>

            {/* Footer Action */}
            <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
              <Button variant="secondary" type="button" onClick={() => setSelected(null)}>
                关闭
              </Button>
              {onPracticeNode && (
                <Button
                  variant="primary"
                  type="button"
                  onClick={() => {
                    const targetId = selected.knowledge_node_id
                    setSelected(null)
                    onPracticeNode(targetId, report.subject, report.stage)
                  }}
                >
                  <Sparkles className="w-3.5 h-3.5" />
                  {practiceLabel}
                </Button>
              )}
            </div>
          </div>
        )}
      </Modal>
    </section>
  )
}

type ClassWeakPoint = TeacherDashboard['class_weak_points'][number]

export function ClassWeakPointWall({
  dashboard,
  students,
  subject,
  stageFilter,
  onPracticeNode,
  onOpenStudent,
}: {
  dashboard: TeacherDashboard
  students: Student[]
  subject: SubjectType
  stageFilter: StageType | ''
  onPracticeNode: (nodeId: number, stage?: StageType) => void
  onOpenStudent: (studentId: number) => void
}) {
  const [selected, setSelected] = useState<ClassWeakPoint | null>(null)
  const { data: cardPayload, loading: cardLoading } = useNodeCard(selected?.knowledge_node_id ?? null)

  const affectedRows = useMemo(() => {
    if (!selected) return []
    return dashboard.student_rows
      .map((row) => ({
        ...row,
        nodeMastery: dashboard.matrix[row.student_id]?.[selected.knowledge_node_id],
      }))
      .filter((r) => r.nodeMastery !== undefined)
      .sort((a, b) => (a.nodeMastery ?? 100) - (b.nodeMastery ?? 100))
  }, [dashboard, selected])

  if (!dashboard.class_weak_points.length) return null

  return (
    <>
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
        {dashboard.class_weak_points.slice(0, 9).map((wp) => {
          const severe = wp.avg_mastery < 60
          const medium = wp.avg_mastery >= 60 && wp.avg_mastery < 75
          const topBar = severe ? 'bg-rose-500' : medium ? 'bg-sky-500' : 'bg-emerald-500'
          const scoreCls = severe ? 'text-rose-600' : medium ? 'text-sky-700' : 'text-emerald-700'

          return (
            <Pressable
              key={wp.knowledge_node_id}
              type="button"
              onClick={() => setSelected(wp)}
              className="wall-tile group relative text-left rounded-xl bg-slate-50 hover:bg-teal-50 transition-all p-3 pt-3.5 flex flex-col justify-between min-h-[108px]"
            >
              <span className={`absolute inset-x-0 top-0 h-[3px] ${topBar}`} />
              <div>
                <div className="text-[11px] text-slate-400 truncate">{wp.module}</div>
                <div className="text-xs sm:text-sm font-semibold text-slate-900 leading-snug mt-0.5 group-hover:text-teal-800">
                  {wp.name}
                </div>
              </div>
              <div className="pt-2 mt-2 border-t border-slate-100 flex flex-wrap items-end justify-between gap-1.5">
                <span className={`text-xl font-bold tabular-nums leading-none ${scoreCls}`}>
                  {wp.avg_mastery.toFixed(0)}%
                </span>
                <span className="text-[11px] font-medium px-1.5 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200/80 whitespace-nowrap">
                  {wp.affected_student_count} 人薄弱
                </span>
              </div>
              <span className="wall-link">查看精讲 →</span>
            </Pressable>
          )
        })}
      </div>

      <Modal
        open={Boolean(selected)}
        title={selected ? selected.name : '班级薄弱点详情'}
        subtitle={
          selected
            ? `${selected.module} · 班级均掌握度 ${selected.avg_mastery.toFixed(1)}% · 累计考查 ${selected.total_attempts} 题次`
            : undefined
        }
        maxWidth="max-w-2xl"
        onClose={() => setSelected(null)}
      >
        {selected && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-slate-50 border border-slate-200 p-3 text-xs">
              <span>
                薄弱学生数：<b className="text-rose-600">{selected.affected_student_count} 人</b>
              </span>
              <span>
                高频主错因：<b className="text-slate-900">{selected.top_error_type || '待进一步归类'}</b>
              </span>
            </div>

            {/* Per-student breakdown on this exact point */}
            <div className="space-y-2">
              <div className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
                <Users className="w-3.5 h-3.5 text-teal-600" />
                该知识点各学生掌握明细（点击学生查看个人完整报告）
              </div>
              <div className="grid sm:grid-cols-2 gap-2">
                {affectedRows.map((row) => {
                  const val = row.nodeMastery ?? 0
                  return (
                    <Pressable
                      key={row.student_id}
                      type="button"
                      onClick={() => {
                        setSelected(null)
                        onOpenStudent(row.student_id)
                      }}
                      className="flex items-center justify-between px-3 py-2 rounded-lg border border-slate-200 bg-white hover:border-teal-500 text-xs"
                    >
                      <span className="font-medium text-slate-900">
                        {row.student_name}{' '}
                        <span className="text-slate-400 font-normal">· {row.grade_label}</span>
                      </span>
                      <span
                        className={`font-bold tabular-nums ${
                          val < 60 ? 'text-rose-600' : val < 75 ? 'text-sky-700' : 'text-emerald-700'
                        }`}
                      >
                        {val.toFixed(0)}% →
                      </span>
                    </Pressable>
                  )
                })}
              </div>
            </div>

            {/* PEP Teaching Card */}
            <div className="rounded-xl border border-slate-200 bg-slate-50/50 p-3.5 space-y-2 text-xs">
              <div className="font-bold text-slate-800 inline-flex items-center gap-1.5">
                <BookOpen className="w-3.5 h-3.5 text-teal-600" />
                人教版备课讲评要点
              </div>
              {cardLoading ? (
                <div className="flex items-center gap-2 text-slate-500">
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  加载教材精讲卡...
                </div>
              ) : cardPayload?.card ? (
                <div className="space-y-1.5">
                  <div className="text-slate-500">
                    {cardPayload.card.textbook_book} · {cardPayload.card.section_title}
                  </div>
                  <ul className="list-disc pl-4 space-y-1 text-slate-700 break-words">
                    {cardPayload.card.core_concepts.slice(0, 2).map((c, idx) => (
                      <li key={idx}>
                        <MathText text={c} />
                      </li>
                    ))}
                  </ul>
                  {cardPayload.card.common_pitfalls[0] && (
                    <div className="text-rose-800 bg-rose-50/70 rounded-lg px-2.5 py-1.5 border border-rose-200/70">
                      <b>高频避坑：</b>
                      <MathText text={cardPayload.card.common_pitfalls[0]} />
                    </div>
                  )}
                </div>
              ) : (
                <p className="text-slate-500">暂无精讲卡</p>
              )}
            </div>

            <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
              <Button variant="secondary" type="button" onClick={() => setSelected(null)}>
                关闭
              </Button>
              <Button
                variant="primary"
                type="button"
                onClick={() => {
                  const affectedStudent = students.find(
                    (s) => dashboard.matrix[s.id]?.[selected.knowledge_node_id] !== undefined,
                  )
                  const targetNode = selected.knowledge_node_id
                  const targetStage = affectedStudent?.stage || stageFilter || undefined
                  setSelected(null)
                  onPracticeNode(targetNode, targetStage)
                }}
              >
                <Sparkles className="w-3.5 h-3.5" />
                靶向出卷巩固此点 →
              </Button>
            </div>
          </div>
        )}
      </Modal>
    </>
  )
}
