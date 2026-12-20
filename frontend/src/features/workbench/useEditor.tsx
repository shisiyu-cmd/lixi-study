import { useEffect, useRef, useState } from 'react'
import { type ConfirmState, useToast } from '../../components/ui'
import { notifyDirtyChange, registerDirtySource } from '../../desktop/leaveGuard'
import { action, api, request } from '../../lib/api'
import { type StageType } from '../../types'

import type { KP } from '../exam-studio/models'
import { useData } from '../shared/useData'
import { blank, type Item, type Master, type Props } from './models'
export function useEditor({
  subject,
  stage,
  students,
  classes,
  published,
  dirty,
}: Props & { stage: StageType }) {
  const note = useToast()
  const path = '?stage=' + stage + '&subject=' + subject
  const bank = useData<KP[]>('/catalog' + path)
  const [rev, bump] = useState(0)
  const saved = useData<Master[]>('/templates' + path, rev)
  const [doc, load] = useState<Master>({ stage, subject, version: 0, title: '', items: [blank(0)] })
  const [index, select] = useState(0),
    [busy, wait] = useState(false),
    [modified, modify] = useState(false)
  const [due, setDue] = useState(''),
    [recipient, pick] = useState(''),
    [preview, view] = useState(false),
    [confirmDlg, setConfirmDlg] = useState<ConfirmState>(null)
  const [checkpointNotice, setCheckpointNotice] = useState('')
  const modifiedRef = useRef(false)
  const busyRef = useRef(false)
  const docRef = useRef(doc)
  const lastCheckpointAt = useRef(0)
  modifiedRef.current = modified
  busyRef.current = busy
  docRef.current = doc
  const checkpointKey = `${stage}-${subject}-${doc.id || 'new'}`
  const nodes = bank.data || []
  const q = doc.items[index],
    sum = doc.items.reduce((n, it) => n + it.points, 0)
  const members = students.filter(
    (s) => s.subjects.includes(subject) && s.stage === stage && s.status === 'active',
  )
  const choices = [
    ...members.map((s) => ({ id: 'student-' + s.id, name: s.name + ' · ' + s.sid, count: 1 })),
    ...classes
      .filter((c) => c.stage === stage)
      .map((c) => ({
        id: 'classroom-' + c.id,
        name: '全班 · ' + c.name,
        count: members.filter((s) => s.classroom_id === c.id).length,
      }))
      .filter((c) => c.count),
  ]
  const target = choices.find((c) => c.id === recipient) || choices[0]
  useEffect(() => {
    if (!modified) return
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault()
      e.returnValue = true
    }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [modified])
  useEffect(() => {
    dirty(false)
  }, [])
  useEffect(() => {
    notifyDirtyChange()
  }, [modified, busy])
  // Auto-checkpoint unsubmitted template edits (2s debounce / 15s max) — never publishes a formal version.
  useEffect(() => {
    if (!modified) return
    const now = Date.now()
    const delay = now - lastCheckpointAt.current > 15000 ? 400 : 2000
    const timer = window.setTimeout(() => {
      lastCheckpointAt.current = Date.now()
      void api
        .saveCheckpoint('template_draft', checkpointKey, {
          subject,
          stage,
          title: docRef.current.title || '未命名工坊模板',
          base_revision: docRef.current.version || 0,
          payload: { doc: docRef.current },
        })
        .then(() => {
          setCheckpointNotice('已自动暂存草稿 ' + new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' }))
        })
        .catch(() => {
          setCheckpointNotice('自动暂存失败，请手动保存模板版本')
        })
    }, delay)
    return () => window.clearTimeout(timer)
  }, [modified, doc, checkpointKey, subject, stage])
  useEffect(() => {
    return registerDirtySource({
      id: 'template-builder',
      label: `试卷工坊《${doc.title || '未命名模板'}》`,
      isDirty: () => modifiedRef.current,
      isBusy: () => busyRef.current,
      save: async () => {
        const currentDoc = docRef.current
        if (!currentDoc.title.trim()) return false
        const items = currentDoc.items.map((it) => ({ ...it, node: it.node || nodes[0]?.id }))
        if (items.some((it) => !it.stem.trim() || (it.kind !== 'manual' && !it.key.trim()))) return false
        try {
          const { id, ...body } = currentDoc
          body.items = items
          const m = await action<Master>('/templates' + (id ? '?template_id=' + id : ''), body)
          replace(m)
          bump((r) => r + 1)
          void api.deleteCheckpoint('template_draft', checkpointKey).catch(() => {})
          return true
        } catch {
          return false
        }
      },
      discard: () => {
        modify(false)
        dirty(false)
        void api.deleteCheckpoint('template_draft', checkpointKey).catch(() => {})
      },
    })
  }, [doc.title, nodes, checkpointKey])
  function replace(next: Master, changed = false, i = 0) {
    load(next)
    modify(changed)
    dirty(changed)
    select(i)
    if (!changed) view(false)
  }
  function update(items: Item[], i = index) {
    replace({ ...doc, items }, true, i)
  }
  function patch(p: Partial<Item>) {
    update(doc.items.map((it, j) => (j === index ? { ...it, ...p } : it)))
  }
  function move(delta: number) {
    const list = [...doc.items]
    list.splice(index, 1)
    list.splice(index + delta, 0, q)
    update(list, index + delta)
  }
  async function run(job: () => Promise<void>) {
    wait(true)
    try {
      await job()
    } catch (e) {
      note((e as Error).message, 'error')
    } finally {
      wait(false)
    }
  }
  function sample() {
    const exec = () =>
      run(async () => {
        const row = await request<Item>(
          '/api/v1/templates/sample?node=' + (q.node || nodes[0]?.id) + '&kind=' + q.kind,
        )
        patch({ ...row, points: q.points })
      })
    if (q.stem || q.key) {
      setConfirmDlg({
        danger: true,
        title: '替换当前题目？',
        message: '用系统新生成的变式题替换当前题目内容与答案？',
        onConfirm: exec,
      })
      return
    }
    exec()
  }
  function save(copy = false) {
    const { id, ...body } = doc
    if (!doc.title.trim()) return note('请填写试卷名称', 'error')
    body.items = doc.items.map((it) => ({ ...it, node: it.node || nodes[0]?.id }))
    const bad = body.items.findIndex((it) => !it.stem.trim() || (it.kind !== 'manual' && !it.key.trim()))
    if (bad >= 0) {
      select(bad)
      view(false)
      return note('请补全第 ' + (bad + 1) + ' 题的题干和答案', 'error')
    }
    run(async () => {
      const m = await action<Master>('/templates' + (!copy && id ? '?template_id=' + id : ''), body)
      replace(m)
      bump(rev + 1)
      setCheckpointNotice('')
      void api.deleteCheckpoint('template_draft', checkpointKey).catch(() => {})
      note('已保存第 ' + m.version + ' 版，可派发给学生。', 'success')
    })
  }
  function dispatch() {
    if (!target) return
    setConfirmDlg({
      title: '确认派发试卷',
      message:
        '确认将《' +
        doc.title +
        '》第 ' +
        doc.version +
        ' 版派发给 ' +
        target.name +
        '，共 ' +
        target.count +
        ' 人？',
      onConfirm: () => {
        const [scope, id] = target.id.split('-')
        run(async () => {
          const result = await action<{ id: number }>('/templates/' + doc.id + '/dispatch', {
            scope,
            target: Number(id),
            due: due || null,
            version: doc.version,
            request_key: crypto.randomUUID(),
          })
          published(result.id)
        })
      },
    })
  }

  return {
    stage,
    subject,
    doc,
    modified,
    rev,
    bump,
    bank,
    saved,
    index,
    select,
    busy,
    due,
    setDue,
    recipient,
    pick,
    preview,
    view,
    confirmDlg,
    setConfirmDlg,
    nodes,
    q,
    sum,
    choices,
    target,
    replace,
    update,
    patch,
    move,
    run,
    sample,
    save,
    dispatch,
    checkpointNotice,
  }
}
