import { useState } from 'react'
import { Button, Input, Modal, Select, Textarea } from '../../components/ui'
import { api } from '../../lib/api'
import type { KP, PaperItem } from './models'

export interface BankItem {
  can_manage: boolean
  id: number
  title: string
  stem: string
  node_id: number | null
  node_code: string
  node_name: string
  points: number
  kind: string
  question_kind: string
  choices: string[]
  key: string
  solution: string
  rubric: { name: string; points: number }[]
  sub_questions: PaperItem['sub_questions']
  figure_svg?: string | null
  figure_caption?: string | null
  is_innovation: boolean
  innovation_type?: string | null
  innovation_label?: string | null
  context_carrier?: string | null
  scaffolding_hints?: string[]
  shared_in_tenant?: boolean
}

export function BankEditor({ item, catalog, close, saved }: {
  item: BankItem
  catalog: KP[]
  close: () => void
  saved: () => void
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [draft, setDraft] = useState({
    title: item.title,
    stem: item.stem,
    points: item.points,
    node_id: item.node_id || 0,
    key: item.key,
    solution: item.solution,
    shared_in_tenant: item.shared_in_tenant ?? true,
  })
  async function save() {
    const pts = Number(draft.points)
    if (!draft.title.trim() || !draft.stem.trim() || !draft.node_id) {
      setError('请填写标题、题干并指定考点')
      return
    }
    if (!Number.isInteger(pts) || pts < 1 || pts > 100) {
      setError('分值应为 1 到 100 的整数')
      return
    }
    setBusy(true)
    try {
      await api.updatePrivateBankItem(item.id, {
        ...draft,
        title: draft.title.trim(),
        stem: draft.stem.trim(),
        points: pts,
      })
      saved()
      close()
    } catch (e) {
      setError(e instanceof Error ? e.message : '保存失败')
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal open title="编辑校本题目" subtitle="修改仅用于以后组卷。已生成的试卷保持原样。" onClose={close}>
      <form className="grid gap-4 text-sm" onSubmit={(e) => { e.preventDefault(); void save() }}>
        <label>标题
          <Input className="mt-1 w-full" required maxLength={200} value={draft.title}
            onChange={e => setDraft({ ...draft, title: e.target.value })} />
        </label>
        <div className="grid sm:grid-cols-3 gap-3">
          <label className="sm:col-span-2">考点
            <Select className="mt-1 w-full" value={draft.node_id} onChange={e => setDraft({ ...draft, node_id: +e.target.value })}>
              <option value={0}>请选择考点</option>
              {catalog.map(c => <option value={c.id} key={c.id}>{c.code} · {c.name}</option>)}
            </Select>
          </label>
          <label>分值
            <Input className="mt-1 w-full" type="number" min={1} max={100} required value={draft.points}
              onChange={e => setDraft({ ...draft, points: +e.target.value })} />
          </label>
        </div>
        <label>题干
          <Textarea className="mt-1 w-full" rows={4} required maxLength={4000} value={draft.stem}
            onChange={e => setDraft({ ...draft, stem: e.target.value })} />
        </label>
        <label>参考答案
          <Textarea className="mt-1 w-full" rows={2} maxLength={500} value={draft.key}
            onChange={e => setDraft({ ...draft, key: e.target.value })} />
        </label>
        <label>解析
          <Textarea className="mt-1 w-full" rows={5} maxLength={4000} value={draft.solution}
            onChange={e => setDraft({ ...draft, solution: e.target.value })} />
        </label>
        <label className="inline-flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
          <Input type="checkbox" checked={draft.shared_in_tenant}
            onChange={e => setDraft({ ...draft, shared_in_tenant: e.target.checked })} />
          在本教学空间内对同科老师共享此题
        </label>
        {error && <p role="alert" className="text-rose-700">{error}</p>}
        <div className="flex justify-end gap-2">
          <Button type="button" disabled={busy} onClick={close}>取消</Button>
          <Button type="submit" variant="primary" loading={busy}>保存修改</Button>
        </div>
      </form>
    </Modal>
  )
}
