import { Sparkles } from 'lucide-react'
import { Button, Hint, Input, SegmentedControl, Select, Switch } from '../../components/ui'

import type { useStudio } from './useStudio'
export function PracticeSettings(model: ReturnType<typeof useStudio>) {
  const {
    teacher,
    draft,
    student,
    students,
    classes,
    mode,
    modeSet,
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
    total,
    points,
    useAiVariants,
    setUseAiVariants,
    includeInnovation,
    setIncludeInnovation,
    innovationRatio,
    setInnovationRatio,
    busy,
    single,
    catalog,
    selected,
    effectiveCount,
    create,
  } = model

  return (
    <>
{teacher&&<h3 className="studio-group">02　对象与范围</h3>}
      {teacher && (
        <div className="grid grid-cols-2 gap-2">
          <Select
            aria-label="出卷模式"
            value={mode}
            disabled={busy}
            onChange={(e) => {
              modeSet(e.target.value)
              pick(0)
            }}
          >
            <option value="draft">仅出卷</option>
            <option value="single" disabled={!students.length}>单人靶向</option>
            <option value="class" disabled={!students.length || !classes.length}>整班同卷</option>
            <option value="tiers" disabled={!students.length || !classes.length}>分层练习</option>
            <option value="personal" disabled={!students.length || !classes.length}>每人一卷</option>
          </Select>
          {draft ? (
            <Select aria-label="出卷学段" value={model.stage} disabled={busy}
              onChange={(e) => {
                model.setDraftStage(e.target.value === 'junior' ? 'junior' : 'senior')
                pick(0)
              }}>
              <option value="junior">初中</option>
              <option value="senior">高中</option>
            </Select>
          ) : single ? (
            <Select
              aria-label="学生"
              value={id}
              onChange={(e) => {
                select(+e.target.value)
                pick(0)
              }}
            >
              {students.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} · {s.grade_label}
                </option>
              ))}
            </Select>
          ) : (
            <Select
              aria-label="班级"
              value={cid}
              onChange={(e) => {
                setClass(+e.target.value)
                pick(0)
              }}
            >
              {classes.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </Select>
          )}
          {paperFormat !== 'exam_mix' && paperFormat !== 'custom_mix' && (
            <Select aria-label="题量" value={count} onChange={(e) => size(+e.target.value)}>
              {Array.from(new Set([3, 5, 8, 10, 12, 15, 20, count]))
                .sort((a, b) => a - b)
                .map((n) => (
                  <option key={n} value={n}>
                    共 {n} 题
                  </option>
                ))}
            </Select>
          )}
          <Select
            className={paperFormat === 'exam_mix' || paperFormat === 'custom_mix' ? 'col-span-2' : ''}
            aria-label="总分"
            value={total}
            onChange={(e) => points(+e.target.value)}
          >
            <option value="0">自动配分（选填5分/大题12分）</option>
            <option value="50">50 分随堂测</option>
            <option value="70">70 分制（中考理化）</option>
            <option value="100">100 分制（新高考理化生）</option>
            <option value="120">120 分制（中考数学）</option>
            <option value="150">150 分制（新高考数学）</option>
          </Select>
        </div>
      )}{' '}
      <div className="grid gap-3 grid-cols-[minmax(0,1fr)]">
        <label>
          教材进度
          <Select
            value={book}
            onChange={(e) => {
              progress(+e.target.value)
              pick(0)
            }}
          >
            {[1, 2, 3, 4, 5, 6].map((b) => (
              <option key={b} value={b}>
                {b === 6 ? '本学段全部' : '前 ' + b + ' 册'}
              </option>
            ))}
          </Select>
        </label>
        <label className="min-w-0">
          练习内容
          <Select value={node} onChange={(e) => pick(+e.target.value)}>
            <option value="0">{draft ? '按教材范围综合出题' : '优先练习薄弱点'}</option>
            {catalog?.map((n) => (
              <option key={n.id} value={n.id}>
                {n.chapter} · {n.name}
              </option>
            ))}
          </Select>
        </label>
      </div>
      {selected && <p className="rounded-lg bg-slate-50 text-sm text-slate-700 p-3.5">{selected.rule}</p>}
{teacher&&<h3 className="studio-group">03　难度与变式</h3>}
      {mode === 'tiers' ? (
        <Hint>按个人掌握度选择基础、巩固或拔高题。</Hint>
      ) : (
        <>
          <SegmentedControl
            label="难度"
            value={target}
            change={setTarget}
            options={[
              { value: 80, label: '基础过关' },
              { value: 65, label: '同类巩固' },
              { value: 45, label: '拔高挑战' },
            ]}
          />
          {teacher && (
            <label className="grid gap-2">
              目标得分率 {target}%
              <Input
                type="range"
                value={target}
                min="35"
                max="90"
                step="5"
                onChange={(e) => setTarget(+e.target.value)}
              />
            </label>
          )}
        </>
      )}
      {teacher && (
        <div className="space-y-2">
          <label className="inline-flex w-full items-center gap-2 text-xs text-slate-700 bg-indigo-50/70 border border-indigo-200 rounded-lg px-3 py-2 cursor-pointer">
            <Switch
              checked={useAiVariants}
              onChange={(e) => setUseAiVariants(e.target.checked)}
              className="accent-indigo-700"
            />
            <Sparkles className="w-3.5 h-3.5 text-indigo-700 shrink-0" />
            <span>
              <strong>AI 情境变式</strong> · 验算失败时使用本地题库
            </span>
          </label>
          <div className="rounded-lg border border-indigo-200 bg-indigo-50/60 px-3 py-2 space-y-2">
            <label className="inline-flex w-full items-center gap-2 text-xs text-slate-800 cursor-pointer">
              <Switch
                checked={includeInnovation}
                onChange={(e) => setIncludeInnovation(e.target.checked)}
                className="accent-indigo-600"
              />
              <span className="font-semibold text-indigo-900">融入中高考创新题</span>
              <span className="ml-auto text-[11px] text-indigo-800 font-medium">
                {includeInnovation ? `占比 ${innovationRatio}%` : '已关闭'}
              </span>
            </label>
            {includeInnovation && (
              <div className="space-y-1">
                <div className="flex justify-between text-[11px] text-slate-600">
                  <span>新定义 / 科技情境 / 开放探究 / 跨学科</span>
                  <span className="tabular-nums font-semibold text-indigo-900">{innovationRatio}%</span>
                </div>
                <Input
                  type="range"
                  aria-label="创新题占比"
                  min="10"
                  max="40"
                  step="5"
                  value={innovationRatio}
                  onChange={(e) => setInnovationRatio(+e.target.value)}
                />
              </div>
            )}
          </div>
        </div>
      )}

<div className={teacher?'studio-submit ui-glass-bar':'grid'}>
      {model.createError && <p className="text-sm text-rose-700" role="alert">{model.createError}</p>}
      <Button
        variant="primary"
        disabled={
          busy ||
          !catalog?.length ||
          Boolean(node && !selected) ||
          (teacher && paperFormat === 'exam_mix' && !model.blueprint) ||
          effectiveCount < 1 ||
          effectiveCount > 30
        }
        loading={busy}
        onClick={create}
      >
        {busy ? '处理中…' : student ? '生成 3 道自测题' : `${draft ? '生成试卷' : '生成并派发'}（共 ${effectiveCount} 题）`}
      </Button>
      {catalog && !catalog.length && <Hint>当前进度暂无模板</Hint>}
      {node > 0 && catalog && !selected && <Hint>该知识点不在当前教材范围内，请重新选择练习内容。</Hint>}
      {teacher && paperFormat === 'exam_mix' && model.blueprints?.length === 0 && (
        <Hint>当前学科没有适用的蓝图，请选择自定义题型配比。</Hint>
      )}
</div>
    </>
  )
}
