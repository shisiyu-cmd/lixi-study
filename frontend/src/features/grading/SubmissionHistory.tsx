import { Eye } from 'lucide-react'
import { Button, Card, DataTable, EmptyState, Skeleton } from '../../components/ui'
import { SUBJECT_META } from '../../types'

import type { useGrading } from './useGrading'
export function SubmissionHistory(model: ReturnType<typeof useGrading>) {
  const { submissions, openDetail, historyLoading, historyError, loadList } = model
  if (historyLoading)
    return (
      <Card>
        <Skeleton label="正在读取近期试卷" />
      </Card>
    )
  if (historyError)
    return (
      <Card>
        <EmptyState
          title="近期试卷加载失败"
          description={historyError}
          action={<Button onClick={loadList}>重新加载</Button>}
        />
      </Card>
    )
  if (!submissions.length)
    return (
      <Card>
        <EmptyState
          title="还没有试卷记录"
          description="上传试卷后，可在这里查看和校对解析结果。"
          action={<Button onClick={() => window.scrollTo(0, 0)}>去上传</Button>}
        />
      </Card>
    )

  return (
    <>
      <Card className="block overflow-hidden p-0">
        <div className="px-5 py-3.5 border-b border-slate-100 flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-900">近期试卷记录（含家长手机端同步上传）</h3>
          <span className="text-xs text-slate-400">共 {submissions.length} 份</span>
        </div>
        <div className="overflow-x-auto">
          <DataTable responsive className="w-full text-sm text-left">
            <thead className="bg-slate-50 text-xs text-slate-500">
              <tr>
                <th className="px-4 py-2.5 font-medium">学生 / 班级</th>
                <th className="px-4 py-2.5 font-medium">学科与试卷</th>
                <th className="px-4 py-2.5 font-medium">来源</th>
                <th className="px-4 py-2.5 font-medium">得分</th>
                <th className="px-4 py-2.5 font-medium">状态</th>
                <th className="px-4 py-2.5 font-medium text-right">操作</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {submissions.map((sub) => {
                const sm = SUBJECT_META[sub.subject]
                return (
                  <tr key={sub.id} className="hover:bg-slate-50/70">
                    <td data-label="学生 / 班级" className="px-4 py-3">
                      <div className="font-medium text-slate-900">{sub.student_name}</div>
                      <div className="text-xs text-slate-400">{sub.classroom_name || '未分组'}</div>
                    </td>
                    <td data-label="学科与试卷" className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        <span className={`text-xs px-1.5 py-0.5 rounded font-medium ${sm.bgSoft} ${sm.text}`}>
                          {sm.label}
                        </span>
                        <span className="font-medium text-slate-800">{sub.exam_title}</span>
                      </div>
                      <div className="text-xs text-slate-400 mt-0.5">
                        {sub.exam_date} · 共 {sub.question_count} 题
                      </div>
                    </td>
                    <td data-label="来源" className="px-4 py-3 text-xs">
                      {sub.uploader_role === 'parent' ? (
                        <span className="px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 font-medium">
                          家长拍照同步
                        </span>
                      ) : (
                        <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-600">老师上传</span>
                      )}
                    </td>
                    <td data-label="得分" className="px-4 py-3 tabular-nums font-semibold text-slate-900">
                      {sub.total_obtained.toFixed(1)} / {sub.total_max.toFixed(0)}
                    </td>
                    <td data-label="状态" className="px-4 py-3 text-xs">
                      {sub.rubric_mismatch && <span className="block text-amber-800">采分点与满分不符</span>}
                      {sub.status === 'confirmed' ? (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 font-medium">
                          已确认
                        </span>
                      ) : sub.status === 'review_needed' ? (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-sky-50 text-sky-700 border border-sky-200 font-medium">
                          待校对 ({sub.low_confidence_count})
                        </span>
                      ) : sub.status === 'cancelled_agent' ? (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-100 text-slate-700 border border-slate-300 font-medium">
                          批改已取消（可重试）
                        </span>
                      ) : sub.status === 'pending_agent' && sub.agent_job_status === 'rejected' ? (
                        <span
                          title={sub.agent_job_error || undefined}
                          className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-rose-50 text-rose-800 border border-rose-200 font-medium"
                        >
                          Agent 批改被拒（可重试）
                        </span>
                      ) : sub.status === 'pending_agent' ? (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-teal-50 text-teal-800 border border-teal-200 font-medium">
                          等待 Agent 识图批改
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200 font-medium">
                          处理中（{sub.status}）
                        </span>
                      )}
                    </td>
                    <td data-label="操作" className="px-4 py-3 text-right">
                      <Button
                        variant="secondary"
                        size="sm"
                        disabled={model.saving}
                        onClick={() => openDetail(sub.id)}
                      >
                        <Eye className="w-3.5 h-3.5" />
                        校对/详情
                      </Button>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </DataTable>
        </div>
      </Card>
    </>
  )
}
