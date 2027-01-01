import { useEffect, useRef, useState } from 'react'
import { type ConfirmState, useToast } from '../../components/ui'
import { notifyDirtyChange, registerDirtySource } from '../../desktop/leaveGuard'
import { ApiError, action, api, request } from '../../lib/api'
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
  pendingCheckpoint,
  onCheckpointConsumed,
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
  const skipNextAutoCheckpoint = useRef(false)
  const restoredKey = useRef<string | null>(null)
  modifiedRef.current = modified
  busyRef.current = busy
  docRef.current = doc
  const checkpointKey = `${stage}-${subject}-${doc.id || 'new'}`
  const [writableKey, setWritableKey] = useState('')
  const base = useRef<{ key: string; version: number } | null>(null)
  const generation = useRef(0)
  useEffect(() => {
    const gen = ++generation.current
    if (restoredKey.current === checkpointKey) {
      restoredKey.current = null
      return () => { generation.current++ }
    }
    setWritableKey('')
    base.current = null
    void api.getCheckpoint('template_draft', checkpointKey).then((cp) => {
      if (gen !== generation.current) return
      if (cp.exists && !cp.is_deleted) {
        setCheckpointNotice('此模板已有暂存。请从最近文档恢复或清理，当前编辑可手动另存。')
        return
      }
      base.current = { key: checkpointKey, version: cp.checkpoint_version }
      setWritableKey(checkpointKey)
    }).catch(() => {
      if (gen === generation.current) setCheckpointNotice('未能核对模板暂存，已暂停自动保存，可手动另存。')
    })
    return () => { generation.current++ }
  }, [checkpointKey])

  function clearOwnCheckpoint() {
    const item = base.current
    if (!item || item.key !== checkpointKey) return
    const gen = generation.current
    void api.deleteCheckpoint('template_draft', item.key, {
      expected_checkpoint_version: item.version,
      operation_id: `tpl-del-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`,
    }).then((res) => {
      if (gen === generation.current && base.current === item && res.checkpoint_version != null) {
        item.version = res.checkpoint_version
      }
    }).catch(() => {
      if (gen !== generation.current) return
      base.current = null
      setWritableKey('')
      setCheckpointNotice('主暂存未清理，请在最近文档中核对。')
    })
  }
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
  // Truly restore a template_draft checkpoint into unsubmitted local edits after verifying stage/subject/version.
  useEffect(() => {
    if (!pendingCheckpoint || pendingCheckpoint.doc_type !== 'template_draft') return
    if (pendingCheckpoint.subject && pendingCheckpoint.subject !== subject) return
    if (pendingCheckpoint.stage && pendingCheckpoint.stage !== stage) return
    const rawDoc = pendingCheckpoint.payload?.doc as Partial<Master> | undefined
    if (!rawDoc || !Array.isArray(rawDoc.items) || rawDoc.items.length === 0) {
      note('该自动暂存点内容为空，无法恢复。', 'error')
      onCheckpointConsumed?.()
      return
    }
    if (rawDoc.id && saved.data === undefined && !saved.error) return
    const normalizedItems: Item[] = rawDoc.items.map((it) => ({
      ...blank(Number(it.node) || 0, it.kind || 'number'),
      ...it,
      node: Number(it.node) || 0,
      points: Number(it.points) || 5,
      choices: Array.isArray(it.choices) ? it.choices.map(String) : [],
      rubric: Array.isArray(it.rubric)
        ? it.rubric.map((r) => ({ name: String(r?.name || ''), points: Number(r?.points) || 1 }))
        : [],
    }))
    let restoredId = rawDoc.id ? Number(rawDoc.id) : undefined
    let restoredVersion = Number(rawDoc.version || 0)
    let noticeMsg = `已从自动暂存恢复未提交草稿「${rawDoc.title || pendingCheckpoint.title || '未命名模板'}」（尚未正式保存）`
    if (restoredId && saved.data) {
      const serverDoc = saved.data.find((m) => m.id === restoredId)
      if (!serverDoc) {
        restoredId = undefined
        restoredVersion = 0
        noticeMsg = '原模板已归档或无权限覆盖，已将暂存内容恢复为未保存新草稿，请核对后另存。'
      } else if (serverDoc.version > (pendingCheckpoint.base_revision || 0)) {
        noticeMsg = `服务端模板已更新至第 ${serverDoc.version} 版（高于暂存时第 ${pendingCheckpoint.base_revision || 0} 版），暂存内容已载入为未提交修改，建议核对后「另存为新卷」。`
      }
    }
    skipNextAutoCheckpoint.current = true
    lastCheckpointAt.current = Date.now()
    const key = `${stage}-${subject}-${restoredId || 'new'}`
    generation.current++
    restoredKey.current = key !== checkpointKey ? key : null
    if (pendingCheckpoint.conflict_id != null || key !== pendingCheckpoint.resource_key ||
        pendingCheckpoint.checkpoint_version == null) {
      base.current = null
      setWritableKey('')
      noticeMsg += '。当前为独立副本，自动暂存已暂停，请核对后另存为新模板。'
    } else {
      base.current = { key, version: pendingCheckpoint.checkpoint_version }
      setWritableKey(key)
    }
    replace(
      {
        ...(restoredId ? { id: restoredId } : {}),
        version: restoredVersion,
        title: String(rawDoc.title || pendingCheckpoint.title || ''),
        items: normalizedItems,
        stage,
        subject,
      },
      true,
      0,
    )
    setCheckpointNotice(noticeMsg)
    note(noticeMsg, 'info')
    onCheckpointConsumed?.()
  }, [pendingCheckpoint, subject, stage, saved.data, saved.error])
  useEffect(() => {
    notifyDirtyChange()
  }, [modified, busy])
  // Auto-checkpoint unsubmitted template edits (2s debounce / 15s max) — never publishes a formal version.
  useEffect(() => {
    if (!modified || writableKey !== checkpointKey) return
    if (skipNextAutoCheckpoint.current) {
      skipNextAutoCheckpoint.current = false
      return
    }
    const now = Date.now()
    const delay = now - lastCheckpointAt.current > 15000 ? 400 : 2000
    const timer = window.setTimeout(() => {
      const item = base.current
      const gen = generation.current
      if (!item || item.key !== checkpointKey) return
      lastCheckpointAt.current = Date.now()
      const opId = `tpl-cp-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
      void api
        .saveCheckpoint('template_draft', checkpointKey, {
          subject,
          stage,
          title: docRef.current.title || '未命名工坊模板',
          base_revision: docRef.current.version || 0,
          expected_checkpoint_version: item.version,
          operation_id: opId,
          payload: { doc: docRef.current },
        })
        .then((res) => {
          if (gen !== generation.current || base.current !== item) return
          item.version = res.checkpoint_version
          setCheckpointNotice('已自动暂存草稿 ' + new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' }))
        })
        .catch((err) => {
          if (gen !== generation.current || base.current !== item) return
          if (err instanceof ApiError && (err.status === 409 || err.status === 428)) {
            base.current = null
            setWritableKey('')
            setCheckpointNotice(err.message || '自动暂存检测到其他窗口更新，本窗口修改已保留并另存冲突副本')
          } else {
            setCheckpointNotice('自动暂存失败，请手动保存模板版本')
          }
        })
    }, delay)
    return () => window.clearTimeout(timer)
  }, [modified, doc, checkpointKey, writableKey, subject, stage])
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
          clearOwnCheckpoint()
          return true
        } catch {
          return false
        }
      },
      discard: () => {
        modify(false)
        dirty(false)
        clearOwnCheckpoint()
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
      clearOwnCheckpoint()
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
