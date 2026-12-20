import { useState } from 'react'
import { Search, X } from 'lucide-react'
import { Collapse, Button, Input, Pressable } from '../../components/ui'
import type { KnowledgeNode } from '../../types'

export function KnowledgePicker({
  nodes,
  selected,
  toggle,
}: {
  nodes: KnowledgeNode[]
  selected: number[]
  toggle: (id: number) => void
}) {
  const [open, setOpen] = useState(false)
  const [term, search] = useState('')
  const groups = new Map<string, KnowledgeNode[]>()
  const query = term.trim().toLowerCase()
  for (const node of nodes) {
    if (query && ![node.code, node.module, node.chapter, node.name].join(' ').toLowerCase().includes(query))
      continue
    const title = node.module || node.chapter || '其他'
    if (!groups.has(title)) groups.set(title, [])
    groups.get(title)!.push(node)
  }
  return (
    <section className="grid min-w-0 gap-2">
      <div className="flex flex-wrap gap-2 justify-between items-center">
        <span className="text-xs text-slate-600">挂载课标知识点 · 已选 {selected.length}</span>
        <Button type="button" size="sm" variant="glass" aria-expanded={open} onClick={() => setOpen(!open)}>
          <Search size={14} />
          {open ? '收起选择器' : '搜索知识点'}
        </Button>
      </div>
      <div className="flex flex-wrap gap-1.5">
        {nodes
          .filter((n) => selected.includes(n.id))
          .map((n) => (
            <Pressable
              type="button"
              className="inline-flex items-center gap-1 rounded-lg bg-teal-50 text-xs text-teal-900 px-2 py-1.5"
              key={n.id}
              aria-label={'移除知识点 ' + n.name}
              onClick={() => toggle(n.id)}
            >
              {n.name}
              <X size={13} className="shrink-0" />
            </Pressable>
          ))}
      </div>
      <Collapse open={open}>
        <div className="grid gap-3 bg-slate-50 p-3 rounded-xl min-w-0">
          <Input
            type="search"
            aria-label="筛选可挂载知识点"
            placeholder="输入名称、章节或编号"
            value={term}
            onChange={(e) => search(e.target.value)}
          />
          {!groups.size && (
            <p role="status" className="text-xs text-slate-600">
              {nodes.length ? '没有匹配的知识点，试试更短的关键词。' : '当前学科暂无可选知识点。'}
            </p>
          )}
          <div className="grid gap-3 max-h-72 overflow-y-auto px-1">
            {Array.from(groups, ([title, items]) => (
              <fieldset key={title} className="min-w-0">
                <legend className="mb-2 text-xs font-bold text-slate-600">{title}</legend>
                <div className="flex flex-wrap gap-1.5">
                  {items.map((n) => (
                    <Button
                      type="button"
                      size="sm"
                      key={n.id}
                      aria-pressed={selected.includes(n.id)}
                      variant={selected.includes(n.id) ? 'primary' : 'secondary'}
                      onClick={() => toggle(n.id)}
                    >
                      {n.name}
                    </Button>
                  ))}
                </div>
              </fieldset>
            ))}
          </div>
        </div>
      </Collapse>
    </section>
  )
}
