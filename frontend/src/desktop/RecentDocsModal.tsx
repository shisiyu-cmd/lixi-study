import { Clock, ClipboardList, FilePenLine, FileScan, RotateCcw, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Button, Modal, SegmentedControl } from '../components/ui'
import { api } from '../lib/api'
import { SUBJECT_META, type SubjectType } from '../types'
import type { WorkspaceTab } from './workspaceStore'

export interface CheckpointRow {
  id: number
  doc_type: string
  resource_key: string
  subject: string
  stage: string
  title: string
  base_revision: number
  checkpoint_version?: number
  conflict_id?: number
  payload: Record<string, unknown>
  updated_at: string | null
}

interface ConflictRow {
  id: number
  doc_type: string
  resource_key: string
  subject: string
  stage: string
  title: string
  base_checkpoint_version: number
  server_checkpoint_version: number
  base_revision: number
  payload: Record<string, unknown>
  created_at: string | null
}

interface Props {
  open: boolean
  onClose: () => void
  recentDocs: WorkspaceTab[]
  onOpenRecent: (doc: WorkspaceTab) => void
  onDeleteDraft?: (doc: WorkspaceTab) => Promise<void>
  onResumeCheckpoint: (cp: CheckpointRow) => void
  onNewPaper: () => void
}

export function RecentDocsModal({
  open,
  onClose,
  recentDocs,
  onOpenRecent,
  onDeleteDraft,
  onResumeCheckpoint,
  onNewPaper,
}: Props) {
  const [tab, setTab] = useState<'recent' | 'recovery'>('recent')
  const [checkpoints, setCheckpoints] = useState<CheckpointRow[]>([])
  const [conflicts, setConflicts] = useState<ConflictRow[]>([])
  const [loading, setLoading] = useState(false)
  const [confirmDoc, setConfirmDoc] = useState<WorkspaceTab | null>(null)
  const [deleting, setDeleting] = useState(false)

  useEffect(() => {
    if (!open) return
    setLoading(true)
    Promise.all([
      api.listCheckpoints().catch(() => [] as CheckpointRow[]),
      api.listCheckpointConflicts().catch(() => [] as ConflictRow[]),
    ])
      .then(([rows, cfRows]) => {
        setCheckpoints(rows)
        setConflicts(cfRows)
      })
      .finally(() => setLoading(false))
  }, [open])

  const removeCp = async (cp: CheckpointRow) => {
    await api.deleteCheckpoint(cp.doc_type as 'template_draft' | 'review_draft' | 'paper_edit', cp.resource_key, {
      expected_checkpoint_version: cp.checkpoint_version,
      operation_id: `modal-del-${cp.id}-${Date.now()}`,
    })
    setCheckpoints((prev) => prev.filter((x) => x.id !== cp.id))
  }

  const removeConflict = async (cf: ConflictRow) => {
    await api.deleteCheckpointConflict(cf.id)
    setConflicts((prev) => prev.filter((x) => x.id !== cf.id))
  }

  return (
    <Modal open={open} onClose={onClose} title="最近文档与可恢复记录" width="max-w-xl">
      <div className="space-y-4">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <SegmentedControl<'recent' | 'recovery'>
            label="文档列表视图"
            value={tab}
            change={setTab}
            options={[
              { value: 'recent', label: `最近打开（${recentDocs.length}）` },
              { value: 'recovery', label: `自动暂存恢复点（${checkpoints.length + conflicts.length}）` },
            ]}
          />
          <Button
            variant="primary"
            size="sm"
            onClick={() => {
              onClose()
              onNewPaper()
            }}
          >
            新建空白试卷
          </Button>
        </div>

        {tab === 'recent' ? (
          recentDocs.length === 0 ? (
            <div className="py-10 text-center text-sm text-slate-500">
              当前空间暂无最近打开记录，可点击右上角新建试卷。
            </div>
          ) : (
            <div className="divide-y divide-slate-100 rounded-2xl border border-slate-200/80 max-h-80 overflow-y-auto bg-white">
              {recentDocs.map((doc) => {
                const Icon = doc.kind === 'review' ? FileScan : doc.kind === 'template' ? FilePenLine : ClipboardList
                const sm = SUBJECT_META[doc.subject as SubjectType]
                return (
                  <div
                    key={doc.key}
                    className="flex items-center justify-between gap-2 px-4 py-3 hover:bg-teal-50/50 transition-colors"
                  >
                    <button
                      type="button"
                      onClick={() => {
                        onClose()
                        onOpenRecent(doc)
                      }}
                      className="flex flex-1 min-w-0 items-center justify-between gap-3 text-left"
                    >
                      <div className="flex items-center gap-3 min-w-0">
                        <Icon className="w-4 h-4 text-teal-700 shrink-0" />
                        <div className="min-w-0">
                          <div className="text-sm font-medium text-slate-900 truncate">{doc.title}</div>
                          <div className="text-xs text-slate-500 flex items-center gap-2 mt-0.5">
                            <span>{sm?.label || doc.subject}</span>
                            <span>·</span>
                            <span>
                              {doc.kind === 'paper_draft'
                                ? '私有草稿'
                                : doc.kind === 'paper'
                                  ? '已派发试卷'
                                  : doc.kind === 'template'
                                    ? '工坊模板'
                                    : '阅卷复核'}
                            </span>
                            {doc.revision ? <span>· v{doc.revision}</span> : null}
                          </div>
                        </div>
                      </div>
                      <span className="text-xs text-teal-700 font-medium shrink-0">打开 →</span>
                    </button>
                    {doc.kind === 'paper_draft' && onDeleteDraft && (
                      <button
                        type="button"
                        aria-label={`删除草稿 ${doc.title}`}
                        title="永久删除此草稿"
                        onClick={() => setConfirmDoc(doc)}
                        className="p-2 rounded-full text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors shrink-0"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                )
              })}
            </div>
          )
        ) : loading ? (
          <div className="py-8 text-center text-sm text-slate-500">正在加载本机受控恢复点…</div>
        ) : checkpoints.length === 0 && conflicts.length === 0 ? (
          <div className="py-10 text-center text-sm text-slate-500">
            没有待恢复的暂存草稿（已正式保存或确认的文档会自动清理暂存点）。
          </div>
        ) : (
          <div className="space-y-3 max-h-80 overflow-y-auto">
            {checkpoints.length > 0 && (
              <div className="divide-y divide-slate-100 rounded-2xl border border-slate-200/80 bg-white">
                {checkpoints.map((cp) => (
                  <div key={cp.id} className="flex items-center justify-between gap-3 px-4 py-3">
                    <div className="min-w-0">
                      <div className="text-sm font-medium text-slate-900 truncate flex items-center gap-1.5">
                        <span className="truncate">{cp.title || cp.resource_key}</span>
                        {cp.checkpoint_version ? (
                          <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 shrink-0">
                            v{cp.checkpoint_version}
                          </span>
                        ) : null}
                      </div>
                      <div className="text-xs text-slate-500 flex items-center gap-1.5 mt-0.5">
                        <Clock className="w-3 h-3" />
                        <span>
                          {cp.doc_type === 'review_draft'
                            ? '阅卷评分暂存（未计入正式学情）'
                            : cp.doc_type === 'template_draft'
                              ? '试卷工坊未保存草稿'
                              : '试卷编辑恢复点'}
                        </span>
                        {cp.updated_at && <span>· {new Date(cp.updated_at).toLocaleString('zh-CN')}</span>}
                      </div>
                    </div>
                    <div className="flex items-center gap-1.5 shrink-0">
                      <Button
                        variant="glass"
                        size="sm"
                        onClick={() => {
                          onClose()
                          onResumeCheckpoint(cp)
                        }}
                      >
                        <RotateCcw className="w-3.5 h-3.5" />
                        恢复
                      </Button>
                      <button
                        type="button"
                        aria-label="丢弃此恢复点"
                        onClick={() => void removeCp(cp)}
                        className="p-2 rounded-full text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
            {conflicts.length > 0 && (
              <div className="rounded-2xl border border-amber-200 bg-amber-50/60 overflow-hidden">
                <div className="px-4 py-2 text-xs font-semibold text-amber-900 border-b border-amber-200/70">
                  已保留的暂存冲突副本（{conflicts.length}）
                </div>
                <div className="divide-y divide-amber-200/60 bg-white/80">
                  {conflicts.map((cf) => (
                    <div key={cf.id} className="flex items-center justify-between gap-3 px-4 py-2.5">
                      <div className="min-w-0">
                        <div className="text-xs font-medium text-slate-900 truncate">
                          {cf.title || cf.resource_key}（基于 v{cf.base_checkpoint_version}，冲突于服务端 v{cf.server_checkpoint_version}）
                        </div>
                        <div className="text-[11px] text-amber-800 mt-0.5">
                          未覆盖主暂存，亦未计入正式学情{cf.created_at ? ` · ${new Date(cf.created_at).toLocaleString('zh-CN')}` : ''}
                        </div>
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0">
                        <Button
                          variant="glass"
                          size="sm"
                          onClick={() => {
                            onClose()
                            onResumeCheckpoint({
                              id: cf.id,
                              doc_type: cf.doc_type,
                              resource_key: cf.resource_key,
                              subject: cf.subject,
                              stage: cf.stage,
                              title: cf.title,
                              base_revision: cf.base_revision,
                              checkpoint_version: cf.base_checkpoint_version,
                              conflict_id: cf.id,
                              payload: cf.payload,
                              updated_at: cf.created_at,
                            })
                          }}
                        >
                          <RotateCcw className="w-3.5 h-3.5" />
                          载入核对
                        </Button>
                        <button
                          type="button"
                          aria-label="删除冲突副本"
                          onClick={() => void removeConflict(cf)}
                          className="p-2 rounded-full text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
      <Modal
        open={Boolean(confirmDoc)}
        onClose={() => !deleting && setConfirmDoc(null)}
        title="删除试卷草稿？"
        width="max-w-md"
      >
        <p className="text-sm text-slate-600 leading-relaxed mb-4">
          确定永久删除私有草稿「<strong>{confirmDoc?.title}</strong>」吗？已派发给学生的独立试卷副本不受影响。
        </p>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" size="sm" type="button" disabled={deleting} onClick={() => setConfirmDoc(null)}>
            取消
          </Button>
          <Button
            variant="danger"
            size="sm"
            type="button"
            loading={deleting}
            onClick={async () => {
              if (!confirmDoc || !onDeleteDraft) return
              setDeleting(true)
              try {
                await onDeleteDraft(confirmDoc)
                setConfirmDoc(null)
              } finally {
                setDeleting(false)
              }
            }}
          >
            确认删除
          </Button>
        </div>
      </Modal>
    </Modal>
  )
}
