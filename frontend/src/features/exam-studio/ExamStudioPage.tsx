import { PanelLeftClose, PanelLeftOpen, ShieldCheck, Sparkles } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Button, Card, Collapse, EmptyState, Meter, Notice, SectionHeader } from '../../components/ui'

import type { StudioProps } from '../exam-studio/models'
import { BlueprintPicker } from './BlueprintPicker'
import { InnovationAndBankModal } from './InnovationAndBankModal'
import { OpenBank } from './OpenBank'
import { PracticeSettings } from './PracticeSettings'
import { DraftDispatch } from './DraftDispatch'
import { StudentTaskCenter } from './StudentTaskCenter'
import { useStudio } from './useStudio'
export function ExamStudioPage(props: StudioProps) {
  const model = useStudio(props)
  const [folded, fold] = useState(false)
  const [innModalOpen, setInnModalOpen] = useState(false)
  const [preflightOpen, setPreflightOpen] = useState(false)
  const settingsRef = useRef<HTMLDivElement>(null)
  const previewRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    props.onStudioActionRegister?.({
      openPreflight: () => {
        if (model.opened) setPreflightOpen(true)
      },
      undo: model.undo,
      redo: model.redo,
      canUndo: model.canUndo,
      canRedo: model.canRedo,
      hasPaper: Boolean(model.opened),
      saveStatus: model.saveStatus,
      retrySave: model.retryLastEdit,
    })
  }, [
    props.onStudioActionRegister,
    model.opened,
    model.undo,
    model.redo,
    model.canUndo,
    model.canRedo,
    model.saveStatus,
    model.retryLastEdit,
  ])
  useEffect(() => {
    if (!props.entry) return
    fold(false)
    const frame = requestAnimationFrame(() => {
      settingsRef.current?.focus({ preventScroll: true })
      window.scrollTo(0, 0)
    })
    return () => cancelAnimationFrame(frame)
  }, [props.entry])
  useEffect(() => {
    if (!model.teacher || !model.previewSequence) return
    const frame = requestAnimationFrame(() => {
      const panel = previewRef.current
      if (!panel) return
      panel.focus({ preventScroll: true })
      panel.scrollIntoView({ block: 'start', behavior: 'instant' })
    })
    return () => cancelAnimationFrame(frame)
  }, [model.previewSequence, model.teacher])
  const {
    msg,
    error,
    tasks,
    student,
    teacher,
    onlyTasks,
    effectiveCount,
    total,
    target,
    opened,
    mode,
    preflight,
    catalog,
    stage,
    insertCustomItem,
  } = model
  const bank = teacher && (
    <OpenBank subject={props.subject} stage={stage || 'senior'} catalog={catalog || []}
      paper={opened} busy={model.busy} insert={model.insertReviewed} />
  )
  if (!teacher && !props.students.length)
    return (
      <Card>
        <EmptyState title="当前学科还没有在读学生" description="请先添加学生，或切换到已获授权的学科。" />
        {bank}
      </Card>
    )
  return (
    <div className="space-y-3 outline-none" ref={settingsRef} tabIndex={-1} role="region" aria-label={teacher ? '智能出卷工作台' : '学习任务'}>
      <Notice message={msg} />
      {model.conflictMsg && (
        <div
          role="alert"
          className="rounded-2xl border border-rose-200 bg-rose-50/90 px-4 py-3 flex flex-wrap items-center justify-between gap-3 text-sm text-rose-900"
        >
          <span>{model.conflictMsg}</span>
          <div className="flex items-center gap-2 shrink-0">
            <Button variant="glass" size="sm" onClick={() => void model.reloadLatest()}>
              重新加载最新版
            </Button>
            <Button variant="primary" size="sm" onClick={() => void model.cloneCurrentToDraft()}>
              另存为私有草稿
            </Button>
          </div>
        </div>
      )}
      {(error || tasks?.error) && <p role="alert">{error || tasks?.error}</p>}
      {teacher && (
        <SectionHeader
          title="组卷工作台"
          description={model.draft ? '当前仅生成试卷，可编辑和导出，不会派发给学生。' : '按学情和教学进度安排练习'}
          action={
            <div className="flex flex-wrap items-center gap-2">
              <div role="group" aria-label="题库与创新" className="ui-glass-bar flex flex-wrap items-center gap-1 rounded-lg border p-1">
              {bank}
              <Button variant="glass" size="sm" onClick={() => setInnModalOpen(true)}>
                <Sparkles className="w-4 h-4 text-indigo-600" strokeWidth={1.8} />
                校本题库与创新题
              </Button>
              </div>
              <Button variant="glass" size="sm" onClick={() => fold(!folded)} aria-expanded={!folded}>
                {folded ? <PanelLeftOpen className="w-4 h-4 text-teal-700" strokeWidth={1.85} /> : <PanelLeftClose className="w-4 h-4" strokeWidth={1.85} />}
                {folded ? '展开设置' : '收起设置'}
              </Button>
            </div>
          }
        />
      )}

      <div className={teacher ? 'studio-layout relative' : 'space-y-3'} data-folded={folded}>
        {!onlyTasks && (
          <Collapse open={!folded}>
            <Card className="no-print studio-settings">
              <SectionHeader
                title={teacher ? '01　试卷结构' : student ? '举一反三' : '今晚 20 分钟巩固练习'}
                action={
                  teacher ? (
                    <button
                      type="button"
                      onClick={() => fold(true)}
                      aria-label="收起出卷设置栏"
                      title="收起左侧出卷设置栏，专注预览试卷"
                      className="inline-flex items-center gap-1 h-7 px-2 rounded-md text-xs font-medium text-slate-500 hover:text-teal-900 hover:bg-teal-50 border border-transparent hover:border-teal-200 transition-colors shrink-0 select-none"
                    >
                      <PanelLeftClose className="w-4 h-4" strokeWidth={1.85} />
                      <span>收起</span>
                    </button>
                  ) : undefined
                }
              />
              {teacher && <BlueprintPicker {...model} />}
              <PracticeSettings {...model} />
              {teacher && (
                <dl className="grid grid-cols-3 border-t border-slate-100 pt-4 text-xs text-slate-500 gap-2">
                  {['题量', '卷面分值', '目标得分率'].map((t, i) => (
                    <div key={t}>
                      <dt>{t}</dt>
                      <dd className="font-semibold text-base tabular-nums text-slate-900 mt-1">
                        {[effectiveCount, total || '自动', mode === 'tiers' ? '分层' : target + '%'][i]}
                      </dd>
                    </div>
                  ))}
                </dl>
              )}
              {teacher && opened && (
                <div className="border-t border-slate-100 pt-4 space-y-2.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-slate-700">试卷健康度仪表</span>
                    <span className="text-[11px] text-emerald-700 font-semibold">实时更新</span>
                  </div>
                  {(() => {
                    const sumPts = opened.items.reduce((a, q) => a + (q.points || 0), 0)
                    const figs = opened.items.filter((q) => q.figure_svg).length
                    const avgRate =
                      opened.items.length > 0
                        ? opened.items.reduce((a, q) => {
                            const d =
                              q.difficulty_p ?? (q.tier === 'hard' ? 0.42 : q.tier === 'medium' ? 0.62 : 0.85)
                            return a + d
                          }, 0) / opened.items.length
                        : 0
                    const mods = new Map<string, number>()
                    for (const q of opened.items) {
                      const m = q.module || q.name || '综合'
                      mods.set(m, (mods.get(m) || 0) + (q.points || 0))
                    }
                    const totalPts = sumPts || 1
                    return (
                      <>
                        <div className="grid grid-cols-3 gap-2 text-center">
                          <div className="rounded-lg bg-slate-50 p-2">
                            <div className="text-[10px] text-slate-500">卷面总分</div>
                            <div className="text-sm font-bold tabular-nums text-slate-900">{sumPts}</div>
                          </div>
                          <div className="rounded-lg bg-slate-50 p-2">
                            <div className="text-[10px] text-slate-500">含配图题</div>
                            <div className="text-sm font-bold tabular-nums text-teal-700">{figs}</div>
                          </div>
                          <div className="rounded-lg bg-slate-50 p-2">
                            <div className="text-[10px] text-slate-500">预计得分率</div>
                            <div className="text-sm font-bold tabular-nums text-slate-900">
                              {Math.round(avgRate * 100)}%
                            </div>
                          </div>
                        </div>
                        <div className="space-y-1.5">
                          {Array.from(mods.entries())
                            .sort((a, b) => b[1] - a[1])
                            .slice(0, 4)
                            .map(([m, pts]) => (
                              <div key={m} className="space-y-0.5">
                                <div className="flex justify-between text-[11px] text-slate-600">
                                  <span className="truncate max-w-[190px]">{m}</span>
                                  <span className="tabular-nums">{Math.round((pts / totalPts) * 100)}%</span>
                                </div>
                                <Meter value={Math.round((pts / totalPts) * 100)} label={m + '分值占比'} />
                              </div>
                            ))}
                        </div>
                        {preflight && (
                          <div className="mt-2 rounded-lg border border-slate-200 bg-slate-50/80 p-2.5 space-y-1.5 text-[11px]">
                            <div className="flex items-center justify-between font-semibold text-slate-800">
                              <span className="inline-flex items-center gap-1">
                                <ShieldCheck className="w-3.5 h-3.5 text-teal-700" />
                                30天查重与组卷体检
                              </span>
                              <span
                                className={
                                  preflight.health_score >= 85
                                    ? 'text-emerald-700'
                                    : preflight.health_score >= 70
                                      ? 'text-sky-700'
                                      : 'text-rose-700'
                                }
                              >
                                {preflight.health_score} 分
                              </span>
                            </div>
                            <div className="flex flex-wrap gap-1.5 text-slate-600">
                              <span className="px-1.5 py-0.5 rounded bg-white border border-slate-200">
                                创新题 {preflight.innovation_count} 道
                              </span>
                              <span
                                className={`px-1.5 py-0.5 rounded border ${
                                  preflight.duplicate_count > 0
                                    ? 'bg-sky-50 border-sky-200 text-sky-800 font-medium'
                                    : 'bg-emerald-50 border-emerald-200 text-emerald-700'
                                }`}
                              >
                                {preflight.duplicate_count > 0
                                  ? `近30天撞题 ${preflight.duplicate_count} 道`
                                  : '近30天零撞题'}
                              </span>
                            </div>
                            {preflight.warnings.length > 0 && (
                              <ul className="space-y-0.5 text-sky-800">
                                {preflight.warnings.map((w, wi) => (
                                  <li key={wi}>• {w}</li>
                                ))}
                              </ul>
                            )}
                          </div>
                        )}
                      </>
                    )
                  })()}
                </div>
              )}
            </Card>
          </Collapse>
        )}
        <div ref={previewRef} tabIndex={-1} className="min-w-0 space-y-3 scroll-mt-16 outline-none">
          {model.draft && !opened && (
            <Card className="gap-2">
              <h2>直接出卷</h2>
              <p className="text-sm text-slate-600 leading-6">
                选择学段和题型，点击「生成试卷」即可预览。
                {!props.students.length && '在线派发需要有任教权限的在读学生。'}
              </p>
              {!props.students.length && props.onAddStudent && (
                <Button size="sm" onClick={props.onAddStudent}>去添加学生</Button>
              )}
            </Card>
          )}
          {teacher && opened && (
            <div className="flex flex-wrap items-center justify-between gap-2" role="status">
              <p className="text-sm text-slate-600">
                {opened.mode === 'draft' ? '已保存草稿 · ' : model.sentCount > 0 ? '已派发 ' + model.sentCount + ' 份 · ' : ''}
                {opened.mode === 'single' && opened.name && <strong>{opened.name} · </strong>}
                {opened.title} · {opened.items.length} 题 · {opened.total} 分 · 含图{' '}
                {opened.items.filter((q) => q.figure_svg).length} 题
              </p>
              {preflight && (
                <span
                  title={preflight.warnings.length ? preflight.warnings.join('；') : '近 30 天无重复题目，结构指标良好'}
                  className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold tabular-nums ${
                    preflight.duplicate_count > 0
                      ? 'bg-amber-50 text-amber-800 border-amber-200'
                      : preflight.health_score >= 85
                        ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                        : 'bg-sky-50 text-sky-800 border-sky-200'
                  }`}
                >
                  <ShieldCheck className="w-3.5 h-3.5 shrink-0" />
                  体检 {preflight.health_score} 分 ·{' '}
                  {preflight.duplicate_count > 0
                    ? `近30天撞题 ${preflight.duplicate_count} 道`
                    : '近30天零撞题'}
                </span>
              )}
            </div>
          )}
          {teacher && opened?.mode === 'draft' && (
            <DraftDispatch key={opened.id + '-' + opened.revision} paper={opened}
              students={model.students} classes={model.classes}
              disabled={model.busy || model.saveStatus.state !== 'saved'}
              onDelete={() => model.deleteDraft(opened)} />
          )}
          <StudentTaskCenter
            {...model}
            folded={folded}
            onToggleWidth={() => fold(!folded)}
            initialViewport={props.initialViewport}
            onViewportChange={props.onViewportChange}
            preflightOpen={preflightOpen}
            onPreflightOpenChange={setPreflightOpen}
            onStartPresentation={props.onStartPresentation}
          />
        </div>
      </div>
      {teacher && (
        <InnovationAndBankModal
          key={props.subject + ':' + stage}
          open={innModalOpen}
          onClose={() => setInnModalOpen(false)}
          subject={props.subject}
          stage={stage || 'senior'}
          catalog={catalog || []}
          canInsert={Boolean(opened && !opened.submission && (!opened.stage || opened.stage === stage) && (!opened.subject || opened.subject === props.subject))}
          onInsertItem={insertCustomItem}
        />
      )}
    </div>
  )
}
