import { ArrowDown, ArrowUp, Copy, Shuffle, Trash2 } from 'lucide-react'
import { hints, kinds, type Kind } from '../../components/Answers'
import { Button, Card, Hint, Input, Select, Textarea } from '../../components/ui'

import { blank } from './models'
import type { useEditor } from './useEditor'
export function QuestionEditor(model: ReturnType<typeof useEditor>) {
  const { subject, doc, index, busy, setConfirmDlg, nodes, q, update, patch, move, sample } = model

  return (
    <>
      <Card>
        <div className="flex flex-wrap items-center gap-2.5 justify-between">
          <h2>第 {index + 1} 题</h2>
          <div className="flex flex-wrap items-center gap-2.5">
            <Button variant="secondary" aria-label="上移" disabled={!index} onClick={() => move(-1)}>
              <ArrowUp size={16} />
            </Button>
            <Button
              variant="secondary"
              aria-label="下移"
              disabled={index === doc.items.length - 1}
              onClick={() => move(1)}
            >
              <ArrowDown size={16} />
            </Button>
            <Button
              variant="secondary"
              disabled={doc.items.length >= 20}
              onClick={() =>
                update([...doc.items.slice(0, index + 1), q, ...doc.items.slice(index + 1)], index + 1)
              }
            >
              <Copy size={15} />
              复制
            </Button>
            <Button
              variant="secondary"
              disabled={doc.items.length === 1}
              onClick={() => {
                const del = () =>
                  update(
                    doc.items.filter((_, j) => index !== j),
                    Math.max(0, index - 1),
                  )
                if (!q.stem) {
                  del()
                  return
                }
                setConfirmDlg({
                  danger: true,
                  title: '删除题目',
                  message: '确认删除第 ' + (index + 1) + ' 题？',
                  onConfirm: del,
                })
              }}
            >
              <Trash2 size={15} />
              删除
            </Button>
          </div>
        </div>
        <div className="grid grid-cols-[1fr_96px] gap-3">
          <label>
            题型
            <Select
              value={q.kind}
              onChange={(e) =>
                patch({
                  ...blank(q.node, e.target.value as Kind),
                  stem: q.stem,
                  solution: q.solution,
                  points: q.points,
                })
              }
            >
              {(Object.keys(kinds) as Kind[])
                .filter((k) => k !== 'reaction' || subject === 'chemistry')
                .map((k) => (
                  <option value={k} key={k}>
                    {kinds[k]}
                  </option>
                ))}
            </Select>
          </label>
          <label>
            分值
            <Input
              type="number"
              min={1}
              max={100}
              value={q.points || ''}
              onChange={(e) => patch({ points: Number(e.target.value) })}
            />
          </label>
        </div>
        <label>
          知识点
          <Select
            value={q.node || nodes[0]?.id || 0}
            onChange={(e) => patch({ node: Number(e.target.value) })}
          >
            {nodes.map((k) => (
              <option key={k.id} value={k.id}>
                {k.chapter} · {k.name}
              </option>
            ))}
          </Select>
        </label>
        <div className="flex flex-wrap items-center gap-2.5 justify-between">
          <Hint>题干支持 $...$ 数学公式</Hint>
          {['number', 'choice'].includes(q.kind) && (
            <Button
              variant="ghost"
              size="sm"
              className="flex flex-wrap items-center gap-2.5"
              disabled={busy || !nodes.length}
              onClick={sample}
            >
              <Shuffle size={15} />
              生成一道变式
            </Button>
          )}
        </div>
        <label>
          题干
          <Textarea
            rows={3}
            maxLength={2400}
            className="w-full mt-2"
            placeholder="输入题目，或粘贴原卷文字"
            value={q.stem}
            onChange={(e) => patch({ stem: e.target.value })}
          />
        </label>
        {q.kind === 'choice' && (
          <div className="grid sm:grid-cols-2 gap-3">
            {q.choices.map((v, i) => (
              <label key={i}>
                选项 {'ABCD'[i]}
                <Input
                  maxLength={400}
                  value={v}
                  onChange={(e) =>
                    patch({ choices: q.choices.map((s, j) => (i === j ? e.target.value : s)) })
                  }
                />
              </label>
            ))}
          </div>
        )}
        {q.kind === 'manual' && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-2.5 justify-between">
              <b>
                采分点 · 合计 {q.rubric.reduce((s, r) => s + r.points, 0)} / {q.points} 分
              </b>
              <Button
                variant="ghost"
                size="sm"
                disabled={q.rubric.length === 10}
                onClick={() => patch({ rubric: [...q.rubric, { name: '', points: 1 }] })}
              >
                添加步骤
              </Button>
            </div>
            {q.rubric.map((r, i) => (
              <div key={i} className="grid grid-cols-[1fr_68px_auto] gap-2">
                <Input
                  maxLength={120}
                  value={r.name}
                  aria-label="步骤名称"
                  onChange={(e) =>
                    patch({
                      rubric: q.rubric.map((s, j) => (i === j ? { ...s, name: e.target.value } : s)),
                    })
                  }
                />
                <Input
                  type="number"
                  aria-label="步骤分值"
                  min={1}
                  max={100}
                  value={r.points || ''}
                  onChange={(e) =>
                    patch({
                      rubric: q.rubric.map((s, j) =>
                        i === j ? { ...s, points: Number(e.target.value) } : s,
                      ),
                    })
                  }
                />
                <Button
                  variant="secondary"
                  disabled={q.rubric.length === 1}
                  aria-label="删除步骤"
                  onClick={() => patch({ rubric: q.rubric.filter((_, j) => j !== i) })}
                >
                  <Trash2 size={14} />
                </Button>
              </div>
            ))}
          </div>
        )}
        <div className="flex flex-wrap items-center gap-2.5">
          <label className="flex-1 min-w-0">
            {q.kind === 'manual' ? '参考答案（选填）' : '标准答案'}
            {q.kind === 'choice' ? (
              <Select value={q.key} onChange={(e) => patch({ key: e.target.value })}>
                <option value="">请选择</option>
                {Array.from('ABCD').map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </Select>
            ) : (
              <Input
                maxLength={240}
                value={q.key}
                placeholder={
                  q.kind === 'text'
                    ? '多个同义答案用 | 分隔'
                    : q.kind === 'manual'
                      ? '老师根据采分点评分'
                      : hints[q.kind]
                }
                onChange={(e) => patch({ key: e.target.value })}
              />
            )}
          </label>
          {q.kind === 'number' && (
            <label className="w-32">
              单位
              <Input
                value={q.unit}
                placeholder="如 m/s"
                maxLength={16}
                onChange={(e) => patch({ unit: e.target.value })}
              />
            </label>
          )}
        </div>
        <label>
          解题思路（选填）
          <Textarea
            rows={2}
            className="w-full mt-2"
            maxLength={2000}
            value={q.solution}
            onChange={(e) => patch({ solution: e.target.value })}
          />
        </label>
      </Card>
    </>
  )
}
