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
  payload: Record<string, unknown>
  updated_at: string | null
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
  const [loading, setLoading] = useState(false)
  const [confirmDoc, setConfirmDoc] = useState<WorkspaceTab | null>(null)
  const [deleting, setDeleting] = useState(false)

  useEffect(() => {
    if (!open) return
    setLoading(true)
    api
      .listCheckpoints()
      .then((rows) => setCheckpoints(rows))
      .catch(() => setCheckpoints([]))
      .finally(() => setLoading(false))
  }, [open])

  const removeCp = async (cp: CheckpointRow) => {
    await api.deleteCheckpoint(cp.doc_type as 'template_draft' | 'review_draft' | 'paper_edit', cp.resource_key)
    setCheckpoints((prev) => prev.filter((x) => x.id !== cp.id))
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
              { value: 'recovery', label: `自动暂存恢复点（${checkpoints.length}）` },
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
        ) : checkpoints.length === 0 ? (
          <div className="py-10 text-center text-sm text-slate-500">
            没有待恢复的暂存草稿（已正式保存或确认的文档会自动清理暂存点）。
          </div>
        ) : (
          <div className="divide-y divide-slate-100 rounded-2xl border border-slate-200/80 max-h-80 overflow-y-auto bg-white">
            {checkpoints.map((cp) => (
              <div key={cp.id} className="flex items-center justify-between gap-3 px-4 py-3">
                <div className="min-w-0">
                  <div className="text-sm font-medium text-slate-900 truncate">
                    {cp.title || cp.resource_key}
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
