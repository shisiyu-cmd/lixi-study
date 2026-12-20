import { useState } from 'react'
import { Collapse, Button, Input, Select, Hint, Skeleton } from '../../components/ui'
import type { useStudio } from './useStudio'
import type { ExamBlueprint, PaperFormat } from './models'

export function BlueprintPicker(model: ReturnType<typeof useStudio>) {
  const [expanded, expand] = useState(false)
  const {
    size,
    setTarget,
    pick,
    paperFormat,
    setPaperFormat,
    choiceCount,
    setChoiceCount,
    blankCount,
    setBlankCount,
    essayCount,
    setEssayCount,
    points,
    blueprint,
    setBlueprint,
    blueprints,
    mixTotal,
  } = model
  const bp = blueprints?.find((b) => b.id === blueprint)
  function preset(b: ExamBlueprint) {
    setBlueprint(b.id)
    size(b.count)
    setTarget(b.target_p)
    points(b.total_score)
    pick(0)
    setPaperFormat(b.paper_format === 'all_choice' ? 'all_choice' : 'exam_mix')
    setChoiceCount(b.choice_count ?? 6)
    setBlankCount(b.blank_count ?? 3)
    setEssayCount(b.essay_count ?? 3)
  }
  function format(value: PaperFormat) {
    setPaperFormat(value)
    setBlueprint('')
    if (value === 'exam_mix') {
      const first = blueprints?.find((b) => b.paper_format === 'exam_mix')
      if (first) preset(first)
    }
  }
  const counts = [
    ['选择', choiceCount, setChoiceCount, 20],
    ['填空', blankCount, setBlankCount, 20],
    ['解答', essayCount, setEssayCount, 12],
  ] as const
  return (
    <>
      <label>
        试卷结构
        <Select value={paperFormat} onChange={(e) => format(e.target.value as PaperFormat)}>
          <option value="exam_mix">中高考蓝图</option>
          <option value="custom_mix">自定义题型配比</option>
          <option value="all_choice">全选择题 · 含 OMR 答题卡</option>
          <option value="all_blank">全填空题</option>
          <option value="all_essay">全解答题 · 含采分点</option>
        </Select>
      </label>
      {(paperFormat === 'exam_mix' || bp) &&
        (model.blueprintError ? (
          <p role="alert">{model.blueprintError}</p>
        ) : blueprints ? (
          <div className="space-y-2">
            <label>
              蓝图预设
              <Select
                value={blueprint}
                onChange={(e) => {
                  const b = blueprints.find((v) => v.id === e.target.value)
                  if (b) preset(b)
                }}
              >
                <option disabled value="">
                  选择预设
                </option>
                {blueprints.map((b) => (
                  <option value={b.id} key={b.id}>
                    {b.name.replace(/^\d{4}(?:\/\d{4})?\s*/, '')}
                  </option>
                ))}
              </Select>
            </label>
            {bp && (
              <div className="border-l-2 border-teal-600 pl-3 text-xs leading-5 text-slate-600">
                <strong className="text-slate-800">{bp.name}</strong>
                <p>
                  {bp.duration_min ? bp.duration_min + ' 分钟 · ' : ''}
                  {bp.count} 题 · {bp.total_score} 分
                </p>

                <Button
                  type="button"
                  className="mt-2"
                  variant="glass"
                  size="sm"
                  aria-expanded={expanded}
                  onClick={() => expand(!expanded)}
                >
                  {expanded ? '收起蓝图与模块配比' : '查看蓝图与模块配比'}
                </Button>
                <Collapse open={expanded}>
                  {bp.desc}
                  <div className="mt-2 grid gap-2">
                    {Object.entries(bp.module_weights || {}).map(([name, weight]) => (
                      <div key={name}>
                        <div className="flex justify-between">
                          <span>{name}</span>
                          <b>{Math.round(weight * 100)}%</b>
                        </div>
                        <div className="bg-slate-100 h-1 rounded">
                          <div className="bg-teal-600 h-full rounded" style={{ width: weight * 100 + '%' }} />
                        </div>
                      </div>
                    ))}
                  </div>
                </Collapse>
              </div>
            )}
          </div>
        ) : (
          <Skeleton />
        ))}
      {['custom_mix', 'exam_mix'].includes(paperFormat) && (
        <div>
          <div className="grid grid-cols-3 gap-2">
            {counts.map(([label, count, set, max]) => (
              <label key={label}>
                {label}
                <Input
                  type="number"
                  value={count}
                  min={0}
                  max={max}
                  onChange={(e) => {
                    format('custom_mix')
                    set(Math.min(max, Math.max(0, Math.trunc(+e.target.value))))
                  }}
                />
              </label>
            ))}
          </div>
          {(mixTotal < 1 || mixTotal > 30) && <Hint>总题量须在 1 至 30 道之间。</Hint>}
        </div>
      )}
    </>
  )
}
