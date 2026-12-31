import { ArrowUpDown, RefreshCw, Sparkles, X } from 'lucide-react'
import { Button, Hint, Input, SegmentedControl, Select, Switch, TierBadge } from '../../components/ui'

import type { useStudio } from './useStudio'
import { WeakPointPicker } from './WeakPointPicker'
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
    bookFrom,
    setBookFrom,
    book,
    progress,
    availableBooks,
    node,
    pick,
    selectedNodeIds,
    addNodeId,
    removeNodeId,
    clearNodeIds,
    planData,
    planLoading,
    planError,
    planDirty,
    updatePlanSlotNode,
    sortPlanSlots,
    refreshPlan,
    paperFormat,
    total,
    points,
    useAiVariants,
    setUseAiVariants,
    useTeacherBank,
    setUseTeacherBank,
    useOpenBank,
    setUseOpenBank,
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
  const bookOptions = availableBooks.length
    ? availableBooks
    : [1, 2, 3, 4, 5, 6].map((b) => ({ book: b, title: b === 6 ? '本学段全部' : `第 ${b} 册` }))
  const maxBookVal = bookOptions[bookOptions.length - 1]?.book ?? 6
  const effectiveBook = Math.min(book, maxBookVal)
  const effectiveBookFrom = Math.min(bookFrom, effectiveBook)
  const slotKindLabel: Record<string, string> = { choice: '选择', blank: '填空', essay: '解答' }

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
              disabled={busy}
              onChange={(e) => select(+e.target.value)}
            >
              {students.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} · {s.grade_label} · {s.sid}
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
      {teacher && single && <WeakPointPicker model={model} />}
      {!model.weakPractice && <div className="grid gap-3 grid-cols-[minmax(0,1fr)]">
        {teacher ? (
          <>
            <div className="grid grid-cols-2 gap-2">
              <label className="min-w-0">
                起始册别（低年级起）
                <Select
                  aria-label="起始册别"
                  value={effectiveBookFrom}
                  onChange={(e) => setBookFrom(+e.target.value)}
                >
                  {bookOptions.map((b) => (
                    <option key={b.book} value={b.book}>
                      {b.title}
                    </option>
                  ))}
                </Select>
              </label>
              <label className="min-w-0">
                截止册别（高年级止）
                <Select
                  aria-label="截止册别"
                  value={effectiveBook}
                  onChange={(e) => progress(+e.target.value)}
                >
                  {bookOptions.map((b) => (
                    <option key={b.book} value={b.book}>
                      {b.title}
                    </option>
                  ))}
                </Select>
              </label>
            </div>
            <div className="space-y-2 min-w-0">
              <label className="min-w-0">
                指定知识点范围（可多选，按低→高年级递增）
                <Select
                  aria-label="添加指定知识点"
                  value=""
                  onChange={(e) => {
                    const val = +e.target.value
                    if (val) addNodeId(val)
                  }}
                >
                  <option value="">
                    {selectedNodeIds.length
                      ? `已限定 ${selectedNodeIds.length} 个知识点，点击继续添加…`
                      : draft
                        ? '全范围综合出题（可选加特定知识点）'
                        : '优先薄弱点（可选加特定知识点）'}
                  </option>
                  {catalog?.map((n) => (
                    <option key={n.id} value={n.id} disabled={selectedNodeIds.includes(n.id)}>
                      {n.book_title ? `[${n.book_title}] ` : ''}
                      {n.code} · {n.name}
                    </option>
                  ))}
                </Select>
              </label>
              {selectedNodeIds.length > 0 && (
                <div className="space-y-1.5 rounded-xl border border-slate-200/80 bg-slate-50/70 p-2.5">
                  <div className="flex items-center justify-between text-[11px] text-slate-600">
                    <span className="font-semibold text-slate-700">
                      已选知识点（{selectedNodeIds.length} 个 · 自动由低到高排布）
                    </span>
                    <button
                      type="button"
                      className="text-teal-700 hover:text-teal-900 font-medium"
                      onClick={clearNodeIds}
                    >
                      清空范围
                    </button>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {selectedNodeIds.map((nid) => {
                      const kp = catalog?.find((k) => k.id === nid)
                      if (!kp) return null
                      return (
                        <span
                          key={nid}
                          className="inline-flex items-center gap-1 rounded-full border border-teal-200 bg-white px-2.5 py-0.5 text-[11px] text-slate-700 shadow-2xs"
                        >
                          <span className="text-teal-700 font-medium">{kp.book_title || `第${kp.book}册`}</span>
                          <span>{kp.code}</span>
                          <span className="max-w-[110px] truncate">{kp.name}</span>
                          <button
                            type="button"
                            aria-label={`移除 ${kp.name}`}
                            className="ml-0.5 text-slate-400 hover:text-rose-600"
                            onClick={() => removeNodeId(nid)}
                          >
                            <X className="w-3 h-3" />
                          </button>
                        </span>
                      )
                    })}
                  </div>
                </div>
              )}
            </div>
          </>
        ) : (
          <>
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
          </>
        )}
      </div>}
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
              { value: 65, label: '中档巩固' },
              { value: 45, label: model.stage === 'junior' ? '中考拔高' : '高考拔高' },
              { value: 35, label: model.stage === 'junior' ? '压轴冲刺' : '高考压轴' },
            ]}
          />
          {teacher && (
            <label className="grid gap-2">
              <span className="flex items-center justify-between gap-2">
                <span>目标得分率 {target}%</span>
                <span className="text-[11px] font-medium text-teal-800">
                  {target <= 40
                    ? '全卷压轴/多步综合母题'
                    : target <= 50
                      ? '全卷拔高与中后段拉分题'
                      : target <= 68
                        ? '基础→中档→压轴梯度'
                        : '以基础与巩固题为主'}
                </span>
              </span>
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
          <div className="rounded-lg border border-teal-200/90 bg-teal-50/50 px-3 py-2 space-y-2">
            <label className="inline-flex w-full items-center gap-2 text-xs text-slate-800 cursor-pointer">
              <Switch
                aria-label="优先检索校本题库"
                checked={useTeacherBank}
                onChange={(e) => setUseTeacherBank(e.target.checked)}
                className="accent-teal-700"
              />
              <span>
                <strong>优先检索校本题库</strong> · 按考点优先抽用本空间已入库好题（近 30 天去重）
              </span>
            </label>
            <label className="inline-flex w-full items-center gap-2 text-xs text-slate-800 cursor-pointer">
              <Switch
                aria-label="联动检索 10.7 万本地题包"
                checked={useOpenBank}
                onChange={(e) => setUseOpenBank(e.target.checked)}
                className="accent-teal-700"
              />
              <span>
                <strong>联动检索 10.7 万本地题包</strong> · 按考点精确抽取带完整解析的精选客观/大题（自动避开近 30 天已做题并标「待核对」）
              </span>
            </label>
          </div>
          <label className="inline-flex w-full items-center gap-2 text-xs text-slate-700 bg-indigo-50/70 border border-indigo-200 rounded-lg px-3 py-2 cursor-pointer">
            <Switch
              checked={useAiVariants}
              onChange={(e) => setUseAiVariants(e.target.checked)}
              className="accent-indigo-700"
            />
            <Sparkles className="w-3.5 h-3.5 text-indigo-700 shrink-0" />
            <span>
              <strong>AI 智能变式</strong> · 每卷至多尝试 3 题，未通过验算时保留原题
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

      {teacher && (
        <div className="space-y-2.5 border-t border-slate-100 pt-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="studio-group !mt-0 !mb-0">04　出题前考点规划</h3>
              <p className="text-[11px] text-slate-500 mt-0.5">
                {mode === 'personal' && !planDirty && !selectedNodeIds.length
                  ? '整班「每人一卷」将按每位学生各自的薄弱知识点独立规划（不共用固定题位）'
                  : mode === 'personal'
                    ? '当前已切换为教师统一指定考点；点「重新规划」可恢复按各生薄弱点独立规划'
                    : '已按低年级→高年级与基础→压轴锁定每题考点，可直接微调后生成'}
              </p>
            </div>
            <div className="flex items-center gap-1.5">
              {planDirty && (
                <Button type="button" size="sm" variant="glass" onClick={sortPlanSlots}>
                  <ArrowUpDown className="w-3 h-3" />
                  按年级重排
                </Button>
              )}
              <Button
                type="button"
                size="sm"
                variant="glass"
                disabled={planLoading || busy}
                onClick={refreshPlan}
              >
                <RefreshCw className={`w-3 h-3 ${planLoading ? 'animate-spin' : ''}`} />
                重新规划
              </Button>
            </div>
          </div>

          {planError && (
            <p className="text-xs text-rose-700 bg-rose-50/70 border border-rose-200 rounded-lg px-2.5 py-1.5" role="alert">
              {planError}
            </p>
          )}
          {!!planData?.plan_warnings?.length && (
            <div className="text-xs text-amber-800 bg-amber-50/80 border border-amber-200 rounded-lg px-2.5 py-1.5 space-y-0.5" role="status">
              {planData.plan_warnings.map((w, wi) => (
                <p key={wi}>{w}</p>
              ))}
            </div>
          )}

          {mode === 'personal' && !planDirty && !selectedNodeIds.length && planData?.student_plans?.length ? (
            <div
              className="max-h-64 overflow-y-auto space-y-1.5 pr-0.5"
              aria-label="每人一卷各生考点覆盖摘要"
            >
              {planData.student_plans.map((sp) => (
                <div
                  key={sp.student_id}
                  className="rounded-xl border border-teal-200/80 bg-teal-50/40 px-2.5 py-2 space-y-1 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-900">{sp.student_name}</span>
                    <span
                      className={`text-[11px] px-2 py-0.5 rounded-full font-medium ${
                        sp.personalized
                          ? 'bg-teal-100 text-teal-900'
                          : 'bg-slate-100 text-slate-600'
                      }`}
                    >
                      {sp.personalized ? `薄弱点精准规划（${sp.weak_count} 项）` : sp.consolidation_count ? '近期连对 · 按教材范围综合出题' : '暂无薄弱记录 · 范围综合'}
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-1">
                    {sp.nodes.map((nd) => (
                      <span
                        key={nd.node_id}
                        className="inline-flex items-center gap-1 rounded-full bg-white border border-slate-200/90 px-2 py-0.5 text-[11px] text-slate-700"
                      >
                        <span className="font-mono text-teal-700">{nd.code}</span>
                        <span className="max-w-[100px] truncate">{nd.name}</span>
                        <span className="text-slate-400">×{nd.count}</span>
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          ) : planData?.slots?.length ? (
            <div
              className="max-h-64 overflow-y-auto space-y-1.5 pr-0.5"
              aria-label="出题前逐题考点细目"
            >
              {planData.slots.map((sl, idx) => (
                <div
                  key={`${idx}-${sl.slot_kind}`}
                  className="rounded-xl border border-slate-200/90 bg-slate-50/60 px-2.5 py-2 space-y-1.5"
                >
                  <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                    <span className="font-mono font-bold text-slate-800">第 {idx + 1} 题</span>
                    <span className="rounded-full bg-white border border-slate-200 px-1.5 py-0.2 text-slate-600">
                      {sl.question_kind === 'experiment'
                        ? '实验'
                        : sl.question_kind === 'multi_choice'
                          ? '多选'
                          : sl.section
                            ? sl.section.replace(/^[一二三四]、/, '')
                            : slotKindLabel[sl.slot_kind] || sl.slot_kind}
                    </span>
                    <span className="rounded-full bg-teal-50 border border-teal-200/80 px-2 py-0.2 text-teal-800 font-medium">
                      {sl.book_title}
                    </span>
                    <TierBadge tier={sl.tier} />
                    {sl.is_innovation && (
                      <span className="rounded-full bg-indigo-50 border border-indigo-200 px-1.5 py-0.2 text-indigo-700 font-medium">
                        创新
                      </span>
                    )}
                    {sl.locked && (
                      <span className="rounded-full bg-amber-50 border border-amber-200 px-1.5 py-0.2 text-amber-800 font-medium">
                        已锁定
                      </span>
                    )}
                    <span className="ml-auto tabular-nums text-slate-500">
                      p={sl.band}% · {sl.points}分
                    </span>
                  </div>
                  <Select
                    aria-label={`第 ${idx + 1} 题锁定知识点`}
                    className="pr-8 text-xs"
                    value={sl.node_id}
                    disabled={busy}
                    onChange={(e) => updatePlanSlotNode(idx, +e.target.value)}
                  >
                    {(catalog || []).filter((k) => !selectedNodeIds.length || selectedNodeIds.includes(k.id)).map((k) => (
                      <option key={k.id} value={k.id}>
                        [{k.book_title || `第${k.book}册`}] {k.code} · {k.name}
                      </option>
                    ))}
                  </Select>
                </div>
              ))}
            </div>
          ) : planLoading ? (
            <p className="text-xs text-slate-500 py-2">正在规划逐题考点与难度递进曲线…</p>
          ) : null}
        </div>
      )}

<div className={teacher?'studio-submit ui-glass-bar':'grid'}>
      {teacher && single && model.recipient && (
        <p className="text-center text-xs text-slate-700">
          派发给 <strong>{model.recipient.name}</strong> · {model.recipient.sid}
          {model.weakPractice && ` · 限定 ${selectedNodeIds.length} 个薄弱点`}
        </p>
      )}
      {model.createError && (
        <div className="space-y-2 rounded-xl border border-rose-200 bg-rose-50/80 p-2.5 text-xs text-rose-800" role="alert">
          <p>{model.createError}</p>
          {teacher && !draft && model.createError.includes('未经教师核对') && (
            <div className="flex flex-wrap gap-2">
              <Button
                variant="secondary"
                size="sm"
                type="button"
                disabled={busy}
                onClick={() => model.modeSet('draft')}
              >
                切到「生成草稿」先核准
              </Button>
              <Button
                variant="glass"
                size="sm"
                type="button"
                disabled={busy}
                onClick={() => void create({ allowUnreviewedDispatch: true })}
              >
                已知风险，带着待复核标记派发
              </Button>
            </div>
          )}
        </div>
      )}
      <Button
        variant="primary"
        disabled={
          busy ||
          !model.canCreate ||
          !catalog?.length ||
          Boolean(!teacher && node && !selected) ||
          (teacher && paperFormat === 'exam_mix' && !model.blueprint) ||
          effectiveCount < 1 ||
          effectiveCount > 30
        }
        loading={busy}
        onClick={() => void create()}
      >
        {busy ? '处理中…' : student ? '生成 3 道自测题'
          : model.weakPractice ? `生成并派发专项练习（${effectiveCount} 题）`
          : `${draft ? '生成试卷' : '重新生成并派发'}（共 ${effectiveCount} 题）`}
      </Button>
      {catalog && !catalog.length && <Hint>当前进度暂无模板</Hint>}
      {!teacher && node > 0 && catalog && !selected && <Hint>该知识点不在当前教材范围内，请重新选择练习内容。</Hint>}
      {teacher && paperFormat === 'exam_mix' && model.blueprints?.length === 0 && (
        <Hint>当前学科没有适用的蓝图，请选择自定义题型配比。</Hint>
      )}
</div>
    </>
  )
}
