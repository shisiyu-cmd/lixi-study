import { Camera, ChevronRight, Lightbulb, Printer, Sparkles, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Attach, ResponseField } from '../../components/Answers'
import { ExamPaperPreview } from '../../components/ExamPaperPreview'
import { VectorFigure } from '../../components/FigureBox'
import { MathText } from '../../components/MathText'
import {
  Button,
  Collapse,
  Card,
  EmptyState,
  Hint,
  Input,
  Modal,
  Pressable,
  Skeleton,
  TierBadge,
} from '../../components/ui'
import { api } from '../../lib/api'

import { ExamStats } from '../exam-studio/ExamStats'
import { figureWidthPx } from '../exam-studio/paperSpecs'
import { Evidence } from '../grading/Evidence'
import type { useStudio } from './useStudio'
export function StudentTaskCenter(
  model: ReturnType<typeof useStudio> & {
    folded: boolean
    onToggleWidth: () => void
    initialViewport?: import('./models').PaperViewportState
    onViewportChange?: (vp: import('./models').PaperViewportState) => void
    preflightOpen?: boolean
    onPreflightOpenChange?: (open: boolean) => void
    onStartPresentation?: (paper: import('./models').Paper, startIndex?: number) => void
  },
) {
  const {
    teacher,
    student,
    stepChecks,
    setStepChecks,
    busy,
    opened,
    open,
    answers,
    fill,
    attachments,
    attach,
    result,
    tasks,
    current,
    task,
    submit,
    files,
    catalog,
    replaceItem,
    moveItem,
    changePoints,
    deleteItem,
    addItem,
  } = model
  const [hintStep, setHintStep] = useState<Record<number, number>>({})
  const [deletingDraft, setDeletingDraft] = useState<import('./models').Paper | null>(null)
  useEffect(() => {
    setHintStep({})
  }, [opened?.id])

  return (
    <>
      {opened && teacher && ['class', 'custom', 'tiers', 'personal'].includes(opened.mode) && (
        <Card>
          <ExamStats id={opened.exam} />
        </Card>
      )}
      {opened && teacher && !result && (
        <ExamPaperPreview
          key={opened.mode + ':' + opened.id}
          folded={model.folded}
          onToggleWidth={model.onToggleWidth}
          paper={opened}
          onDownload={(kind, layout, expectedRevision, spacing) => files(opened, kind, layout, expectedRevision, spacing)}
          onClose={() => {
            current.current++
            open(undefined)
          }}
          editable={teacher && !opened.submission}
          busy={busy}
          catalog={catalog || []}
          onReplace={replaceItem}
          onPreviewCandidates={model.previewCandidates}
          onApplyCandidate={model.applyCandidate}
          agentMode={model.agentBridge.ai_execution_mode}
          preferredAgent={model.agentBridge.preferred_agent}
          preferredAgentName={model.agentBridge.preferred_agent_name}
          agentCatalog={model.agentBridge.agent_catalog}
          paperAgentJobs={model.paperAgentJobs}
          onRequestAgentVariant={model.requestAgentVariant}
          onApproveAgentJob={model.approveAgentJob}
          onApproveItemReview={model.approveItemReview}
          onCancelAgentJob={model.cancelAgentJob}
          onSwitchPreferredAgent={model.switchPreferredAgent}
          onRefreshAgentJobs={model.refreshPaperAgentJobs}
          onMove={moveItem}
          onPoints={changePoints}
          onDelete={deleteItem}
          onAdd={addItem}
          initialViewport={model.initialViewport}
          onViewportChange={model.onViewportChange}
          canUndo={model.canUndo}
          canRedo={model.canRedo}
          onUndo={() => void model.undo()}
          onRedo={() => void model.redo()}
          preflightOpen={model.preflightOpen}
          onPreflightOpenChange={model.onPreflightOpenChange}
          onStartPresentation={model.onStartPresentation}
        />
      )}
      {opened && (!teacher || result) && (
        <Card
          data-unsaved={
            (!result &&
              (busy ||
                answers.some(Boolean) ||
                attachments.length > 0 ||
                Object.keys(stepChecks).length > 0)) ||
            undefined
          }
        >
          <div className="flex flex-wrap items-center gap-2.5 justify-between">
            <h2>
              {opened.name} · {opened.title}
            </h2>
            <Button
              variant="ghost"
              size="sm"
              disabled={busy}
              onClick={() => {
                current.current++
                open(undefined)
              }}
            >
              收起
            </Button>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <Button variant="secondary" onClick={() => files(opened, 'student')}>
              <Printer size={16} />
              试卷 PDF
            </Button>
            <Button variant="secondary" onClick={() => files(opened, 'word')}>
              试卷 Word
            </Button>
            {teacher && (
              <Button variant="secondary" onClick={() => files(opened, 'answers')}>
                解析 Word
              </Button>
            )}
            {teacher && (
              <>
                <Button variant="secondary" onClick={() => files(opened, 'key')}>
                  教师解析
                </Button>
                {opened.items.length > 40 && (
                  <span className="text-xs text-slate-600">OMR 识别卡最多 40 题，请分卷或用配套答题卡。</span>
                )}
                {(opened.omr_available ?? opened.choice) && (
                  <Button variant="secondary" onClick={() => files(opened, 'card')}>
                    OMR 识别卡
                  </Button>
                )}
                <Button variant="secondary" onClick={() => files(opened, 'zip')}>
                  打包本次试卷
                </Button>
              </>
            )}
          </div>

          {result?.status === 'review_needed' && (
            <div className="rounded-lg bg-slate-50 text-sm text-slate-700 p-3.5">
              等待老师复核，确认后更新总分和掌握度。
            </div>
          )}
          {result && result.status === 'confirmed' && (
            <div className="achievement rounded-lg bg-teal-50 text-sm text-teal-900 p-3.5">
              <b>
                {result.total_obtained} / {result.total_max} 分
              </b>
              　
              {opened.mode !== 'custom' &&
              result.questions.some(
                (q, i) =>
                  i > 0 &&
                  !result.questions
                    .slice(i + 1)
                    .some(
                      (later) => !later.is_correct && later.knowledge_node_ids[0] === q.knowledge_node_ids[0],
                    ) &&
                  q.is_correct &&
                  result.questions[i - 1].is_correct &&
                  q.knowledge_node_ids[0] === result.questions[i - 1].knowledge_node_ids[0],
              )
                ? '连续答对两题，知识点通关！'
                : '本次练习已完成'}
            </div>
          )}
          {opened.items.map((item, i) => {
            const r = result?.questions[i],
              canAnswer = student && !opened.submission && !result
            const showSectionHeader =
              Boolean(item.section) && (i === 0 || opened.items[i - 1]?.section !== item.section)
            const sectionItems = showSectionHeader
              ? opened.items.filter((x) => x.section === item.section)
              : []
            const sectionPts = sectionItems.reduce((acc, x) => acc + (x.points || 0), 0)
            return (
              <div key={i} className="space-y-2">
                {showSectionHeader && (
                  <div className="pt-3 pb-1 border-b border-slate-200 flex items-center justify-between">
                    <h3 className="text-sm font-bold text-slate-900">{item.section}</h3>
                    <span className="text-xs text-slate-500">
                      共 {sectionItems.length} 题{sectionPts > 0 ? ` · 共 ${sectionPts} 分` : ''}
                    </span>
                  </div>
                )}
                <div className="border-t border-slate-100 pt-4 space-y-3">
                  <div className="flex flex-wrap items-center gap-2.5 justify-between">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Hint>{item.name}</Hint>
                      {item.is_innovation && (
                        <span className="inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-0.5 rounded-full bg-indigo-100 text-indigo-900 border border-indigo-200">
                          <Sparkles className="w-3 h-3" />
                          {item.innovation_label || '创新探究题'}
                        </span>
                      )}
                      {item.context_carrier && (
                        <span className="text-[11px] px-2 py-0.5 rounded bg-teal-50 text-teal-800 border border-teal-100">
                          情境：{item.context_carrier}
                        </span>
                      )}
                    </div>
                    {item.tier && <TierBadge tier={item.tier} />}
                  </div>
                  <ResponseField
                    item={item}
                    i={i}
                    value={r?.student_answer_summary || answers[i]}
                    displayParts={r?.display_parts}
                    disabled={!canAnswer}
                    change={(value) => fill(answers.map((a, j) => (i === j ? value : a)))}
                  />
                  {item.figure_svg && (
                    <VectorFigure
                      svg={item.figure_svg}
                      caption={item.figure_caption}
                      maxWidthPx={figureWidthPx(item, 'a4_single')}
                    />
                  )}
                  {student && !result && item.scaffolding_hints && item.scaffolding_hints.length > 0 && (
                    <div
                      data-hints
                      aria-live="polite"
                      className="rounded-lg border border-indigo-200/90 bg-indigo-50/50 p-3 space-y-2 text-xs"
                      onTransitionEnd={(event) => {
                        if (event.propertyName === 'grid-template-rows') {
                          event.currentTarget.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
                        }
                      }}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="inline-flex items-center gap-1.5 font-semibold text-indigo-900">
                          <Lightbulb className="w-3.5 h-3.5 text-indigo-600" />
                          苏格拉底三阶提示
                        </span>
                        {(hintStep[i] || 0) < item.scaffolding_hints.length ? (
                          <Button
                            size="sm"
                            variant="ai"
                            onClick={(event) => {
                              const panel = event.currentTarget.closest('[data-hints]')
                              if (panel && window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
                                requestAnimationFrame(() => panel.scrollIntoView({ block: 'nearest' }))
                              }
                              setHintStep((prev) => ({
                                ...prev,
                                [i]: Math.min(item.scaffolding_hints!.length, (prev[i] || 0) + 1),
                              }))
                            }}
                          >
                            解锁提示 {(hintStep[i] || 0) + 1}/{item.scaffolding_hints.length}
                          </Button>
                        ) : (
                          <span className="text-[11px] text-indigo-700">
                            已解锁全部 {item.scaffolding_hints.length} 阶提示
                          </span>
                        )}
                      </div>
                      {item.scaffolding_hints.map((hint, index) => {
                        const unlocked = (hintStep[i] || 0) > index
                        return (
                          <Collapse key={index} open={unlocked}>
                            {unlocked && (
                              <div className="grid gap-1 py-1 leading-6 text-slate-700">
                                <strong className="text-indigo-900">
                                  {['① 思路破冰', '② 关键转换', '③ 避坑核验'][index] || '提示 ' + (index + 1)}
                                </strong>
                                <MathText text={hint} />
                              </div>
                            )}
                          </Collapse>
                        )
                      })}
                    </div>
                  )}
                  {student && !result && item.kind === 'manual' && (
                    <div className="rounded-lg border border-teal-200 bg-teal-50/50 p-3 space-y-2 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-medium text-teal-900 inline-flex items-center gap-1.5">
                          <Camera className="w-3.5 h-3.5 text-teal-700" />
                          解答过程拍照核对采分点（逐条比对步骤得分）
                        </span>
                        <label className="ui-press ui-btn ui-primary ui-sm cursor-pointer">
                          {stepChecks[i]?.busy ? '正在核对步骤...' : '拍手写步骤自测'}
                          <Input
                            type="file"
                            accept="image/jpeg,image/png,image/webp"
                            className="sr-only"
                            disabled={!!stepChecks[i]?.busy}
                            onChange={async (e) => {
                              const file = e.target.files?.[0]
                              e.target.value = ''
                              if (!file || !opened) return
                              setStepChecks((prev) => ({ ...prev, [i]: { busy: true } }))
                              try {
                                const chk = await api.gradeStepPhoto(opened.id, i, file)
                                setStepChecks((prev) => ({ ...prev, [i]: { busy: false, ...chk } }))
                                if (chk.agent_queued && chk.agent_job) {
                                  const jobId = chk.agent_job.id
                                  const pid = opened.id
                                  const poll = window.setInterval(async () => {
                                    try {
                                      const st = await api.getStepCheckJob(pid, jobId)
                                      if (st.status === 'completed' && st.result) {
                                        window.clearInterval(poll)
                                        setStepChecks((prev) => ({ ...prev, [i]: { busy: false, ...st.result! } }))
                                      } else if (st.status === 'cancelled') {
                                        window.clearInterval(poll)
                                      }
                                    } catch {
                                      window.clearInterval(poll)
                                    }
                                  }, 2500)
                                }
                              } catch (err) {
                                setStepChecks((prev) => ({
                                  ...prev,
                                  [i]: {
                                    busy: false,
                                    error: err instanceof Error ? err.message : '核对失败',
                                  },
                                }))
                              }
                            }}
                          />
                        </label>
                      </div>
                      {stepChecks[i]?.error && <div className="text-rose-700">{stepChecks[i].error}</div>}
                      {stepChecks[i]?.hits && (
                        <div className="space-y-1.5 bg-white rounded-md p-2.5 border border-teal-100">
                          <div className="flex items-center justify-between font-semibold text-slate-800">
                            <span>步骤核对结果：{stepChecks[i].student_steps_summary}</span>
                            <span className="text-teal-700">
                              {stepChecks[i].auto_graded === false || stepChecks[i].earned_score == null
                                ? `待人工自查（满分 ${stepChecks[i].max_score} 分）`
                                : `预估 ${stepChecks[i].earned_score} / ${stepChecks[i].max_score} 分`}
                            </span>
                          </div>
                          <div className="space-y-1">
                            {stepChecks[i].hits!.map((h, hi) => (
                              <div key={hi} className="flex items-start justify-between gap-2 text-[11px]">
                                <span>
                                  <span
                                    className={
                                      h.status === 'hit'
                                        ? 'text-emerald-700 font-bold mr-1'
                                        : h.status === 'partial'
                                          ? 'text-indigo-700 font-bold mr-1'
                                          : h.status === 'pending'
                                            ? 'text-slate-600 font-bold mr-1'
                                            : 'text-rose-700 font-bold mr-1'
                                    }
                                  >
                                    {h.status === 'hit'
                                      ? '✓ 命中'
                                      : h.status === 'partial'
                                        ? '△ 部分'
                                        : h.status === 'pending'
                                          ? '○ 待自查'
                                          : '✗ 遗漏'}
                                  </span>
                                  {h.name}（{h.points}分）—{' '}
                                  <span className="text-slate-500">{h.evidence}</span>
                                </span>
                              </div>
                            ))}
                          </div>
                          {stepChecks[i].coaching_tip && (
                            <div className="text-[11px] text-teal-800 pt-1 border-t border-slate-100">
                              提示：{stepChecks[i].coaching_tip}
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  )}
                  {r && <Evidence q={r} id={result!.id} />}
                  {r ? (
                    (() => {
                      const fbState = r.feedback_state || (r.rubric?.some((s) => s.status === 'pending') ? 'pending_review' : 'confirmed')
                      const isPendingKey = fbState === 'pending_key_review'
                      const isPending = isPendingKey || fbState === 'pending_review'
                      const isAppealed = fbState === 'appealed'
                      const isCorrected = fbState === 'corrected'
                      const statusLabel = isPendingKey
                        ? '参考答案核对中'
                        : isPending
                          ? '待老师复核'
                          : isAppealed
                            ? '申诉复核中'
                            : isCorrected
                              ? r.is_correct
                                ? '教师已更正 · 正确'
                                : '教师已更正'
                              : r.is_correct
                                ? '正确'
                                : '再想一想'
                      const toneCls = isPending || isAppealed
                        ? 'text-sky-800'
                        : r.is_correct
                          ? 'text-emerald-700'
                          : 'text-indigo-800'
                      const analysisText =
                        r.display_analysis !== undefined && r.display_analysis !== null
                          ? r.display_analysis
                          : isPending
                            ? ''
                            : r.ai_analysis || ''
                      return (
                        <div className={`space-y-1 text-sm break-words ${toneCls}`}>
                          <p>
                            <span className="font-semibold">{statusLabel}</span>
                            {!isPending && (
                              <span className="ml-1.5 text-xs tabular-nums">
                                ({r.obtained_score}/{r.max_score} 分)
                              </span>
                            )}
                            {(!r.display_parts || r.display_parts.length === 0) && (
                              <>
                                {' · 作答 '}
                                <MathText
                                  text={r.student_answer_summary || (result?.raw_images.length ? '见原卷' : '未作答')}
                                />
                              </>
                            )}
                          </p>
                          {r.display_parts && r.display_parts.length > 0 && (
                            <div className="text-xs text-slate-700 space-y-0.5 pl-2 border-l-2 border-slate-200">
                              {r.display_parts.map((pt) => (
                                <div key={pt.index} className="break-words">
                                  <span className="font-semibold">{pt.label}：</span>
                                  <MathText text={pt.student_answer || '未作答'} />
                                </div>
                              ))}
                            </div>
                          )}
                          {analysisText && (
                            <div className="text-xs text-slate-700 leading-relaxed">
                              <MathText text={analysisText} />
                            </div>
                          )}
                        </div>
                      )
                    })()
                  ) : (
                    teacher && (
                      <div className="space-y-1">
                        {(item.key || (item.sub_questions && item.sub_questions.length > 0)) && (
                          <p className="text-xs text-emerald-800 font-medium">
                            参考答案：
                            {item.key && <span className="font-mono mr-2">{item.key}</span>}
                            {(item.sub_questions || []).map((sub, k) => (
                              <span key={k} className="mr-2">
                                {sub.label || `(${k + 1})`}
                                {sub.answer || ''}
                                {sub.unit ? ' ' + sub.unit : ''}
                              </span>
                            ))}
                          </p>
                        )}
                        <p className="text-xs text-slate-500">
                          <MathText text={item.solution || ''} />
                        </p>
                        {item.rubric && item.rubric.length > 0 && (
                          <div className="text-xs text-slate-500 bg-slate-50 rounded-lg px-3 py-2 space-y-0.5">
                            <span className="font-semibold text-slate-600">采分点：</span>
                            {item.rubric.map((step, sIdx) => (
                              <span key={sIdx} className="mr-3">
                                · <MathText text={step.name} />（{step.points}分）
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    )
                  )}
                </div>
              </div>
            )
          })}
          {student && !result && !opened.submission && (
            <>
              <Attach key={opened.id} pick={attach} />
              <Button
                variant="primary"
                disabled={
                  busy ||
                  answers.some(
                    (a, i) => !a.trim() && !(opened.items[i].kind === 'manual' && attachments.length),
                  )
                }
                onClick={() => submit(opened.items.map((_, idx) => (hintStep[idx] || 0) > 0))}
              >
                确认交卷
              </Button>
            </>
          )}
        </Card>
      )}
      {tasks && (
        <Card>
          <h2>{model.draft ? '我的草稿' : teacher ? '派发记录' : '作业与任务'}</h2>

          {!tasks.data && !tasks.error && <Skeleton />}
          {tasks.data?.length === 0 && (
            <EmptyState
              title={model.draft ? '还没有试卷草稿' : teacher ? '暂无派发记录' : '暂无作业'}
              description={
                model.draft ? '这里会显示当前学段和科目最近保存的 20 份草稿。' : teacher ? '按教学进度选择题型和范围，生成后在这里回看。' : '老师派发的练习会显示在这里。'
              }
            />
          )}
          {tasks.data?.map((p) => (
            <div
              key={p.id}
              className="flex items-center gap-2 border-t border-slate-100 pt-4"
            >
              <Pressable
                disabled={busy}
                className="flex flex-1 min-w-0 flex-wrap items-center gap-2.5 justify-between text-left"
                onClick={() => task(p)}
              >
                <span className="truncate">
                  {p.name} · {p.title} #{p.id}
                </span>
                <span className="flex flex-wrap items-center gap-2.5 text-xs text-slate-500">
                  {p.count ?? p.items.length} 题 · {p.total} 分 {p.due && ' · 截止 ' + p.due}　
                  {p.mode === 'draft' ? '草稿' : p.status === 'review_needed' ? '待复核' : p.submission ? '已完成' : '待完成'}
                  <ChevronRight size={16} />
                </span>
              </Pressable>
              {teacher && p.mode === 'draft' && (
                <button
                  type="button"
                  disabled={busy}
                  aria-label={`删除草稿 ${p.title} #${p.id}`}
                  title="删除草稿"
                  onClick={(e) => {
                    e.stopPropagation()
                    setDeletingDraft(p)
                  }}
                  className="shrink-0 p-2 rounded-full text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors disabled:opacity-40"
                >
                  <Trash2 size={15} />
                </button>
              )}
            </div>
          ))}
        </Card>
      )}
      <Modal
        open={Boolean(deletingDraft)}
        onClose={() => !busy && setDeletingDraft(null)}
        title="删除试卷草稿？"
        width="max-w-md"
      >
        <p className="text-sm text-slate-600 leading-relaxed mb-4">
          确定永久删除私有草稿「<strong>{deletingDraft?.title}</strong>」（#{deletingDraft?.id}）吗？已派发给学生的独立试卷副本不受影响，草稿本身删除后无法恢复。
        </p>
        <div className="flex justify-end gap-2">
          <Button
            variant="secondary"
            size="sm"
            type="button"
            disabled={busy}
            onClick={() => setDeletingDraft(null)}
          >
            取消
          </Button>
          <Button
            variant="danger"
            size="sm"
            type="button"
            loading={busy}
            onClick={async () => {
              const target = deletingDraft
              if (!target) return
              await model.deleteDraft(target)
              setDeletingDraft(null)
            }}
          >
            确认删除
          </Button>
        </div>
      </Modal>
    </>
  )
}
