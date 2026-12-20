import './PaperOutline.css'
import { Plus, Send } from 'lucide-react'
import { kinds } from '../../components/Answers'
import { Button, Card, Hint, Input, Pressable, Select } from '../../components/ui'

import { blank } from './models'
import type { useEditor } from './useEditor'
export function PaperOutline(model: ReturnType<typeof useEditor>) {
  const {
    doc,
    modified,
    index,
    select,
    busy,
    due,
    setDue,
    pick,
    preview,
    view,
    q,
    sum,
    choices,
    target,
    update,
    dispatch,
  } = model

  return (
    <>
      <Card>
        <div className="flex flex-wrap items-center gap-2.5 justify-between">
          <h2>题目清单</h2>
          <Hint>
            {doc.items.length} 题 · {sum} 分
          </Hint>
        </div>
        <div className="space-y-1 max-h-96 overflow-y-auto">
          {doc.items.map((it, i) => (
            <Pressable
              key={i}
              className="outline-row"
              aria-pressed={!preview && i === index}
              onClick={() => {
                select(i)
                view(false)
              }}
            >
              <span>{String(i + 1).padStart(2, '0')}</span>
              <span className="min-w-0">
                <b>{kinds[it.kind]}</b>
                <span className="block truncate text-xs text-slate-500">{it.stem || '待填写题干'}</span>
              </span>
              <Hint>{it.points} 分</Hint>
            </Pressable>
          ))}
        </div>
        <Button
          variant="secondary"
          disabled={doc.items.length >= 20 || busy}
          onClick={() => {
            update([...doc.items, blank(q.node)], doc.items.length)
            view(false)
          }}
        >
          <Plus size={15} />
          添加题目
        </Button>
        <Button variant="ghost" size="sm" onClick={() => view(!preview)}>
          {preview ? '返回编辑' : '预览学生卷'}
        </Button>
        <div
          className={
            doc.id && !modified
              ? 'border-t border-slate-100 pt-4 grid gap-3'
              : 'border-t border-slate-100 pt-4 hidden lg:grid gap-3'
          }
        >
          <h3>派发作业</h3>
          <label>
            接收对象
            <Select value={target?.id || ''} onChange={(e) => pick(e.target.value)}>
              {!choices.length && <option>当前学段暂无学生</option>}
              {choices.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                  {c.count > 1 ? ' · ' + c.count + ' 人' : ''}
                </option>
              ))}
            </Select>
          </label>
          <label>
            截止日期（选填）
            <Input type="date" value={due} onChange={(e) => setDue(e.target.value)} />
          </label>
          <Button variant="primary" disabled={busy || modified || !doc.id || !target} onClick={dispatch}>
            <Send size={16} />
            派发已保存版本
          </Button>
          <Hint>派发后，修改模板不会影响学生手中的试卷。</Hint>
        </div>
      </Card>
    </>
  )
}
