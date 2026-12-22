import { PriorityPlan } from './PriorityPlan'
import { DataTable, Meter, masteryTone, LoadIssue } from './ui'
import { Subjects } from '../features/shared/Subjects'
import {
  ArrowRight,
  BarChart3,
  Download,
  FileWarning,
  GitBranch,
  Printer,
  Sparkles,
  TrendingUp,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, download } from '../lib/api'
import {
  STAGE_LABELS,
  SUBJECT_META,
  type StageType,
  type StudentDiagnosisReport,
  type SubjectType,
} from '../types'
import { ErrorDistributionChart, ModuleRadarChart, ScoreTrendChart } from './Charts'
import { StudentKnowledgeWall } from './KnowledgePointWall'
import { Button, Card, EmptyState, SegmentedControl, Skeleton, useToast } from './ui'

interface Props {
  options?: SubjectType[]
  studentId: number
  subject: SubjectType
  onSubjectChange?: (s: SubjectType) => void
  compactMobile?: boolean
  onBack?: () => void
  onReview?: () => void
  onUploadClick?: () => void
  onPracticeNode?: (nodeId: number, subject: SubjectType, stage: StageType, weak?: boolean) => void
  practiceLabel?: string
  portalRole?: 'teacher' | 'parent' | 'student'
  onQuickRemedy?: () => void
}

const SUBJECTS: SubjectType[] = ['math', 'physics', 'chemistry', 'biology']

export function StudentDiagnosisView({
  studentId,
  subject,
  onSubjectChange,
  options = SUBJECTS,
  compactMobile = false,
  onBack,
  onReview,
  onUploadClick,
  onPracticeNode,
  practiceLabel,
  portalRole = 'teacher',
  onQuickRemedy,
}: Props) {
  const [report, setReport] = useState<StudentDiagnosisReport | null>(null)
  const [retryToken, reload] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [subTab, setSubTab] = useState<'charts' | 'advice' | 'evidence'>('charts')
  const [pdfBusy, setPdfBusy] = useState(false)
  const toast = useToast()

  async function handleExportWeeklyPdf() {
    if (!report) return
    setPdfBusy(true)
    try {
      await download(
        `/students/${report.student_id}/weekly-report.pdf?subject=${report.subject}`,
        `${report.student_name}-${meta.label}学情周报.pdf`,
      )
      toast('已导出可打印学情周报 PDF', 'success')
    } catch (e) {
      toast(e instanceof Error ? e.message : '导出周报失败', 'error')
    } finally {
      setPdfBusy(false)
    }
  }

  useEffect(() => {
    let active = true
    setLoading(true)
    setReport(null)
    setError(null)
    api
      .getStudentDiagnosis(studentId, subject)
      .then((res) => {
        if (active) setReport(res)
      })
      .catch((e) => {
        if (active) setError(e.message || '加载学情报告失败')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [studentId, subject, retryToken])

  const meta = SUBJECT_META[subject]
  const practice = onPracticeNode && report
    ? (nodeId: number) => onPracticeNode(
        nodeId, report.subject, report.stage, report.weak_points.some((p) => p.knowledge_node_id === nodeId),
      )
    : undefined

  return (
    <div className="space-y-5">
      {/* Header & Subject Tabs */}
      <Card className="block p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-3">
            {onBack && (
              <Button variant="secondary" size="sm" onClick={onBack} className="no-print whitespace-nowrap">
                ← 返回列表
              </Button>
            )}
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-lg sm:text-xl font-semibold text-slate-900">
                  {report ? `${report.student_name} · ${meta.label}学情诊断` : '学情诊断报告'}
                </h2>
                {report && (
                  <span className="text-xs px-2 py-0.5 rounded-md bg-slate-100 text-slate-600 font-medium">
                    {STAGE_LABELS[report.stage]} · {report.grade_label}
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-500 mt-0.5">根据历次试卷、近期掌握度和先修关系生成</p>
            </div>
          </div>

          <div className="no-print flex flex-wrap items-center gap-2">
            {onReview && (
              <Button size="sm" variant="secondary" onClick={onReview}>
                错题与今日计划
              </Button>
            )}
            {onUploadClick && (
              <Button variant="primary" size="sm" onClick={onUploadClick}>
                + 传卷诊断
              </Button>
            )}
            {report && report.submission_count > 0 && (
              <Button variant="secondary" size="sm" loading={pdfBusy} onClick={handleExportWeeklyPdf}>
                <Download className="w-3.5 h-3.5" />
                导出家长周报 PDF
              </Button>
            )}
            {!compactMobile && (
              <Button variant="secondary" size="sm" onClick={() => window.print()}>
                <Printer className="w-3.5 h-3.5" />
                打印当前页
              </Button>
            )}
          </div>
        </div>

        {onSubjectChange && (
          <div className="no-print mt-4 flex flex-wrap gap-2">
            <Subjects options={options} value={subject} change={onSubjectChange} />
          </div>
        )}
      </Card>
      {loading && (
        <Card>
          <Skeleton variant="metrics" rows={4} />
        </Card>
      )}{' '}
      {error && <LoadIssue message={error} retry={() => reload((v) => v + 1)} />}
      {!loading && report && report.submission_count === 0 && (
        <Card>
          <EmptyState
            title={report.student_name + ' 暂无' + meta.label + '试卷记录'}
            description="确认一份近期测验后，即可查看薄弱点与学习建议。"
            action={
              onUploadClick && (
                <Button variant="primary" onClick={onUploadClick}>
                  上传试卷
                </Button>
              )
            }
          />
        </Card>
      )}
      {!loading && report && report.submission_count > 0 && (
        <>
          <div
            className={compactMobile ? 'diagnosis-compact grid gap-3' : 'grid gap-4 xl:grid-cols-[1.1fr_1fr]'}
          >
            <Card className="content-center">
              <div
                className="flex items-baseline justify-between gap-2"
                data-tone={masteryTone(report.overall_mastery)}
              >
                <h3>综合掌握度</h3>
                <strong className="text-3xl font-bold tracking-tight tabular-nums text-[var(--deep)]">
                  {report.overall_mastery.toFixed(1)}%
                </strong>
              </div>
              <Meter label="综合掌握度" value={report.overall_mastery} />
              <dl className="grid grid-cols-3 gap-2 text-xs text-slate-600">
                {['平均得分率', '薄弱点', '已汇总试卷'].map((name, i) => (
                  <div key={name}>
                    <dt>{name}</dt>
                    <dd className="text-lg font-semibold text-slate-900 tabular-nums">
                      {
                        [
                          report.average_score_rate.toFixed(1) + '%',
                          report.weak_points.length + ' 项',
                          report.submission_count + ' 份',
                        ][i]
                      }
                    </dd>
                  </div>
                ))}
              </dl>
              {report.cognitive_summary && report.cognitive_summary.bkt_tracked_nodes > 0 && (
                <div className="bg-[var(--bg-subtle)] rounded-xl px-4 py-3 flex flex-wrap items-center justify-between gap-3 text-xs">
                  <div className="flex flex-wrap items-center gap-x-5 gap-y-1.5 text-slate-700">
                    <span>
                      IRT 学科能力指数：
                      <b className="text-teal-900 font-bold tabular-nums">
                        {report.cognitive_summary.ability_score}
                      </b>
                      <span className="ml-1 px-1.5 py-0.5 rounded bg-white border border-teal-200 text-teal-800 text-[11px] font-medium">
                        {report.cognitive_summary.ability_level}
                      </span>
                    </span>
                    <span>
                      标准卷预测得分率：
                      <b className="text-slate-900 font-bold tabular-nums">
                        {report.cognitive_summary.predicted_score_rate}%
                      </b>
                    </span>
                    {report.cognitive_summary.potential_gain > 0 && (
                      <span>
                        攻克前 3 薄弱点预计提分：
                        <b className="text-emerald-700 font-bold tabular-nums">
                          +{report.cognitive_summary.potential_gain} 分
                        </b>
                      </span>
                    )}
                  </div>
                  <span className="text-[11px] text-teal-700/80 font-mono">
                    BKT+{report.cognitive_summary.irt_model || 'IRT-3PL'} · θ={report.cognitive_summary.irt_theta}
                  </span>
                </div>
              )}
            </Card>
            {portalRole === 'parent' && report.narratives?.parent && (
              <div className="bg-white border border-slate-200 rounded-2xl p-4 sm:p-5 space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="inline-flex items-center gap-1.5 text-[11px] font-semibold px-2 py-0.5 rounded-full bg-teal-100 text-teal-800 mb-1.5">
                      <Sparkles className="w-3 h-3" />
                      本次学情解读
                    </div>
                    <p className="text-sm font-semibold text-slate-900 leading-relaxed">
                      {report.narratives.parent.headline}
                    </p>
                  </div>
                </div>
                {report.narratives.parent.tonight_plan.length > 0 && (
                  <div className="bg-teal-900 text-white rounded-xl p-3.5 space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-base font-semibold">今晚 20 分钟</span>
                      {onQuickRemedy && (
                        <Button type="button" variant="glass" size="sm" onClick={onQuickRemedy}>
                          去巩固 →
                        </Button>
                      )}
                    </div>
                    <ul className="space-y-1 text-xs text-teal-50">
                      {report.narratives.parent.tonight_plan.map((line, i) => (
                        <li key={i}>{line}</li>
                      ))}
                    </ul>
                  </div>
                )}
                <div className="space-y-2 text-xs text-slate-700 leading-relaxed">
                  <p className="leading-6">
                    <span className="font-semibold text-rose-700">核心失分区：</span>
                    {report.narratives.parent.core_loss_detail}
                  </p>
                  <p className="leading-6">
                    <span className="font-semibold text-sky-700">先修根因：</span>
                    {report.narratives.parent.root_cause_plain}
                  </p>
                  <p className="leading-6">
                    <span className="font-semibold text-slate-800">作答习惯：</span>
                    {report.narratives.parent.habit_alert}
                  </p>
                </div>
              </div>
            )}

            {portalRole === 'student' && report.narratives?.student && (
              <div className="bg-teal-800 text-white rounded-2xl p-4 sm:p-5 flex flex-wrap items-center justify-between gap-3">
                <div className="space-y-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-xs font-bold px-2.5 py-0.5 rounded-full bg-white/20">
                      徽章称号：{report.narratives.student.badge_level}
                    </span>
                    <span className="text-xs px-2 py-0.5 rounded-full bg-emerald-400/25">
                      已点亮 {report.narratives.student.conquered_count} 个高掌握知识点
                    </span>
                  </div>
                  <p className="text-sm font-medium text-teal-50 leading-relaxed">
                    {report.narratives.student.headline}
                  </p>
                </div>
                {onPracticeNode && report.weak_points[0] && (
                  <Button
                    type="button"
                    variant="glass"
                    size="sm"
                    onClick={() =>
                      onPracticeNode(report.weak_points[0].knowledge_node_id, report.subject, report.stage)
                    }
                    className="shrink-0"
                  >
                    挑战「{report.narratives.student.next_target}」→
                  </Button>
                )}
              </div>
            )}

            {portalRole === 'teacher' && report.narratives?.teacher && (
              <div className="bg-[#123f46] text-white rounded-xl p-5 grid content-center gap-4 text-sm leading-relaxed">
                <div className="space-y-0.5">
                  <div className="font-semibold text-teal-300">{report.narratives.teacher.headline}</div>
                  <div className="text-slate-300">{report.narratives.teacher.teaching_focus}</div>
                </div>
                {report.narratives.teacher.intervention_order.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {report.narratives.teacher.intervention_order.map((step, i) => (
                      <span key={i} className="px-2 py-0.5 rounded bg-white/10 text-slate-100 text-[11px]">
                        {i + 1}. {step}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
          <PriorityPlan report={report} onPracticeNode={practice} practiceLabel={practiceLabel} />

          {/* Primary Focus: Interactive Knowledge-Point Box Wall (click a box to inspect deep analysis) */}
          <StudentKnowledgeWall
            report={report}
            onPracticeNode={practice}
            practiceLabel={practiceLabel}
          />

          {/* Secondary Details behind clean progressive-disclosure tabs (no wall of text) */}
          <div className="bg-white border border-slate-200 rounded-2xl p-4 sm:p-5 space-y-4">
            <div className="no-print flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-100">
              <SegmentedControl<'charts' | 'advice' | 'evidence'>
                label="诊断详情视图"
                value={subTab}
                change={setSubTab}
                options={[
                  {
                    value: 'charts',
                    label: (
                      <>
                        <BarChart3 className="w-3.5 h-3.5" />
                        能力雷达与走势
                      </>
                    ),
                  },
                  {
                    value: 'advice',
                    label: (
                      <>
                        <Sparkles className="w-3.5 h-3.5" />
                        提分路径与先修 ({report.root_causes.length})
                      </>
                    ),
                  },
                  {
                    value: 'evidence',
                    label: (
                      <>
                        <FileWarning className="w-3.5 h-3.5" />
                        逐题失分明细 ({report.evidence.length})
                      </>
                    ),
                  },
                ]}
              />
              {Object.keys(report.abilities).length > 0 && (
                <div className="ability-grid">
                  {Object.entries(report.abilities).map(([k, v]) => {
                    const alert = k === '情境创新' && v < 65
                    return (
                      <div
                        key={k}
                        className={
                          'grid gap-2 rounded-lg p-3 ' +
                          (alert ? 'bg-indigo-50 text-indigo-900' : 'bg-slate-50 text-slate-700')
                        }
                      >
                        <div className="flex justify-between gap-1 text-xs font-medium">
                          <span>{k}</span>
                          <strong>{v}%</strong>
                        </div>
                        <Meter value={v} label={k} alert={alert} />
                        {alert && <span className="text-xs text-rose-700">建议重点练习</span>}
                      </div>
                    )
                  })}
                </div>
              )}
            </div>

            {subTab === 'charts' && (
              <div className="space-y-4">
                <div className={`grid gap-4 ${compactMobile ? 'grid-cols-1' : 'grid-cols-1 lg:grid-cols-3'}`}>
                  <div className="min-w-0 overflow-hidden rounded-xl border border-slate-100 p-3">
                    <div className="text-xs font-semibold text-slate-800 mb-2">知识模块掌握度画像</div>
                    <ModuleRadarChart modules={report.module_mastery} accentColor={meta.color} />
                  </div>
                  <div className="min-w-0 overflow-hidden rounded-xl border border-slate-100 p-3">
                    <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-800 mb-2">
                      <TrendingUp className="w-3.5 h-3.5 text-slate-500" />
                      历次考试得分率走势
                    </div>
                    <ScoreTrendChart trend={report.score_trend} accentColor={meta.color} />
                  </div>
                  <div className="min-w-0 overflow-hidden rounded-xl border border-slate-100 p-3">
                    <div className="text-xs font-semibold text-slate-800 mb-2">错因类型分布</div>
                    <ErrorDistributionChart distribution={report.error_type_distribution} />
                  </div>
                </div>
                {report.growth_timeline && report.growth_timeline.length > 0 && (
                  <div className="rounded-xl border border-slate-200 overflow-x-auto">
                    <div className="px-3.5 py-2.5 bg-slate-50 border-b border-slate-200 flex items-center justify-between text-xs">
                      <span className="font-semibold text-slate-800">多考试纵向成长档案</span>
                      <span className="text-slate-500">共追踪 {report.growth_timeline.length} 次测评</span>
                    </div>
                    <DataTable responsive className="text-xs">
                      <thead>
                        <tr className="border-b border-slate-100 text-slate-500">
                          <th className="px-3 py-2 font-medium">考试名称</th>
                          <th className="px-3 py-2 font-medium">日期</th>
                          <th className="px-3 py-2 font-medium text-right">得分</th>
                          <th className="px-3 py-2 font-medium text-right">得分率</th>
                          <th className="px-3 py-2 font-medium text-right">较上次变化</th>
                          <th className="px-3 py-2 font-medium">主要错因</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {report.growth_timeline.map((g) => (
                          <tr key={g.submission_id} className="hover:bg-slate-50/70">
                            <td data-label="考试名称" className="px-3 py-2 font-medium text-slate-800">
                              {g.exam_title}
                            </td>
                            <td data-label="日期" className="px-3 py-2 text-slate-500 tabular-nums">
                              {g.exam_date}
                            </td>
                            <td data-label="得分" className="px-3 py-2 text-right tabular-nums">
                              {g.obtained_score} / {g.max_score}
                            </td>
                            <td
                              data-label="得分率"
                              className="px-3 py-2 text-right font-semibold tabular-nums text-slate-900"
                            >
                              {g.score_rate}%
                            </td>
                            <td
                              data-label="较上次变化"
                              className="px-3 py-2 text-right tabular-nums font-semibold"
                            >
                              {g.delta_vs_prev === null ? (
                                <span className="text-slate-400">基准卷</span>
                              ) : g.delta_vs_prev > 0 ? (
                                <span className="rounded bg-emerald-50 text-emerald-800 px-2 py-1">
                                  ↑ +{g.delta_vs_prev}%
                                </span>
                              ) : g.delta_vs_prev < 0 ? (
                                <span className="rounded bg-rose-50 text-rose-700 px-2 py-1">
                                  ↓ {g.delta_vs_prev}%
                                </span>
                              ) : (
                                <span className="text-slate-500">持平</span>
                              )}
                            </td>
                            <td data-label="主要错因" className="px-3 py-2 text-slate-600">
                              {g.top_error || '无明显失分'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </DataTable>
                  </div>
                )}
              </div>
            )}

            {subTab === 'advice' && (
              <div className="space-y-4">
                <div>
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-800 mb-2">
                    <Sparkles className="w-3.5 h-3.5 text-sky-600" />
                    针对性提分建议
                  </div>
                  <ul className="space-y-2">
                    {report.actionable_advice.map((tip, i) => (
                      <li key={i} className="flex items-start gap-2.5 text-sm text-slate-700 leading-relaxed">
                        <span className="mt-0.5 w-5 h-5 shrink-0 rounded-full bg-slate-100 text-slate-700 text-xs font-semibold flex items-center justify-center">
                          {i + 1}
                        </span>
                        <span>{tip}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                {report.root_causes.length > 0 && (
                  <div className="space-y-2 pt-3 border-t border-slate-100">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-800">
                        <GitBranch className="w-3.5 h-3.5 text-rose-600" />
                        先修知识断层溯源
                      </div>
                      <span className="text-[11px] text-slate-400">基于学科 DAG 先修依赖自动反推</span>
                    </div>
                    <div className="space-y-2">
                      {report.root_causes.map((rc, idx) => (
                        <div
                          key={idx}
                          className="p-3 rounded-xl bg-sky-50/60 border border-sky-200/80 space-y-1"
                        >
                          <div className="flex flex-wrap items-center gap-1.5 text-xs font-medium">
                            <span className="px-2 py-0.5 rounded bg-white border border-sky-300 text-sky-900">
                              前置根因：{rc.root_module} · {rc.root_node_name}
                              {rc.root_mastery !== null ? ` (${rc.root_mastery.toFixed(0)}%)` : ' (待摸底)'}
                            </span>
                            <ArrowRight className="w-3.5 h-3.5 text-sky-600" />
                            <span className="px-2 py-0.5 rounded bg-rose-50 border border-rose-200 text-rose-700">
                              当前薄弱：{rc.target_node_name} ({rc.target_mastery.toFixed(0)}%)
                            </span>
                          </div>
                          <p className="text-xs text-slate-700 leading-relaxed">{rc.suggestion}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}

            {subTab === 'evidence' && (
              <div className="space-y-2">
                {report.evidence.length === 0 ? (
                  <p className="text-xs text-slate-500">近期暂无失分记录。</p>
                ) : (
                  report.evidence.map((r, i) => (
                    <div key={i} className="rounded-xl border border-slate-200 p-3 text-xs space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <strong className="text-slate-900">
                          {r.exam} · 第 {r.number} 题
                        </strong>
                        <span className="font-semibold text-rose-600">
                          失 {r.lost} 分 · {r.error}
                        </span>
                      </div>
                      <p className="text-slate-600">涉及知识点：{r.nodes.join(' / ')}</p>
                      {r.tip && <p className="text-slate-500">{r.tip}</p>}
                    </div>
                  ))
                )}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  )
}
