import { AlertCircle, ArrowLeft, Check, CheckCircle2, Save } from 'lucide-react'
import { useEffect, useState } from 'react'
import { marks, RubricEditor } from '../../components/Answers'
import { PageImage } from '../grading/Evidence'
import { ReviewActions } from '../grading/ReviewActions'
import { MathText } from '../../components/MathText'
import { Button, Card, Input, Select, Skeleton, useToast } from '../../components/ui'
import { api } from '../../lib/api'
import { STAGE_LABELS, SUBJECT_META, type KnowledgeGraph, type SubmissionDetail } from '../../types'

interface Props {
  submissionId: number
  onBack: () => void
  onChanged: () => void
}

export function MobileLightReview({ submissionId, onBack, onChanged }: Props) {
  const toast = useToast()
  const [refresh, setRefresh] = useState(0)
  const [sub, setSub] = useState<SubmissionDetail | null>(null)
  const [kg, setKg] = useState<KnowledgeGraph | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [confirmMaxAdjust, setConfirmMaxAdjust] = useState(false)

  useEffect(() => {
    let alive = true
    setLoading(true)
    setError('')
    setConfirmMaxAdjust(false)
    api
      .getSubmissionDetail(submissionId)
      .then(async (detail) => {
        if (!alive) return
        setSub(detail)
        try {
          const graph = await api.getKnowledgeGraph(detail.stage, detail.subject)
          if (alive) setKg(graph)
        } catch {
          // optional error type options
        }
      })
      .catch((e) => {
        if (alive) setError(e instanceof Error ? e.message : '读取答卷详情失败')
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => {
      alive = false
    }
  }, [submissionId, refresh])

  const updateQuestion = (qId: number, patch: Record<string, unknown>) => {
    setSub((prev) =>
      prev
        ? {
            ...prev,
            questions: prev.questions.map((q) => (q.id === qId ? { ...q, ...patch } : q)),
          }
        : prev,
    )
  }

  const submitReview = async (confirm: boolean) => {
    if (!sub) return
    setSaving(true)
    try {
      const parsedPossible = sub.questions.reduce((acc, q) => acc + Number(q.max_score || 0), 0)
      const updated = await api.reviewSubmission(sub.id, {
        expected_review_version: sub.review_version,
        confirm,
        ...(confirm && confirmMaxAdjust
          ? {
              confirm_total_max_adjustment: true,
              adjusted_total_max: Number(parsedPossible.toFixed(2)),
              adjustment_reason: '教师在移动端轻复核台确认按已核对题目调整原卷满分',
            }
          : {}),
        questions: sub.questions.map((q) => {
          const obt = Number(q.obtained_score || 0)
          const mx = Number(q.max_score || 0)
          const ok = obt >= mx * 0.99
          return {
            id: q.id,
            appeal_id: q.appeal_id,
            marks: marks(q, sub, !confirm),
            obtained_score: obt,
            max_score: mx,
            is_correct: ok,
            error_type: ok ? null : q.error_type || null,
            ai_analysis: q.ai_analysis,
            knowledge_node_ids: q.knowledge_node_ids,
            teacher_verified: confirm,
          }
        }),
      })
      setSub(updated)
      onChanged()
      toast(
        updated.status === 'confirmed' ? '已确认入库，学情已刷新。' : '已暂存，答卷仍待复核。',
        'success',
      )
    } catch (e) {
      toast(e instanceof Error ? e.message : '保存失败', 'error')
    } finally {
      setSaving(false)
    }
  }

  if (loading) {
    return (
      <div className="space-y-3">
        <Button variant="ghost" size="sm" onClick={onBack}>
          <ArrowLeft className="w-4 h-4" />
          返回
        </Button>
        <Card>
          <Skeleton rows={5} />
        </Card>
      </div>
    )
  }

  if (error || !sub) {
    return (
      <div className="space-y-3">
        <Button variant="ghost" size="sm" onClick={onBack}>
          <ArrowLeft className="w-4 h-4" />
          返回
        </Button>
        <Card className="text-sm text-rose-700">{error || '未找到该答卷记录'}</Card>
      </div>
    )
  }

  const earned = sub.questions.reduce((acc, q) => acc + Number(q.obtained_score || 0), 0)
  const parsedPossible = sub.questions.reduce((acc, q) => acc + Number(q.max_score || 0), 0)
  const hasGap = sub.questions.length > 0 && Math.abs(sub.total_max - parsedPossible) > 0.01
  const gapVal = Number((sub.total_max - parsedPossible).toFixed(2))
  const sm = SUBJECT_META[sub.subject]
  const editable = sub.status === 'review_needed'

  return (
    <div className="space-y-3 pb-4">
      <div className="flex items-center justify-between gap-2">
        <Button variant="glass" size="sm" onClick={onBack}>
          <ArrowLeft className="w-4 h-4" />
          返回列表
        </Button>
        <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${sm.bgSoft} ${sm.text}`}>
          {STAGE_LABELS[sub.stage]} · {sm.label}
        </span>
      </div>

      <Card className="p-4 space-y-2.5">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <h2 className="text-sm font-bold text-slate-900 truncate">{sub.exam_title}</h2>
            <p className="text-xs text-slate-500 mt-0.5">
              {sub.student_name} · {sub.exam_date} · 共 {sub.questions.length} 题
            </p>
          </div>
          <span
            className={`shrink-0 text-[11px] px-2 py-0.5 rounded-full font-semibold ${
              sub.status === 'confirmed'
                ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                : sub.status === 'pending_agent'
                  ? 'bg-teal-50 text-teal-800 border border-teal-200'
                  : 'bg-sky-50 text-sky-700 border border-sky-200'
            }`}
          >
            {sub.status === 'confirmed'
              ? '已确认'
              : sub.status === 'pending_agent'
                ? '等待 Agent'
                : sub.status === 'cancelled_agent' ? '批改已取消' : '待复核'}
          </span>
        </div>

        <div className="rounded-xl bg-teal-50/70 border border-teal-200/70 px-3 py-2 flex flex-wrap items-baseline justify-between gap-1 text-xs">
          <span className="font-semibold text-teal-950 tabular-nums">
            得分 {Number(earned.toFixed(2))} / 原卷满分 {Number(sub.total_max.toFixed(2))} 分
          </span>
          {hasGap && (
            <span className="text-amber-800 font-medium tabular-nums">
              已识别 {Number(parsedPossible.toFixed(2))} 分（差额 {gapVal} 分）
            </span>
          )}
        </div>

        {hasGap && editable && (
          <div
            role="alert"
            className="rounded-xl border border-amber-300 bg-amber-50/90 p-3 text-xs text-amber-950 space-y-2"
          >
            <div className="flex items-start gap-2 font-medium leading-relaxed">
              <AlertCircle className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
              <span>
                已识别题目满分（{Number(parsedPossible.toFixed(2))} 分）与原卷满分（
                {Number(sub.total_max.toFixed(2))} 分）不一致。请对照原卷补录漏题。只有原卷满分有误时才勾选调分。
              </span>
            </div>
            <label className="flex items-start gap-2 cursor-pointer text-[11px] text-amber-900">
              <input
                type="checkbox"
                checked={confirmMaxAdjust}
                onChange={(e) => setConfirmMaxAdjust(e.target.checked)}
                className="mt-0.5 rounded border-amber-400"
              />
              <span>
                我已核对原卷，显式确认将原卷满分调整为 {Number(parsedPossible.toFixed(2))} 分（写入审计日志）
              </span>
            </label>
          </div>
        )}
      </Card>

      <ReviewActions key={sub.id} sub={sub} disabled={saving}
        onSupplement={(updated) => { setConfirmMaxAdjust(false); setSub(updated); onChanged() }}
        onRefresh={() => { setRefresh((i) => i + 1); onChanged() }}
        onWithdraw={() => { onChanged(); onBack() }} />
      {sub.raw_images.length > 0 && (
        <details className="rounded-xl bg-white border border-slate-200 p-3 text-sm">
          <summary className="cursor-pointer font-semibold text-teal-800">查看原卷（{sub.raw_images.length} 页）</summary>
          {sub.raw_images.map((_, i) => <PageImage key={i} id={sub.id} index={i} />)}
        </details>
      )}

      {sub.status === 'pending_agent' && sub.questions.length === 0 ? (
        <Card className="p-4 text-xs text-teal-900 bg-teal-50/60 border-teal-200">
          原卷照片已保存，正在等待所选 Agent 识图批改。完成后即可在此快速核对并确认入库。
        </Card>
      ) : (
        <div className="space-y-2.5">
          {sub.questions.map((q) => {
            const rubric = sub.parser_provider === 'rubric' && Boolean(q.rubric?.length)
            const full = Number(q.obtained_score) >= Number(q.max_score) * 0.99
            return (
              <Card key={q.id} className="p-3.5 space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 min-w-0">
                    <span className="font-mono text-xs font-bold px-2 py-0.5 rounded bg-slate-900 text-white">
                      第 {q.question_no} 题
                    </span>
                    {q.teacher_verified && (
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                    )}
                    {q.appeal && (
                      <span className="text-[11px] px-1.5 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200 font-medium truncate">
                        学生申诉
                      </span>
                    )}
                  </div>
                  {(!editable || rubric) ? (
                    <span className="text-xs font-semibold">{q.obtained_score} / {q.max_score} 分</span>
                  ) : (
                  <div className="flex items-center gap-1 shrink-0">
                    <Button
                      variant="glass"
                      size="sm"
                      type="button"
                      aria-label={`第 ${q.question_no} 题减 1 分`}
                      disabled={saving || q.obtained_score <= 0}
                      onClick={() =>
                        updateQuestion(q.id, {
                          obtained_score: Math.max(0, Number((q.obtained_score - 1).toFixed(1))),
                        })
                      }
                      className="px-2"
                    >
                      −
                    </Button>
                    <Input
                      aria-label={`第 ${q.question_no} 题得分`}
                      type="number"
                      min={0}
                      max={q.max_score}
                      step={0.5}
                      value={q.obtained_score}
                      onChange={(e) => {
                        const raw = Number(e.target.value)
                        const val = Number.isFinite(raw) ? Math.max(0, Math.min(q.max_score, raw)) : 0
                        updateQuestion(q.id, { obtained_score: val })
                      }}
                      className="w-12 text-center text-xs font-mono font-bold px-1"
                    />
                    <Button
                      variant="glass"
                      size="sm"
                      type="button"
                      aria-label={`第 ${q.question_no} 题加 1 分`}
                      disabled={saving || q.obtained_score >= q.max_score}
                      onClick={() =>
                        updateQuestion(q.id, {
                          obtained_score: Math.min(
                            q.max_score,
                            Number((q.obtained_score + 1).toFixed(1)),
                          ),
                        })
                      }
                      className="px-2"
                    >
                      +
                    </Button>
                    <span className="text-xs text-slate-500 tabular-nums">/ {q.max_score}</span>
                    {!full && (
                      <Button
                        variant="ghost"
                        size="sm"
                        type="button"
                        disabled={saving}
                        onClick={() => updateQuestion(q.id, { obtained_score: q.max_score, error_type: null })}
                        className="px-1.5"
                      >
                        满分
                      </Button>
                    )}
                  </div>)}
                </div>

                {q.appeal && (
                  <div className="rounded-lg bg-rose-50/80 border border-rose-200 px-2.5 py-1.5 text-[11px] text-rose-800">
                    申诉理由：{q.appeal}
                  </div>
                )}

                <div className="text-xs text-slate-800 leading-relaxed line-clamp-3">
                  <MathText text={q.stem_latex} />
                </div>

                {q.student_answer_summary && (
                  <div className="text-[11px] text-slate-500">
                    作答摘要：<span className="text-slate-700">{q.student_answer_summary}</span>
                  </div>
                )}

                {editable && rubric && (
                  <RubricEditor q={q} change={(patch) => updateQuestion(q.id, patch)} />
                )}
                {editable && !full && (
                  <Select
                    aria-label={`第 ${q.question_no} 题错因`}
                    value={q.error_type || ''}
                    onChange={(e) => updateQuestion(q.id, { error_type: e.target.value || null })}
                    className="w-full text-xs"
                  >
                    <option value="">选择错因分类（可选）</option>
                    {(kg?.error_types || ['概念不清', '公式错用', '计算失误', '审题遗漏']).map((et) => (
                      <option key={et} value={et}>
                        {et}
                      </option>
                    ))}
                  </Select>
                )}
              </Card>
            )
          })}
        </div>
      )}

      {editable && (
        <div className="grid grid-cols-2 gap-2 pt-1">
          <Button
            variant="secondary"
            disabled={saving}
            onClick={() => void submitReview(false)}
          >
            <Save className="w-4 h-4" />
            暂存复核
          </Button>
          <Button
            variant="primary"
            loading={saving}
            onClick={() => void submitReview(true)}
          >
            <Check className="w-4 h-4" />
            确认入库
          </Button>
        </div>
      )}

      <p className="text-[11px] text-center text-slate-400">
        原卷框选裁图、跨学生同题矩阵复核与知识点挂载请在电脑端使用
      </p>
    </div>
  )
}
