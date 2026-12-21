import { KnowledgePicker } from './KnowledgePicker'
import { AlertCircle, BookmarkPlus, Crop, FileImage, Save, Sparkles, Users } from 'lucide-react'
import { useEffect, useState } from 'react'
import { RubricEditor } from '../../components/Answers'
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
  const [savingBankQid, setSavingBankQid] = useState<number | null>(null)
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
    updateQuestionField,
    toggleKnowledgeNode,
    handleConfirmReview,
    pendingReviewRestore,
    clearPendingReviewRestore,
  } = model

  useEffect(() => {
    if (pendingReviewRestore && selectedSub && selectedSub.exam_id === pendingReviewRestore.examId) {
      setCrossOpen(true)
    }
  }, [pendingReviewRestore, selectedSub])

  const totals = selectedSub?.questions.reduce(
    (sum, q) => ({
      earned: sum.earned + q.obtained_score,
      possible: sum.possible + q.max_score,
    }),
    { earned: 0, possible: 0 },
  )

  async function checkSteps(model: boolean) {
    if (!selectedSub || selectedSub.status !== 'review_needed') return
    setPregrading(true)
    try {
      const res = await api.aiPregradeSubmission(selectedSub.id, model ? 'model' : 'checklist')
      setHints({ id: selectedSub.id, rows: res.suggestions, model })
      toast(res.pregraded_questions
        ? `已为 ${res.pregraded_questions} 道题生成核验提示，未改动评分`
        : '没有待核验的主观题，已核验题和申诉题会跳过', 'info')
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
            {totals && selectedSub.questions.length > 0 && (
              <p className="text-sm font-semibold tabular-nums text-teal-800">
                当前逐题合计 {Number(totals.earned.toFixed(2))} / {Number(totals.possible.toFixed(2))} 分
              </p>
            )}
            {selectedSub.status === 'review_needed' ? (
              <>
                <Button size="sm" disabled={saving || pregrading} onClick={() => void checkSteps(false)}>
                  本地核验清单
                </Button>
                {!/^(demo|seed-demo)/i.test(selectedSub.parser_provider || '') && (
                  <Button variant="ai" size="sm" loading={pregrading} disabled={saving}
                    onClick={() => setConfirm({
                      title: '使用模型核验采分点？',
                      message: '会向已配置的模型服务发送待核验主观题的题干、作答摘要和采分点，计入识别额度。结果仅供参考，不会修改分数。请确认内容可发送。',
                      onConfirm: () => void checkSteps(true),
                    })}>
                    <Sparkles className="size-3.5" /> AI 辅助核验
                  </Button>
                )}
              </>
            ) : <span className="text-xs text-slate-600">已确认入库</span>}
            <Button variant="primary" size="sm" loading={saving} onClick={handleConfirmReview}>
              <Save className="w-3.5 h-3.5" />
              {saving ? '保存中...' : '保存并确认入库'}
            </Button>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" size="sm" onClick={() => setCrossOpen(true)}>
              <Users className="w-3.5 h-3.5" />
              整班同题复核
            </Button>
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
              极速快捷键复核：点击任意题卡选中后，按键盘{' '}
              <kbd className="px-1 py-0.5 bg-white border rounded font-mono">0-9</kbd> 改分，按{' '}
              <kbd className="px-1 py-0.5 bg-white border rounded font-mono">Enter</kbd>{' '}
              标记已核并跳至下一题。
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

            <div className={`${selectedSub.raw_images.length > 0 ? 'lg:col-span-7' : ''} space-y-3`}>
              {selectedSub.questions.map((q) => {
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
                    {selectedSub.parser_provider === 'rubric' && q.rubric?.length ? (
                      <RubricEditor q={q} change={(patch) => updateQuestionField(q.id, patch)} />
                    ) : (
                      <Evidence q={q} id={selectedSub.id} hideCrop />
                    )}
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-xs font-bold px-2 py-0.5 rounded bg-slate-900 text-white">
                          第 {q.question_no} 题
                        </span>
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
                        <Input
                          type="number"
                          step="0.5"
                          disabled={selectedSub.parser_provider === 'rubric' && !!q.rubric?.length}
                          value={q.obtained_score}
                          onChange={(e) =>
                            updateQuestionField(q.id, {
                              obtained_score: Number(e.target.value),
                              is_correct: Number(e.target.value) >= q.max_score * 0.99,
                            })
                          }
                          className="w-16 text-right font-semibold tabular-nums"
                        />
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
                        <MathText text={q.student_answer_summary} />
                      </div>
                      {q.ai_analysis && (
                        <div>
                          <span className="font-medium text-slate-500">AI 剖析：</span>
                          <MathText text={q.ai_analysis} />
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
            </div>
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
