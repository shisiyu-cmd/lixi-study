import { ReviewActions } from './ReviewActions'
import { KnowledgePicker } from './KnowledgePicker'
import { AlertCircle, BookmarkPlus, Bot, Check, Copy, Crop, FileImage, RefreshCw, Save, Sparkles, Users } from 'lucide-react'
import { useEffect, useState } from 'react'
import { RubricEditor, supportsStepMarks } from '../../components/Answers'
import { CropFigure, ManualCropModal, VectorFigure } from '../../components/FigureBox'
import { MathText } from '../../components/MathText'
import { Button, Card, ConfirmDialog, type ConfirmState, Input, Notice, Pressable, Select, useToast } from '../../components/ui'
import { api } from '../../lib/api'
import { STAGE_LABELS, SUBJECT_META } from '../../types'

import { CrossStudentQuestionReview } from './CrossStudentQuestionReview'
import { Evidence, PageImage } from '../grading/Evidence'
import type { useGrading } from './useGrading'
export function SubmissionDetailReview(model: ReturnType<typeof useGrading>) {
  const [crossOpen, setCrossOpen] = useState(false)
  const [confirm, setConfirm] = useState<ConfirmState>(null)
  const [hints, setHints] = useState<{ id: number; rows: Record<number, string[]>; model: boolean }>()
  const [pregrading, setPregrading] = useState(false)
  const [pendingGradingJob, setPendingGradingJob] = useState<{
    id: number
    target_agent_name: string
    prompt: string
    status: string
    validation_error?: string
  } | null>(null)
  const [retryingAgentJob, setRetryingAgentJob] = useState(false)
  const [pendingHintsJob, setPendingHintsJob] = useState<{ id: number; target_agent_name: string; prompt: string; status: string } | null>(null)
  const [copiedPrompt, setCopiedPrompt] = useState('')
  const [savingBankQid, setSavingBankQid] = useState<number | null>(null)
  const [confirmMaxAdjust, setConfirmMaxAdjust] = useState(false)
  const [focusPriorityOnly, setFocusPriorityOnly] = useState(false)
  const [focusSuspectOnly, setFocusSuspectOnly] = useState(false)
  const [touchedPendingScores, setTouchedPendingScores] = useState<Record<number, string>>({})
  const toast = useToast()
  const {
    onOpenStudentReport,
    selectedSub,
    kg,
    saving,
    saveMessage,
    activeQId,
    setActiveQId,
    cropTarget,
    setCropTarget,
    cropVersion,
    setCropVersion,
    openDetail,
    loadList,
    updateQuestionField,
    toggleKnowledgeNode,
    handleConfirmReview,
    handleSaveReviewDraft,
    pendingReviewRestore,
    clearPendingReviewRestore,
  } = model

  useEffect(() => {
    setConfirmMaxAdjust(false)
    setFocusPriorityOnly(false)
    setFocusSuspectOnly(false)
    setTouchedPendingScores({})
  }, [selectedSub?.id, selectedSub?.review_version])

  useEffect(() => {
    if (pendingReviewRestore && selectedSub && selectedSub.exam_id === pendingReviewRestore.examId) {
      setCrossOpen(true)
    }
  }, [pendingReviewRestore, selectedSub])

  // Sync Agent grading job directly by job id (never truncated by list limit) and stop polling on terminal states.
  useEffect(() => {
    if (!selectedSub || !['pending_agent', 'cancelled_agent'].includes(selectedSub.status)) {
      setPendingGradingJob(null)
      return
    }
    let alive = true
    let timerId: number | null = null
    const stopTimer = () => {
      if (timerId !== null) {
        window.clearInterval(timerId)
        timerId = null
      }
    }
    const sync = async () => {
      try {
        let mine = null
        if (selectedSub.agent_job_id) {
          mine = await api.getAgentJob(selectedSub.agent_job_id)
        } else {
          const jobs = await api.listAgentJobs('all', 100)
          mine = jobs.find((j) => j.job_type === 'grade_submission' && j.resource_id === selectedSub.id) || null
        }
        if (!alive || !mine) return
        if (mine.status === 'pending' || mine.status === 'claimed') {
          setPendingGradingJob({
            id: mine.id,
            target_agent_name: mine.target_agent_name,
            prompt: mine.prompt,
            status: mine.status,
            validation_error: mine.validation_error || '',
          })
        } else if (mine.status === 'rejected' || mine.status === 'cancelled') {
          setPendingGradingJob({
            id: mine.id,
            target_agent_name: mine.target_agent_name,
            prompt: mine.prompt,
            status: mine.status,
            validation_error: mine.validation_error || '',
          })
          stopTimer()
        } else if (mine.status === 'completed') {
          setPendingGradingJob(null)
          stopTimer()
          await loadList()
          await openDetail(selectedSub.id)
          toast(`${mine.claimed_by_agent || mine.target_agent_name} 已完成拍卷识图批改，请核对各题并确认入库。`, 'success')
        }
      } catch {
        // ignore transient errors
      }
    }
    void sync()
    const initiallyTerminal =
      selectedSub.status === 'cancelled_agent' ||
      selectedSub.agent_job_status === 'rejected' ||
      selectedSub.agent_job_status === 'cancelled'
    if (!initiallyTerminal) {
      timerId = window.setInterval(() => void sync(), 2500)
    }
    return () => {
      alive = false
      stopTimer()
    }
  }, [selectedSub?.id, selectedSub?.status, selectedSub?.agent_job_id, selectedSub?.agent_job_status])

  const effectiveAgentJobStatus = pendingGradingJob?.status || selectedSub?.agent_job_status || null
  const effectiveAgentJobId = pendingGradingJob?.id || selectedSub?.agent_job_id || null
  const effectiveAgentJobError = pendingGradingJob?.validation_error || selectedSub?.agent_job_error || null
  const isAgentRejected = selectedSub?.status === 'pending_agent' && effectiveAgentJobStatus === 'rejected'
  const isAgentCancelled = selectedSub?.status === 'cancelled_agent' || effectiveAgentJobStatus === 'cancelled'

  const handleRetryAgentGrading = async () => {
    if (!effectiveAgentJobId || !selectedSub || retryingAgentJob) return
    setRetryingAgentJob(true)
    try {
      await api.retryAgentJob(effectiveAgentJobId)
      await loadList()
      await openDetail(selectedSub.id)
      toast(`已重新派发 Agent 批改任务 #${effectiveAgentJobId}，等待接单。`, 'success')
    } catch (e) {
      toast(e instanceof Error ? e.message : '重新派发失败', 'error')
    } finally {
      setRetryingAgentJob(false)
    }
  }

  // Auto-poll pending review_hints Agent job and populate hints live (read-only, never changes scores)
  useEffect(() => {
    if (!pendingHintsJob || !selectedSub) return
    let alive = true
    const timer = window.setInterval(async () => {
      try {
        const j = await api.getAgentJob(pendingHintsJob.id)
        if (!alive) return
        if (j.status === 'completed' && j.result && typeof j.result === 'object') {
          const rawSugg = (j.result as { suggestions?: Record<string, string[]> }).suggestions || {}
          const mapped: Record<number, string[]> = {}
          for (const [k, v] of Object.entries(rawSugg)) mapped[Number(k)] = v
          setHints({ id: selectedSub.id, rows: mapped, model: true })
          setPendingHintsJob(null)
          toast(`${j.claimed_by_agent || j.target_agent_name} 已返回主观题采分点核验建议（未修改任何分数）。`, 'success')
        } else if (j.status === 'cancelled') {
          setPendingHintsJob(null)
        }
      } catch {
        // ignore
      }
    }, 2500)
    return () => {
      alive = false
      window.clearInterval(timer)
    }
  }, [pendingHintsJob?.id, selectedSub?.id])

  const totals = selectedSub?.questions.reduce(
    (sum, q) => ({
      earned: sum.earned + q.obtained_score,
      possible: sum.possible + q.max_score,
    }),
    { earned: 0, possible: 0 },
  )

  const OBJECTIVE_TYPES = new Set(['choice', 'single_choice', 'multi_choice', 'blank', 'fill'])
  const isSuspectQuestion = (q: NonNullable<typeof selectedSub>['questions'][number]) =>
    q.grading_meta?.assessment === 'suspect'
  const isHighConfObjective = (q: NonNullable<typeof selectedSub>['questions'][number]) => {
    if (!OBJECTIVE_TYPES.has(q.question_type)) return false
    if (isSuspectQuestion(q)) return false
    if (q.confidence < 0.9) return false
    if (q.appeal) return false
    if (q.audit_flags && q.audit_flags.length > 0) return false
    if (q.rubric && q.rubric.some((r) => r.status === 'pending')) return false
    return true
  }
  const isPriorityQuestion = (q: NonNullable<typeof selectedSub>['questions'][number]) =>
    isSuspectQuestion(q) || (!q.teacher_verified && (!isHighConfObjective(q) || q.confidence < 0.85))

  const highConfUnverifiedCount = selectedSub
    ? selectedSub.questions.filter((q) => !q.teacher_verified && isHighConfObjective(q)).length
    : 0
  const suspectQuestionCount = selectedSub ? selectedSub.questions.filter(isSuspectQuestion).length : 0
  const priorityQuestionCount = selectedSub ? selectedSub.questions.filter(isPriorityQuestion).length : 0
  const visibleQuestions = selectedSub
    ? focusSuspectOnly
      ? selectedSub.questions.filter(isSuspectQuestion)
      : focusPriorityOnly
        ? selectedSub.questions.filter(isPriorityQuestion)
        : selectedSub.questions
    : []

  const handleBatchVerifyHighConf = () => {
    if (!selectedSub || selectedSub.status !== 'review_needed' || highConfUnverifiedCount === 0) return
    let count = 0
    model.setSelectedSub((prev) => {
      if (!prev) return prev
      const nextQs = prev.questions.map((q) => {
        if (!q.teacher_verified && isHighConfObjective(q)) {
          count += 1
          return { ...q, teacher_verified: true }
        }
        return q
      })
      return { ...prev, questions: nextQs }
    })
    const firstPriority = selectedSub.questions.find(isPriorityQuestion)
    if (firstPriority) setActiveQId(firstPriority.id)
    toast(
      `已在草稿中批量标记 ${count || highConfUnverifiedCount} 道高置信度客观题为已核（仍需检查其余题并点击「保存并确认入库」）。`,
      'success',
    )
  }

  async function checkSteps(model: boolean) {
    if (!selectedSub || selectedSub.status !== 'review_needed') return
    setPregrading(true)
    try {
      const res = await api.aiPregradeSubmission(selectedSub.id, model ? 'model' : 'checklist')
      setHints({ id: selectedSub.id, rows: res.suggestions, model })
      if (res.agent_queued && res.agent_job) {
        setPendingHintsJob({
          id: res.agent_job.id,
          target_agent_name: res.agent_job.target_agent_name,
          prompt: res.agent_job.prompt,
          status: res.agent_job.status,
        })
        window.dispatchEvent(new CustomEvent('lixi:agent-job-created'))
        toast(`已派发采分点核验任务 #${res.agent_job.id} 给 ${res.agent_job.target_agent_name}（免 API Key），回写后将自动更新。`, 'info')
      } else {
        toast(res.pregraded_questions
          ? `已为 ${res.pregraded_questions} 道题生成核验提示，未改动评分`
          : '没有待核验的主观题，已核验题和申诉题会跳过', 'info')
      }
    } catch (e) {
      toast(e instanceof Error ? e.message : '生成核验提示失败', 'error')
    } finally {
      setPregrading(false)
    }
  }

  async function handleSaveToBank(questionId: number) {
    setSavingBankQid(questionId)
    try {
      await api.saveToPrivateBank({ source_question_id: questionId })
      toast('已收入「校本题库」，可在智能出卷中随时调用', 'success')
    } catch (e) {
      toast(e instanceof Error ? e.message : '收录题库失败', 'error')
    } finally {
      setSavingBankQid(null)
    }
  }

  return (
    <>
      <ConfirmDialog state={confirm} onClose={() => setConfirm(null)} />
      {selectedSub && (
        <Card className="block p-5 space-y-4">
          <div className="space-y-1">
            <div className="flex items-center gap-2 flex-wrap">
              <h3 className="text-base font-semibold text-slate-900">
                校对工作台：{selectedSub.student_name} · {selectedSub.exam_title}
              </h3>
              <span
                className={`text-xs px-2 py-0.5 rounded font-medium ${SUBJECT_META[selectedSub.subject].bgSoft} ${SUBJECT_META[selectedSub.subject].text}`}
              >
                {STAGE_LABELS[selectedSub.stage]} · {SUBJECT_META[selectedSub.subject].label}
              </span>
              <span className="text-xs px-2 py-0.5 rounded bg-slate-100 text-slate-600">
                引擎：{selectedSub.parser_provider || 'AI'}
              </span>
            </div>
            {selectedSub.ai_summary && (
              <details className="text-xs text-slate-600 mt-1">
                <summary>查看初始识别摘要（未计入后续校对）</summary>
                {selectedSub.ai_summary}
              </details>
            )}
          </div>
          <div className="review-tools ui-glass-bar">
            {totals && selectedSub.questions.length > 0 && (() => {
              const allPlaceholderPending = selectedSub.questions.every(
                (q) =>
                  q.feedback_state === 'pending_key_review' &&
                  !q.teacher_verified &&
                  q.obtained_score === 0 &&
                  (!q.rubric?.length || q.rubric.every((r) => r.status === 'pending')),
              )
              return (
                <p className="text-sm font-semibold tabular-nums text-teal-800">
                  {allPlaceholderPending ? (
                    <>待核 / 原卷满分 {Number(selectedSub.total_max.toFixed(2))} 分</>
                  ) : (
                    <>得分 {Number(totals.earned.toFixed(2))} / 原卷满分 {Number(selectedSub.total_max.toFixed(2))} 分</>
                  )}
                  {Math.abs(selectedSub.total_max - totals.possible) > 0.01 && (
                    <span className="ml-2 text-xs font-medium text-amber-800">
                      （已识别题合计 {Number(totals.possible.toFixed(2))} 分，差额{' '}
                      {Number((selectedSub.total_max - totals.possible).toFixed(2))} 分）
                    </span>
                  )}
                </p>
              )
            })()}
            {isAgentRejected ? (
              <span className="text-xs font-semibold text-rose-700">Agent 批改被拒（可重试）</span>
            ) : isAgentCancelled ? (
              <span className="text-xs font-semibold text-slate-600">批改已取消（可重试）</span>
            ) : selectedSub.status === 'pending_agent' ? (
              <span className="text-xs font-semibold text-teal-800">等待所选 Agent 完成识图批改…</span>
            ) : selectedSub.status === 'review_needed' ? (
              <>
                <Button size="sm" disabled={saving || pregrading} onClick={() => void checkSteps(false)}>
                  本地核验清单
                </Button>
                {!/^(demo|seed-demo)/i.test(selectedSub.parser_provider || '') && (
                  <Button variant="ai" size="sm" loading={pregrading} disabled={saving}
                    onClick={() => setConfirm({
                      title: '使用全局所选 Agent / 模型核验采分点？',
                      message: '将待核验主观题的题干、作答摘要和采分点发送给您在设置中选定的 Agent（或兜底模型）。结果仅供参考，严禁修改分数。',
                      onConfirm: () => void checkSteps(true),
                    })}>
                    <Sparkles className="size-3.5" /> AI 辅助核验
                  </Button>
                )}
              </>
            ) : selectedSub.status === 'confirmed' ? (
              <span className="text-xs font-semibold text-emerald-700">已确认入库</span>
            ) : (
              <span className="text-xs text-slate-600">处理中（{selectedSub.status}）</span>
            )}
            <ReviewActions key={selectedSub.id} sub={selectedSub} disabled={saving}
              onSupplement={(updated) => { setConfirmMaxAdjust(false); model.setSelectedSub(updated); void loadList() }}
              onRefresh={() => { void openDetail(selectedSub.id); void loadList(); model.onDataChanged?.() }}
              onWithdraw={() => { model.setSelectedSub(null); void loadList(); model.onDataChanged?.() }} />
            {selectedSub.status === 'review_needed' && (
              <Button variant="secondary" size="sm" disabled={saving} onClick={() => void handleSaveReviewDraft()}>
                暂存复核
              </Button>
            )}
            <Button
              variant="primary"
              size="sm"
              loading={saving}
              disabled={selectedSub.status !== 'review_needed'}
              onClick={() =>
                void handleConfirmReview(
                  confirmMaxAdjust && totals
                    ? { confirmTotalMaxAdjustment: true, adjustedTotalMax: Number(totals.possible.toFixed(2)) }
                    : undefined,
                )
              }
            >
              <Save className="w-3.5 h-3.5" />
              {saving ? '保存中...' : '保存并确认入库'}
            </Button>
          </div>
          {selectedSub.status === 'review_needed' && totals && selectedSub.questions.length > 0 && Math.abs(selectedSub.total_max - totals.possible) > 0.01 && (
            <div
              role="alert"
              className="rounded-xl border border-amber-300 bg-amber-50/90 p-3.5 text-xs text-amber-950 space-y-2"
            >
              <div className="flex items-start gap-2 font-semibold">
                <AlertCircle className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
                <span>
                  原卷满分为 {Number(selectedSub.total_max.toFixed(2))} 分，当前已识别题目满分合计仅{' '}
                  {Number(totals.possible.toFixed(2))} 分（相差{' '}
                  {Number((selectedSub.total_max - totals.possible).toFixed(2))} 分）。
                  未补齐漏识别题前，点「暂存复核」会保留原卷满分，禁止直接确认入库。
                </span>
              </div>
              <label className="inline-flex items-center gap-2 cursor-pointer text-amber-900">
                <input
                  type="checkbox"
                  checked={confirmMaxAdjust}
                  onChange={(e) => setConfirmMaxAdjust(e.target.checked)}
                  className="rounded border-amber-400"
                />
                <span>
                  我已核对原卷，显式确认将本次答卷原卷满分调整为当前已识别合计{' '}
                  {Number(totals.possible.toFixed(2))} 分（将写入审计日志）
                </span>
              </label>
            </div>
          )}
          {isAgentRejected && (
            <div role="alert" className="rounded-xl border border-rose-300 bg-rose-50/90 p-3.5 flex flex-wrap items-center justify-between gap-2 text-xs text-rose-950">
              <div className="flex items-start gap-2">
                <AlertCircle className="w-4 h-4 text-rose-700 shrink-0 mt-0.5" />
                <div className="space-y-0.5">
                  <div className="font-semibold">
                    外部 Agent（{pendingGradingJob?.target_agent_name || selectedSub.agent_target_name || selectedSub.parser_provider}）批改结果被系统拒收
                    {effectiveAgentJobId ? `（任务 #${effectiveAgentJobId}）` : ''}
                  </div>
                  <div className="text-rose-800">
                    失败原因：{effectiveAgentJobError || selectedSub.ai_summary || '回传结果未通过分值或格式校验，已拦截未入库。'}
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-1.5">
                {effectiveAgentJobId && (
                  <Button variant="primary" size="sm" type="button" loading={retryingAgentJob} onClick={() => void handleRetryAgentGrading()}>
                    <RefreshCw className="w-3 h-3" />
                    重新派发批改
                  </Button>
                )}
                <Button variant="glass" size="sm" type="button" onClick={() => void openDetail(selectedSub.id)}>
                  立即刷新
                </Button>
              </div>
            </div>
          )}
          {isAgentCancelled && !isAgentRejected && (
            <div role="status" className="rounded-xl border border-slate-300 bg-slate-50/90 p-3.5 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-800">
              <div className="flex items-center gap-2">
                <Bot className="w-4 h-4 text-slate-600 shrink-0" />
                <span>
                  外部 Agent 批改任务{effectiveAgentJobId ? ` #${effectiveAgentJobId}` : ''} 已取消，原卷图片已保留；尚未进入成绩与学情。
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                {effectiveAgentJobId && (
                  <Button variant="primary" size="sm" type="button" loading={retryingAgentJob} onClick={() => void handleRetryAgentGrading()}>
                    <RefreshCw className="w-3 h-3" />
                    重新派发批改
                  </Button>
                )}
              </div>
            </div>
          )}
          {selectedSub.status === 'pending_agent' && !isAgentRejected && !isAgentCancelled && (
            <div role="status" className="rounded-xl border border-teal-200 bg-teal-50/85 p-3.5 flex flex-wrap items-center justify-between gap-2 text-xs text-teal-950">
              <div className="flex items-center gap-2">
                <Bot className="w-4 h-4 text-teal-700 shrink-0" />
                <span>
                  原卷照片已保存，正在等待所选 Agent（{pendingGradingJob?.target_agent_name || selectedSub.agent_target_name || selectedSub.parser_provider}）识图批改
                  {effectiveAgentJobId ? `（任务 #${effectiveAgentJobId}）` : ''}；提交后将自动进入待复核状态。
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                {pendingGradingJob && (
                  <Button
                    variant="glass"
                    size="sm"
                    type="button"
                    onClick={() => {
                      void navigator.clipboard?.writeText(pendingGradingJob.prompt).then(() => {
                        setCopiedPrompt('grade')
                        window.setTimeout(() => setCopiedPrompt(''), 1600)
                      })
                    }}
                  >
                    {copiedPrompt === 'grade' ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                    {copiedPrompt === 'grade' ? '已复制指令' : '复制批改指令'}
                  </Button>
                )}
                <Button variant="glass" size="sm" type="button" onClick={() => void openDetail(selectedSub.id)}>
                  <RefreshCw className="w-3 h-3" />
                  立即刷新
                </Button>
              </div>
            </div>
          )}
          {pendingHintsJob && (
            <div role="status" className="rounded-xl border border-teal-200 bg-teal-50/85 p-3 flex flex-wrap items-center justify-between gap-2 text-xs text-teal-950">
              <div className="flex items-center gap-2">
                <Bot className="w-4 h-4 text-teal-700 shrink-0" />
                <span>
                  采分点辅助核验任务 #{pendingHintsJob.id} 已派发给 {pendingHintsJob.target_agent_name}（只读，不改分），回写后自动刷新。
                </span>
              </div>
              <Button
                variant="glass"
                size="sm"
                type="button"
                onClick={() => {
                  void navigator.clipboard?.writeText(pendingHintsJob.prompt).then(() => {
                    setCopiedPrompt('hints')
                    window.setTimeout(() => setCopiedPrompt(''), 1600)
                  })
                }}
              >
                {copiedPrompt === 'hints' ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                {copiedPrompt === 'hints' ? '已复制指令' : '复制核验指令'}
              </Button>
            </div>
          )}
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="secondary" size="sm" onClick={() => setCrossOpen(true)}>
              <Users className="w-3.5 h-3.5" />
              整班同题复核
            </Button>
            {suspectQuestionCount > 0 && (
              <Button
                variant={focusSuspectOnly ? 'primary' : 'glass'}
                size="sm"
                type="button"
                onClick={() => {
                  setFocusSuspectOnly((v) => !v)
                  setFocusPriorityOnly(false)
                }}
              >
                {focusSuspectOnly ? '显示全部题目' : `历史判分待核 (${suspectQuestionCount})`}
              </Button>
            )}
            {selectedSub.status === 'review_needed' && (
              <>
                <Button
                  variant={focusPriorityOnly ? 'primary' : 'glass'}
                  size="sm"
                  type="button"
                  onClick={() => {
                    setFocusPriorityOnly((v) => !v)
                    setFocusSuspectOnly(false)
                  }}
                >
                  {focusPriorityOnly ? '显示全部题目' : `仅看重点待核题 (${priorityQuestionCount})`}
                </Button>
                {highConfUnverifiedCount > 0 && (
                  <Button
                    variant="glass"
                    size="sm"
                    type="button"
                    disabled={saving}
                    onClick={handleBatchVerifyHighConf}
                  >
                    <Check className="w-3.5 h-3.5 text-emerald-700" />
                    一键核验高置信度客观题 ({highConfUnverifiedCount})
                  </Button>
                )}
              </>
            )}
            {onOpenStudentReport && (
              <Button
                variant="secondary"
                size="sm"
                onClick={() => onOpenStudentReport(selectedSub.student_id, selectedSub.subject)}
              >
                查看该生诊断报告 →
              </Button>
            )}
          </div>

          {suspectQuestionCount > 0 && selectedSub.status === 'confirmed' && (
            <div role="alert" className="rounded-xl border border-amber-300 bg-amber-50/90 p-3.5 text-xs text-amber-950">
              本卷包含 <b>{suspectQuestionCount}</b> 道「历史判分待核」题（已自动退出薄弱点推荐与掌握度计算）。
              请先点击上方「重开复核」进行逐题核对或更正，确认后恢复有效学情。
            </div>
          )}
          {selectedSub.audit_summary && !selectedSub.audit_summary.passed && (
            <div className="rounded-lg border border-sky-300 bg-sky-50 px-3.5 py-2.5 text-xs text-sky-900 space-y-1">
              <div className="font-semibold flex items-center gap-1.5">
                <AlertCircle className="w-4 h-4 text-sky-700" />
                四重置信度交叉核验提示：发现 {selectedSub.audit_summary.flagged_questions} 题待复核
                {selectedSub.audit_summary.paper_flags.length > 0 &&
                  ` · ${selectedSub.audit_summary.paper_flags.length} 项卷面守恒预警`}
              </div>
              {selectedSub.audit_summary.paper_flags.map((pf, i) => (
                <div key={i} className="text-[11px] text-sky-800">
                  • {pf.message}
                </div>
              ))}
            </div>
          )}

          <div className="text-[11px] text-slate-500 bg-slate-50 border border-slate-200 rounded-lg px-3 py-1.5 flex flex-wrap items-center justify-between gap-2">
            <span>
              极速快捷键复核：选中题卡后按{' '}
              <kbd className="px-1 py-0.5 bg-white border rounded font-mono">0-9</kbd> 改分、
              <kbd className="px-1 py-0.5 bg-white border rounded font-mono">F</kbd> 满分、
              <kbd className="px-1 py-0.5 bg-white border rounded font-mono">Z</kbd> 零分、
              <kbd className="px-1 py-0.5 bg-white border rounded font-mono">↑/↓</kbd> 切题、
              <kbd className="px-1 py-0.5 bg-white border rounded font-mono">Enter</kbd> 标记已核并跳至下一待核题。
            </span>
            <span className="text-teal-700 font-medium">
              当前焦点：
              {selectedSub.questions.find((q) => q.id === activeQId)?.question_no
                ? `第 ${selectedSub.questions.find((q) => q.id === activeQId)?.question_no} 题`
                : '未选中'}
            </span>
          </div>

          <Notice message={saveMessage} tone={saveMessage?.startsWith('已') ? 'success' : 'error'} />

          <div
            className={`grid gap-4 ${selectedSub.raw_images.length > 0 ? 'grid-cols-1 lg:grid-cols-12' : 'grid-cols-1'}`}
          >
            {selectedSub.raw_images.length > 0 && (
              <div className="lg:col-span-5 lg:sticky lg:top-20 lg:self-start space-y-3 lg:max-h-[calc(100dvh-158px)] overflow-y-auto pr-1 review-source">
                <div className="text-xs font-medium text-slate-500 flex items-center gap-1.5">
                  <FileImage className="w-3.5 h-3.5" />
                  原卷扫描图 ({selectedSub.raw_images.length} 页)
                </div>
                {selectedSub.raw_images.map((_, idx) => (
                  <PageImage key={selectedSub.id + '-' + idx} id={selectedSub.id} index={idx} />
                ))}
              </div>
            )}

            <fieldset disabled={selectedSub.status !== 'review_needed'} className={`${selectedSub.raw_images.length > 0 ? 'lg:col-span-7' : ''} space-y-3`}>
              {focusPriorityOnly && visibleQuestions.length === 0 && (
                <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-4 text-xs text-emerald-900 flex flex-wrap items-center justify-between gap-2">
                  <span>全部重点待核题均已核验完成，可直接点击上方「保存并确认入库」或切回全部题目抽查。</span>
                  <Button size="sm" variant="glass" type="button" onClick={() => setFocusPriorityOnly(false)}>
                    显示全部题目
                  </Button>
                </div>
              )}
              {visibleQuestions.map((q) => {
                const lowConf = q.confidence < 0.8 && !q.teacher_verified
                const isFocused = activeQId === q.id
                return (
                  <div
                    key={q.id}
                    onClick={() => setActiveQId(q.id)}
                    className={`rounded-xl border p-4 space-y-3 transition-shadow cursor-pointer ${
                      isFocused
                        ? 'border-teal-500 ring-2 ring-teal-200 bg-white'
                        : lowConf
                          ? 'border-sky-300 bg-sky-50/40'
                          : 'border-slate-200 bg-white'
                    }`}
                  >
                    {selectedSub.status === 'review_needed' && hints?.id === selectedSub.id && hints.rows[q.id] && (
                      <aside className="rounded-xl border border-sky-100 bg-sky-50 p-3 text-xs leading-6 text-sky-950">
                        <strong>{hints.model ? 'AI 辅助核验' : '本地核验清单'} · 仅供对照，不改变评分</strong>
                        <ul>{hints.rows[q.id].map((row, i) => <li key={i}>{row}</li>)}</ul>
                      </aside>
                    )}
                    {supportsStepMarks(q, selectedSub) ? (
                      <RubricEditor
                        q={q}
                        label={selectedSub.parser_provider === 'rubric' ? '按步骤评分' : '按空核对评分'}
                        change={(patch) => updateQuestionField(q.id, patch)}
                      />
                    ) : (
                      <Evidence q={q} id={selectedSub.id} hideCrop />
                    )}
                    {q.grading_meta?.assessment === 'suspect' && (
                      <div className="rounded-lg border border-amber-300 bg-amber-50/90 p-3 text-xs text-amber-950 space-y-2">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold">
                            历史判分待核 · {q.grading_meta.reason_detail || '新版判分规则或原卷校验发现疑点'}
                          </span>
                          <span className="text-[11px] font-mono text-amber-900">
                            原判 {q.grading_meta.original_score ?? q.obtained_score}/{q.max_score} 分
                            {q.grading_meta.recomputed_score != null
                              ? ` · 规则重算 ${q.grading_meta.recomputed_score}/${q.max_score} 分`
                              : ''}
                          </span>
                        </div>
                        {q.grading_meta.original_analysis && (
                          <details className="text-[11px] text-amber-900">
                            <summary className="cursor-pointer font-medium">查看原判剖析（仅教师查证，不回流学生端）</summary>
                            <div className="mt-1 rounded bg-white/80 p-2 border border-amber-200">
                              <MathText text={q.grading_meta.original_analysis} />
                            </div>
                          </details>
                        )}
                        {selectedSub.status === 'review_needed' && (
                          <div className="space-y-2 pt-1 border-t border-amber-200/80">
                            <div className="flex flex-wrap items-center gap-2">
                              <Button
                                type="button"
                                size="sm"
                                variant={q.resolution_action === 'confirmed_original' ? 'primary' : 'secondary'}
                                onClick={(e) => {
                                  e.stopPropagation()
                                  updateQuestionField(q.id, {
                                    resolution_action:
                                      q.resolution_action === 'confirmed_original' ? null : 'confirmed_original',
                                  })
                                }}
                              >
                                {q.resolution_action === 'confirmed_original' ? '✓ 已选保留原判' : '保留原判（需填理由）'}
                              </Button>
                              {q.grading_meta.recomputed_score != null && !supportsStepMarks(q, selectedSub) && (
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="secondary"
                                  onClick={(e) => {
                                    e.stopPropagation()
                                    const sVal = Number(q.grading_meta?.recomputed_score ?? q.obtained_score)
                                    updateQuestionField(q.id, {
                                      obtained_score: sVal,
                                      is_correct: sVal >= q.max_score - 0.01,
                                      error_type: sVal >= q.max_score - 0.01 ? null : q.error_type || null,
                                      resolution_action: 'corrected',
                                    })
                                  }}
                                >
                                  采纳重算分 ({q.grading_meta.recomputed_score} 分)
                                </Button>
                              )}
                            </div>
                            {q.resolution_action === 'confirmed_original' && (
                              <Input
                                aria-label={`第 ${q.question_no} 题保留原判理由`}
                                placeholder="填写保留原判的核对理由（必填）"
                                value={q.resolution_reason || ''}
                                onClick={(e) => e.stopPropagation()}
                                onChange={(e) => updateQuestionField(q.id, { resolution_reason: e.target.value })}
                                className="w-full text-xs"
                              />
                            )}
                            <Input
                              aria-label={`第 ${q.question_no} 题教师更正说明`}
                              placeholder="填写生效后的教师讲解/更正说明（选填，将覆盖失效旧解析）"
                              value={q.teacher_note ?? ''}
                              onClick={(e) => e.stopPropagation()}
                              onChange={(e) => updateQuestionField(q.id, { teacher_note: e.target.value })}
                              className="w-full text-xs"
                            />
                          </div>
                        )}
                      </div>
                    )}
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-xs font-bold px-2 py-0.5 rounded bg-slate-900 text-white">
                          第 {q.question_no} 题
                        </span>
                        {q.teacher_verified && (
                          <span className="inline-flex items-center gap-0.5 text-[11px] font-semibold px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800 border border-emerald-200">
                            <Check className="w-3 h-3" /> 已核
                          </span>
                        )}
                        <span className="text-xs text-slate-500">
                          {(
                            {
                              choice: '选择题',
                              single_choice: '单选题',
                              multi_choice: '多选题',
                              blank: '填空题',
                              fill: '填空题',
                              essay: '解答题',
                              manual: '解答题',
                              experiment: '实验题',
                            } as Record<string, string>
                          )[q.question_type] || q.question_type}
                        </span>
                        <Button
                          type="button"
                          variant="glass"
                          size="sm"
                          disabled={savingBankQid === q.id}
                          onClick={(e) => {
                            e.stopPropagation()
                            void handleSaveToBank(q.id)
                          }}
                          className="!min-h-7 !px-3 !text-[11px]"
                        >
                          <BookmarkPlus className="w-3 h-3" />
                          {savingBankQid === q.id ? '收录中…' : '收入校本题库'}
                        </Button>
                        {selectedSub.raw_images.length > 0 && !q.crop && (
                          <Button
                            type="button"
                            variant="glass"
                            size="sm"
                            onClick={() => setCropTarget(q)}
                            className="!min-h-7 !px-3 !text-[11px] text-teal-800"
                          >
                            <Crop className="w-3 h-3" />
                            框选本题原卷配图
                          </Button>
                        )}
                        {q.appeal && <strong className="text-sky-800">学生申诉 · {q.appeal}</strong>}
                        {q.audit_flags &&
                          q.audit_flags
                            .filter((af) => af.code !== 'low_confidence' && af.code !== 'student_appeal')
                            .map((af, idxAf) => (
                              <span
                                key={idxAf}
                                className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded bg-rose-100 text-rose-800 border border-rose-200"
                              >
                                <AlertCircle className="w-3 h-3" />
                                {af.message}
                              </span>
                            ))}
                        {lowConf && (
                          <span className="inline-flex items-center gap-1 text-xs font-medium text-sky-800 bg-sky-100 px-2 py-0.5 rounded">
                            <AlertCircle className="w-3 h-3" />
                            置信度 {(q.confidence * 100).toFixed(0)}% · 建议复核
                          </span>
                        )}
                      </div>

                        <div className="flex items-center gap-2 text-xs">
                          <label className="text-slate-500">得分</label>
                          {q.feedback_state === 'pending_key_review' &&
                          !q.teacher_verified &&
                          q.obtained_score === 0 &&
                          (!q.rubric?.length || q.rubric.every((r) => r.status === 'pending')) ? (
                            supportsStepMarks(q, selectedSub) ? (
                              <span className="px-2 py-1 rounded-md border border-amber-300 bg-amber-50 text-amber-900 font-semibold">
                                待核
                              </span>
                            ) : (
                              <div className="inline-flex items-center gap-1.5">
                                <Input
                                  type="number"
                                  step="0.5"
                                  min={0}
                                  max={q.max_score}
                                  aria-label={`第 ${q.question_no} 题得分`}
                                  placeholder="待核"
                                  disabled={selectedSub.status !== 'review_needed'}
                                  value={touchedPendingScores[q.id] ?? ''}
                                  onClick={(e) => e.stopPropagation()}
                                  onChange={(e) => {
                                    const raw = e.target.value
                                    setTouchedPendingScores((prev) => ({ ...prev, [q.id]: raw }))
                                    if (raw !== '') {
                                      const v = Number(raw)
                                      if (Number.isFinite(v)) {
                                        updateQuestionField(q.id, {
                                          obtained_score: v,
                                          is_correct: v >= q.max_score * 0.99,
                                        })
                                      }
                                    }
                                  }}
                                  className="w-16 text-right font-semibold tabular-nums border-amber-300 bg-amber-50/70 placeholder:text-amber-800"
                                />
                                {selectedSub.status === 'review_needed' && (
                                  <Button
                                    type="button"
                                    size="sm"
                                    variant="glass"
                                    className="!min-h-7 !px-2 !text-[11px] text-emerald-800"
                                    onClick={(e) => {
                                      e.stopPropagation()
                                      setTouchedPendingScores((prev) => ({ ...prev, [q.id]: String(q.max_score) }))
                                      updateQuestionField(q.id, {
                                        obtained_score: q.max_score,
                                        is_correct: true,
                                      })
                                    }}
                                  >
                                    满分
                                  </Button>
                                )}
                              </div>
                            )
                          ) : (
                            <Input
                              type="number"
                              step="0.5"
                              aria-label={`第 ${q.question_no} 题得分`}
                              disabled={supportsStepMarks(q, selectedSub)}
                              value={q.obtained_score}
                              onChange={(e) =>
                                updateQuestionField(q.id, {
                                  obtained_score: Number(e.target.value),
                                  is_correct: Number(e.target.value) >= q.max_score * 0.99,
                                })
                              }
                              className="w-16 text-right font-semibold tabular-nums"
                            />
                          )}
                          <span className="text-slate-400">/</span>
                        <Input
                          type="number"
                          step="0.5"
                          disabled={['local', 'rubric', 'OMR'].includes(selectedSub.parser_provider || '')}
                          value={q.max_score}
                          onChange={(e) => updateQuestionField(q.id, { max_score: Number(e.target.value) })}
                          className="w-16 text-right tabular-nums text-slate-600"
                        />
                      </div>
                    </div>

                    <div className="text-sm text-slate-900 leading-relaxed">
                      <MathText text={q.stem_latex} />
                    </div>

                    {q.crop && selectedSub.raw_images.length > 0 ? (
                      <div className="space-y-2">
                        <CropFigure
                          submissionId={selectedSub.id}
                          questionId={q.id}
                          version={cropVersion}
                          onRecrop={() => setCropTarget(q)}
                        />
                        {q.rubric && q.rubric.length > 0 && (
                          <div className="flex flex-wrap gap-1.5 px-1">
                            {q.rubric.map((r, ri) => (
                              <span
                                key={ri}
                                className={`text-[11px] px-2 py-0.5 rounded-full border font-medium ${
                                  r.status === 'hit'
                                    ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                                    : r.status === 'partial'
                                      ? 'bg-sky-50 border-sky-200 text-sky-800'
                                      : 'bg-rose-50 border-rose-200 text-rose-800'
                                }`}
                              >
                                {r.status === 'hit' ? '✓' : r.status === 'partial' ? '△' : '✗'} {r.name}（
                                {r.points}分）
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    ) : q.figure_svg ? (
                      <VectorFigure
                        svg={q.figure_svg}
                        caption={q.figure_caption || q.figure_desc}
                        badge={
                          selectedSub.raw_images.length > 0
                            ? '题目适配示意图（可点击上方框选原卷原图）'
                            : '题目适配示意图'
                        }
                      />
                    ) : null}

                    {q.figure_desc && (
                      <div className="text-xs text-slate-600 bg-slate-50 px-2.5 py-1.5 rounded border border-slate-200">
                        配图说明：{q.figure_desc}
                      </div>
                    )}

                    <div className="text-xs text-slate-700 bg-slate-50 px-3 py-2 rounded-lg space-y-1">
                      <div>
                        <span className="font-medium text-slate-500">学生作答：</span>
                        {q.display_parts && q.display_parts.length > 0 ? (
                          <div className="mt-1 space-y-0.5 pl-2 border-l-2 border-slate-200">
                            {q.display_parts.map((pt) => (
                              <div key={pt.index}>
                                <span className="font-semibold">{pt.label}：</span>
                                <MathText text={pt.student_answer || '未作答'} />
                              </div>
                            ))}
                          </div>
                        ) : (
                          <MathText text={q.student_answer_summary} />
                        )}
                      </div>
                      {(q.display_analysis || q.ai_analysis) && (
                        <div>
                          <span className="font-medium text-slate-500">剖析与反馈：</span>
                          <MathText text={q.display_analysis || q.ai_analysis || ''} />
                        </div>
                      )}
                    </div>

                    {/* Error type selector + Knowledge node tags */}
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
                      <div>
                        <label className="block text-xs text-slate-500 mb-1">错因分类</label>
                        <Select
                          value={q.error_type || ''}
                          disabled={q.obtained_score >= q.max_score * 0.99}
                          onChange={(e) => updateQuestionField(q.id, { error_type: e.target.value || null })}
                          className="w-full text-xs disabled:bg-slate-50 disabled:text-slate-400"
                        >
                          <option value="">（本题满分 / 无错因）</option>
                          {(kg?.error_types || []).map((et) => (
                            <option key={et} value={et}>
                              {et}
                            </option>
                          ))}
                        </Select>
                      </div>

                      <KnowledgePicker
                        key={q.id}
                        nodes={kg?.nodes || []}
                        selected={q.knowledge_node_ids}
                        toggle={(node) => toggleKnowledgeNode(q.id, node)}
                      />
                    </div>
                  </div>
                )
              })}
            </fieldset>
          </div>
        </Card>
      )}

      {selectedSub && cropTarget && (
        <ManualCropModal
          open={Boolean(cropTarget)}
          submissionId={selectedSub.id}
          questionId={cropTarget.id}
          questionNo={cropTarget.question_no}
          pageCount={selectedSub.raw_images.length}
          initialPage={cropTarget.page || 1}
          initialBox={cropTarget.box}
          onClose={() => setCropTarget(null)}
          onSaved={async () => {
            setCropVersion((v) => v + 1)
            await openDetail(selectedSub.id)
          }}
        />
      )}

      {selectedSub && (
        <CrossStudentQuestionReview
          open={crossOpen}
          onClose={() => setCrossOpen(false)}
          examId={selectedSub.exam_id}
          examTitle={selectedSub.exam_title}
          subject={selectedSub.subject}
          stage={selectedSub.stage}
          currentDetail={selectedSub}
          submissions={model.submissions}
          onOpenSubmission={(id) => {
            setCrossOpen(false)
            void openDetail(id)
          }}
          onChanged={(updated, questionId) => {
            model.setSelectedSub(prev => prev?.id === updated.id ? {
              ...updated, questions: updated.questions.map(q => q.id === questionId
                ? q : prev.questions.find(draft => draft.id === q.id) || q),
            } : prev)
            void model.loadList()
            model.onDataChanged?.()
          }}
          pendingRestore={pendingReviewRestore}
          onRestoreApplied={clearPendingReviewRestore}
        />
      )}
    </>
  )
}
